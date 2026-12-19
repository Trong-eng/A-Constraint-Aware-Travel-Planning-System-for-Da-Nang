"""Compare hand answers, exhaustive optima and actual CP-SAT output."""

import argparse
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import platform
import sys
from time import perf_counter
from zoneinfo import ZoneInfo

import ortools

from travel_planner.models import Place, SolverInfo, Stop, TripPlan, TripRequest
from travel_planner.solver import plan_trip
from travel_planner.validator import validate_plan
from evaluation.oracle import evaluate_route, exhaustive_optimum


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _assessment(conclusion):
    return {
        "conclusion": conclusion, "optimality_confirmed": False,
        "validator_valid": None, "validation_errors": [],
        "schedule_errors": [], "metadata_errors": [],
        "recomputed": None, "delta": None, "objective_match": None,
    }


def assess_plan(case: dict, optimum: dict, plan: TripPlan) -> dict:
    """Validate, independently reconstruct, and only then compare objectives."""
    result = _assessment("invalid_plan")
    if not isinstance(plan, TripPlan) or not isinstance(plan.solver, SolverInfo):
        result["validation_errors"] = ["Missing TripPlan or SolverInfo"]
        return result
    status = plan.solver.status
    result.update(solver_status=status, trip_status=plan.status)
    if status == "UNKNOWN":
        result["conclusion"] = "no_solution"
        return result
    if status == "FEASIBLE" and plan.status == "unknown" and not plan.stops:
        result["conclusion"] = "unresolved_empty"
        return result
    if status not in ("OPTIMAL", "FEASIBLE"):
        result["conclusion"] = "solver_error"
        return result
    if not isinstance(plan.stops, (tuple, list)) or not all(isinstance(s, Stop) for s in plan.stops):
        result["validation_errors"] = ["Malformed stops"]
        return result

    request = TripRequest.from_dict(case["request"])
    places = [Place.from_dict(p, default_visit_minutes=request.visit_minutes) for p in case["places"]]
    errors = validate_plan(request, places, case["travel_minutes"], plan)
    result["validation_errors"] = errors
    result["validator_valid"] = not errors
    route = [stop.place_id for stop in plan.stops]
    independent = evaluate_route(case, route)
    result["recomputed"] = independent
    if errors or not independent["feasible"]:
        return result

    for index, (stop, expected) in enumerate(zip(plan.stops, independent["stops"])):
        for key, expected_value in expected.items():
            if getattr(stop, key) != expected_value:
                result["schedule_errors"].append(f"stop[{index}].{key}: expected {expected_value}")
    if plan.return_minutes != independent["return_minutes"]:
        result["schedule_errors"].append("return_minutes differs from earliest schedule")

    reported = {
        "total_utility": (plan.solver.total_utility, independent["utility"]),
        "objective_value": (plan.solver.objective_value, independent["objective"]),
        "utility_weight": (plan.solver.utility_weight, independent["utility_weight"]),
        "total_cost_vnd": (plan.total_cost_vnd, independent["cost_vnd"]),
        "total_travel_minutes": (plan.total_travel_minutes, independent["travel_minutes"]),
    }
    for key, (actual, expected) in reported.items():
        if type(actual) is not int or actual != expected:
            result["metadata_errors"].append(f"{key}: reported {actual!r}, recomputed {expected}")
    if plan.status == "no_feasible_plan" and status != "OPTIMAL":
        result["metadata_errors"].append("no_feasible_plan requires solver OPTIMAL")

    delta = optimum["objective"] - independent["objective"]
    result.update(delta=delta, objective_match=delta == 0)
    if result["schedule_errors"]:
        result["conclusion"] = "schedule_error"
    elif result["metadata_errors"]:
        result["conclusion"] = "metadata_error"
    elif plan.status == "no_feasible_plan" and optimum["has_nonempty_feasible"]:
        result["conclusion"] = "no_plan_claim_contradicted"
    elif delta == 0:
        result.update(conclusion="optimal_match", optimality_confirmed=True)
    elif delta < 0 or status == "OPTIMAL":
        result["conclusion"] = "optimality_mismatch"
    else:
        result["conclusion"] = "suboptimal_feasible"
    return result


def _load(path):
    raw = Path(path).read_bytes()
    document = json.loads(raw)
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ValueError(f"Unsupported fixture schema: {path}")
    cases = document.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError(f"Corpus must be a nonempty list: {path}")
    indexed = {}
    for item in cases:
        case_id = item.get("id") if isinstance(item, dict) else None
        if not isinstance(case_id, str) or not case_id.strip() or case_id in indexed:
            raise ValueError(f"Missing or duplicate case ID: {case_id!r}")
        indexed[case_id] = item
    return indexed, hashlib.sha256(raw).hexdigest()


def _check_hand(case, expected, optimum):
    errors = []
    for key in ("utility", "travel_minutes", "objective"):
        if type(expected.get(key)) is not int or expected[key] != optimum[key]:
            errors.append(f"{key}: hand={expected.get(key)!r}, oracle={optimum[key]}")
    route = expected.get("route")
    witness = evaluate_route(case, route)
    if not witness["feasible"]:
        errors.append(f"Hand witness is infeasible: {witness['errors']}")
    elif any(witness[key] != expected.get(key) for key in ("utility", "travel_minutes", "objective")):
        errors.append("Hand witness does not achieve the hand objective/utility/travel")
    proof = expected.get("reasoning")
    if not isinstance(proof, list) or not proof or not all(isinstance(s, str) and s.strip() for s in proof):
        errors.append("Missing hand reasoning")
    return errors


def run_comparison(cases_path=FIXTURES / "hand_cases.json",
                   expected_path=FIXTURES / "hand_expected.json", time_limit=10.0) -> dict:
    if type(time_limit) not in (int, float) or not math.isfinite(time_limit) or time_limit <= 0:
        raise ValueError("time_limit must be a finite positive number")
    started = datetime.now(timezone.utc)
    cases, cases_hash = _load(cases_path)
    expected, expected_hash = _load(expected_path)
    if cases.keys() != expected.keys():
        raise ValueError("Case IDs and hand-answer IDs must match exactly")
    source_paths = [
        "travel_planner/solver.py", "travel_planner/models.py", "travel_planner/validator.py",
        "evaluation/oracle.py", "evaluation/compare.py", "tests/test_oracle.py", "tests/test_compare.py",
    ]
    metadata = {
        "schema_version": 1, "started_at_utc": started.isoformat(),
        "python": platform.python_version(), "ortools": ortools.__version__,
        "platform": platform.platform(), "time_limit_seconds": float(time_limit),
        "num_search_workers": 1, "solver_seed": 0,
        "cases_path": str(Path(cases_path).resolve()),
        "expected_path": str(Path(expected_path).resolve()),
        "inputs_sha256": {"cases": cases_hash, "expected": expected_hash},
        "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                          for name in source_paths},
    }
    rows = []
    for case_id, case in cases.items():
        start = perf_counter()
        optimum = exhaustive_optimum(case)
        elapsed = perf_counter() - start
        hand_errors = _check_hand(case, expected[case_id], optimum)
        rows.append({
            "id": case_id, "title": case.get("title", case_id), "input": case,
            "hand_expected": expected[case_id], "hand_check_errors": hand_errors,
            "oracle": optimum, "oracle_elapsed_seconds": elapsed,
            "plan": None, "planner_elapsed_seconds": None, "assessment": None,
        })

    # An untrusted reference must not be used to certify any solver result.
    hand_matches = sum(not row["hand_check_errors"] for row in rows)
    attempts = 0
    if hand_matches == len(rows):
        for row in rows:
            case = row["input"]
            attempts += 1
            start = perf_counter()
            try:
                request = TripRequest.from_dict(case["request"])
                places = [Place.from_dict(p, default_visit_minutes=request.visit_minutes) for p in case["places"]]
                plan = plan_trip(request, places, case["travel_minutes"], time_limit_seconds=time_limit)
                row["planner_elapsed_seconds"] = perf_counter() - start
                row["plan"] = asdict(plan)
                row["assessment"] = assess_plan(case, row["oracle"], plan)
            except Exception as exc:
                # Preserve this case and the actual error; never drop failures from counts.
                row["planner_elapsed_seconds"] = perf_counter() - start
                row["assessment"] = _assessment("solver_error")
                row["assessment"]["error"] = f"{type(exc).__name__}: {exc}"

    assessments = [row["assessment"] for row in rows if row["assessment"] is not None]
    confirmed = sum(item["optimality_confirmed"] for item in assessments)
    summary = {
        "cases": len(rows), "hand_matches": hand_matches, "solver_attempts": attempts,
        "optimality_confirmed": confirmed,
        "validator_passes": sum(item["validator_valid"] is True for item in assessments),
        "confirmed_nonempty": sum(row["assessment"] is not None
                                  and row["assessment"]["optimality_confirmed"]
                                  and bool(row["plan"]["stops"]) for row in rows),
        "confirmed_empty": sum(row["assessment"] is not None
                               and row["assessment"]["optimality_confirmed"]
                               and not row["plan"]["stops"] for row in rows),
        "candidate_routes": sum(row["oracle"]["candidates"] for row in rows),
        "conclusions": dict(Counter(item["conclusion"] for item in assessments)),
        "complete": hand_matches == len(rows) and confirmed == len(rows),
    }
    metadata["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    return {"metadata": metadata, "summary": summary, "cases": rows}


def render_report(result: dict) -> str:
    meta, summary = result["metadata"], result["summary"]
    local_time = datetime.fromisoformat(meta["started_at_utc"]).astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
    lines = [
        "# Đối chiếu tối ưu độc lập — kết quả chạy thực tế", "",
        f"Lần chạy: **{local_time:%d-%m-%Y %H:%M:%S %z}** (Asia/Ho_Chi_Minh).",
        f"Python {meta['python']}; OR-Tools {meta['ortools']}; "
        f"giới hạn {meta['time_limit_seconds']:g} giây/bài; 1 worker; seed 0.", "",
        f"- Vét cạn khớp đáp án tính tay: **{summary['hand_matches']}/{summary['cases']}**.",
        f"- Kết quả qua validator: **{summary['validator_passes']}/{summary['cases']}**.",
        f"- Nghiệm được xác nhận tối ưu độc lập, số liệu và lịch nhất quán: "
        f"**{summary['optimality_confirmed']}/{summary['cases']}**.",
        f"- Trong số được xác nhận: {summary['confirmed_nonempty']} lịch có điểm ghé, "
        f"{summary['confirmed_empty']} lịch rỗng tối ưu.",
        f"- Tổng tuyến được vét cạn: **{summary['candidate_routes']}**; "
        f"số lần gọi planner: **{summary['solver_attempts']}**.", "",
        "`Z CP-SAT` dưới đây được tính lại độc lập từ tuyến, không lấy metadata làm đáp án. "
        "`Δ = Z vét cạn − Z CP-SAT tính lại`. Dấu — nghĩa là chưa có kết luận.", "",
        "| Bài | Z tay | Z vét cạn | Solver | Validator | Z CP-SAT | Δ | Kết luận |",
        "| --- | ---: | ---: | --- | --- | ---: | ---: | --- |",
    ]
    for row in result["cases"]:
        assessment = row["assessment"] or {}
        recomputed = assessment.get("recomputed") or {}
        validity = {True: "Đạt", False: "Lỗi", None: "—"}[assessment.get("validator_valid")]
        lines.append(f"| {row['id']} | {row['hand_expected'].get('objective', '—')} | "
                     f"{row['oracle']['objective']} | {assessment.get('solver_status', '—')} | "
                     f"{validity} | {recomputed.get('objective', '—')} | "
                     f"{assessment.get('delta') if assessment.get('delta') is not None else '—'} | "
                     f"{assessment.get('conclusion', 'blocked_by_hand_check')} |")
    lines += ["", "## Cách đọc và phạm vi", "",
              "`optimal_match`: lịch hợp lệ, đúng lịch sớm nhất, metadata khớp và objective bằng chuẩn. "
              "`suboptimal_feasible`: có nghiệm chưa đạt tối ưu; `optimality_mismatch`: bất nhất cần điều tra. "
              "`no_solution`/`unresolved_empty` không được cấp chứng nhận.", "",
              "Bộ mặc định gồm 12 bài giả lập, mỗi bài 3 điểm. Kết quả chỉ áp dụng cho các đầu vào "
              "được lưu trong lần chạy này; không chứng minh đúng với mọi bài, khả năng mở rộng hoặc "
              "tính khả thi ngoài đời. Các kiểm tra đầu ra bị sửa nằm trong unit test, không cộng vào 12 bài.", "",
              "[results.json](results.json) lưu toàn bộ đầu vào, chứng minh tính tay, từng tuyến vét cạn "
              "và lý do loại, lịch solver, sai lệch, thời gian và SHA-256 của dữ liệu/mã nguồn. "
              "Hướng dẫn chạy lại nằm trong `evaluation/README.md` của kho mã.", ""]
    for row in result["cases"]:
        issues = list(row["hand_check_errors"])
        assessment = row["assessment"] or {}
        for field in ("validation_errors", "schedule_errors", "metadata_errors"):
            issues.extend(assessment.get(field, []))
        if assessment.get("error"):
            issues.append(assessment["error"])
        if issues:
            lines += [f"### Chi tiết {row['id']}", "", *[f"- {issue}" for issue in issues], ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Đối chiếu tính tay → vét cạn → CP-SAT trên bài nhỏ.")
    parser.add_argument("--cases", type=Path, default=FIXTURES / "hand_cases.json")
    parser.add_argument("--expected", type=Path, default=FIXTURES / "hand_expected.json")
    parser.add_argument("--time-limit", type=float, default=10.0)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = run_comparison(args.cases, args.expected, args.time_limit)
        args.output_dir.mkdir(parents=True, exist_ok=True)
        (args.output_dir / "results.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        (args.output_dir / "report.md").write_text(render_report(result), encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"Lỗi kiểm chứng: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result["summary"], ensure_ascii=False))
    print(f"Báo cáo: {args.output_dir / 'report.md'}")
    return 0 if result["summary"]["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
