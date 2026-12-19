"""Measure the standalone insertion heuristic on exactly the frozen B5 requests."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

import ortools

from evaluation.b5_metrics import _route_scores, make_trial
from evaluation.b5_report import LOCK, ORDER_SEED
from travel_planner.greedy_hint import build_greedy_solution
from travel_planner.models import Place, Stop, TripPlan, TripRequest, parse_time
from travel_planner.solver import DayTripPlanner
from travel_planner.validator import validate_plan


ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("evaluation/b5_greedy.py", "evaluation/b5_metrics.py", "travel_planner/greedy_hint.py",
           "travel_planner/models.py", "travel_planner/solver.py", "travel_planner/validator.py")


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _locked_cases(corpus_path):
    raw = Path(corpus_path).read_bytes()
    lock = json.loads(LOCK.read_bytes())
    if _digest(raw) != lock["corpus_sha256"]:
        raise ValueError("SHA-256 của đầu vào khác bộ ca b5-v1 đã khóa.")
    cases = {c["id"]: c for c in json.loads(raw)["cases"]}
    order = [c["id"] for c in lock["cases"]]
    if list(cases) != order:
        raise ValueError("Danh sách ca khác bộ b5-v1.")
    random.Random(ORDER_SEED).shuffle(order)
    return cases, order, lock["corpus_sha256"]


def _inputs(case):
    request = TripRequest.from_dict(case["request"])
    places = [Place.from_dict(p, default_visit_minutes=request.visit_minutes) for p in case["places"]]
    return request, places, case["travel_minutes"]


def validate_stored_plan(case, plan_dict):
    """Check archived stops, arrival times, ticket costs and totals against the request."""
    stops = tuple(Stop(s["place_id"], s["name"], parse_time(s["arrival"]), parse_time(s["start"]),
                       parse_time(s["end"]), s["ticket_vnd"]) for s in plan_dict["stops"])
    plan = TripPlan(plan_dict["status"], stops, parse_time(plan_dict["return_time"]),
                    plan_dict["total_cost_vnd"], plan_dict["total_travel_minutes"], plan_dict.get("reason"))
    return validate_plan(*_inputs(case), plan)


def run_one(case):
    start = perf_counter()
    request, places, matrix = _inputs(case)
    planner = DayTripPlanner(request, places, matrix)
    solve_start = perf_counter()
    _, plan, utility, objective = build_greedy_solution(planner)
    solve_seconds = perf_counter() - solve_start
    errors = validate_plan(request, places, matrix, plan)
    scores = _route_scores(case, [s.place_id for s in plan.stops])
    if errors or scores != (utility, plan.total_travel_minutes, objective):
        raise ValueError(f"{case['id']} có lịch Greedy hoặc điểm số không hợp lệ. {errors}")
    total_seconds = perf_counter() - start
    # The seed is the pairing key for B5. The heuristic has no random choices.
    return {
        "case_id": case["id"], "status": "GREEDY", "seed": 0,
        "nonempty": bool(plan.stops), "validator_valid": True, "validation_scope": "original_plan",
        "U": utility, "T": plan.total_travel_minutes, "Z": objective, "plan": plan.to_dict(),
        "metrics": {"solve_seconds": solve_seconds, "total_seconds": total_seconds},
    }


def _encode(data):
    return (json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode()


def run_greedy(corpus_path, output_dir):
    cases, order, sha = _locked_cases(corpus_path)
    if output_dir.exists():
        raise ValueError(f"Cần thư mục kết quả mới. {output_dir} đã tồn tại.")
    sources = {name: (ROOT / name).read_bytes() for name in SOURCES}
    started = datetime.now(timezone.utc)
    rows = [run_one(cases[key]) for key in order]
    finished = datetime.now(timezone.utc)
    raw = _encode(rows)
    info = {
        "run_id": output_dir.name, "method": "greedy", "trials": len(rows),
        "order_seed": ORDER_SEED, "run_order": order, "corpus_sha256": sha, "rows_sha256": _digest(raw),
        "started_at_utc": started.isoformat(), "finished_at_utc": finished.isoformat(),
        "python": platform.python_version(), "ortools": ortools.__version__,
        "platform": platform.platform(), "logical_cpus": os.cpu_count(),
        "source_sha256": {name: _digest(data) for name, data in sources.items()},
        "measurement": "Sequential. Solve measures insertion only. Total includes preparation, insertion, "
                       "validation and rescoring. Excludes file I/O and serialization. No CP-SAT model or search.",
    }
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir.parent) as tmp:
        staged = Path(tmp) / "run"
        staged.mkdir()
        (staged / "rows.json").write_bytes(raw)
        (staged / "manifest.json").write_bytes(_encode(info))
        for name, data in sources.items():
            archive = staged / "sources" / name
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_bytes(data)
        staged.rename(output_dir)
    return info


def _checked_trial(case, row):
    errors = validate_stored_plan(case, row["plan"])
    if (errors or row["status"] != "GREEDY" or row["seed"] != 0 or row["validator_valid"] is not True
            or row["validation_scope"] != "original_plan" or "solver" in row["plan"]
            or any(row.get(k) is not None for k in ("bound", "gap_percent", "gap_absolute", "exact_optimal"))):
        raise ValueError(f"{case['id']} có lịch hoặc thông tin Greedy không hợp lệ. {errors}")
    # Reuse the same independent U/T/Z checks as the CP-SAT report for this validated candidate.
    trial = make_trial(case, {**row, "status": "FEASIBLE"})
    if (not trial["quality_valid"] or trial["solve_seconds"] is None or trial["total_seconds"] is None
            or trial["solve_seconds"] > trial["total_seconds"]):
        raise ValueError(f"{case['id']} có điểm số hoặc thời gian Greedy không hợp lệ.")
    return {**trial, "status": "GREEDY", "method": "greedy", "optimal": False,
            "route": [s["place_id"] for s in row["plan"]["stops"]]}


def load_greedy(run_dir, corpus_path):
    """Verify the archive and replay validation without running the heuristic again."""
    cases, order, sha = _locked_cases(corpus_path)
    run_dir = Path(run_dir)
    info = json.loads((run_dir / "manifest.json").read_bytes())
    raw = (run_dir / "rows.json").read_bytes()
    rows = json.loads(raw)
    if (info["method"] != "greedy" or info["trials"] != len(cases) or not info["finished_at_utc"]
            or info["order_seed"] != ORDER_SEED or info["run_order"] != order
            or [r["case_id"] for r in rows] != order or info["corpus_sha256"] != sha
            or info["rows_sha256"] != _digest(raw)):
        raise ValueError("Kết quả Greedy không khớp bản ghi hoặc thứ tự các ca B5.")
    for name in SOURCES:
        if _digest((run_dir / "sources" / name).read_bytes()) != info["source_sha256"][name]:
            raise ValueError(f"Sai SHA-256 của mã nguồn đã lưu {name}.")
    by_id = {row["case_id"]: row for row in rows}
    return [_checked_trial(case, by_id[key]) for key, case in cases.items()], info


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        info = run_greedy(args.corpus, args.output_dir)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print(f"Lỗi đánh giá Greedy. {exc}", file=sys.stderr)
        return 1
    print(f"Đã chạy Greedy độc lập trên {info['trials']} ca. Kết quả tại {args.output_dir}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
