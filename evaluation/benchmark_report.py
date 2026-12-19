"""Report and check CP-SAT trial results for the Đà Nẵng dataset."""

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
from itertools import product
import json
from pathlib import Path
from statistics import median
import sys


CONFIGS = {"baseline": {}, "prune": {"prune": True}, "hint": {"hint": True},
           "lin0": {"linearization_level": 0}}
SCENARIOS = tuple(product(("osrm", "estimated"), (45, 90)))
SEEDS = {"full": (0, 1, 2), "oracle": (0,)}
STATUSES = ("OPTIMAL", "FEASIBLE", "UNKNOWN")
VERSION_FIELDS = ("snapshot_id", "matrix_sha256", "visit_data_sha256", "catalog_sha256")
TRIAL_FIELDS = (
    "dataset", "trial_id", "case_id", "method", "visit_minutes", "config", "seed", "n",
    "first_solution_seconds", "first_nonempty_seconds", "first_nonempty_total_seconds",
    "solve_seconds", "total_seconds", "stops", "ticket_vnd", "travel_minutes", "return_time",
    "U", "Z", "bound", "status", "trip_status", "exact_optimal", "valid", "oracle_conclusion", "errors",
)


def _read(path):
    return json.loads(path.read_bytes())


def _scenario(case):
    return case["method"], case["request"]["visit_minutes"]


def _run(folder, dataset, issues):
    source = folder / dataset
    inputs = (source / "inputs.json").read_bytes()
    corpus = json.loads(inputs)
    cases = corpus["cases"]
    by_id = {case["id"]: case for case in cases}
    scenario_counts = Counter(map(_scenario, cases))
    if len(by_id) != len(cases) or scenario_counts != Counter(SCENARIOS):
        issues.append(f"{dataset}: cần đúng bốn ca phương pháp × thời lượng với mã riêng.")
    manifest = _read(source / "manifest.json")
    rows = _read(source / "rows.json")
    if manifest.get("corpus_sha256") != hashlib.sha256(inputs).hexdigest():
        issues.append(f"{dataset}: SHA-256 của corpus không khớp manifest.")
    if manifest.get("time_limit_seconds") != 2 or manifest.get("configs") != CONFIGS:
        issues.append(f"{dataset}: cấu hình hoặc giới hạn giải khác thiết lập thực nghiệm.")
    if manifest.get("trials") != len(rows) or manifest.get("correctness_errors") is not False:
        issues.append(f"{dataset}: manifest chưa hoàn tất hoặc ghi nhận lỗi tính đúng.")
    if ("--oracle" in manifest.get("command", [])) != (dataset == "oracle"):
        issues.append(f"{dataset}: thiết lập gọi bộ vét cạn không đúng.")

    expected = Counter(product(by_id, CONFIGS, SEEDS[dataset]))
    observed = [(row["case_id"], row["config"], row["seed"]) for row in rows]
    observed_counts = Counter(observed)
    if observed_counts != expected:
        missing = sorted((expected - observed_counts).elements())
        extra = sorted((observed_counts - expected).elements())
        issues.append(f"{dataset}: thiếu {missing}; thừa hoặc trùng {extra}.")
    if "run_order" in manifest and manifest["run_order"] != [list(key) for key in observed]:
        issues.append(f"{dataset}: thứ tự lượt không khớp manifest.")

    trials = []
    optima = defaultdict(set)
    for row in rows:
        case = by_id.get(row["case_id"])
        if case is None:
            issues.append(f"{dataset}/{row.get('trial_id')}: mã ca không có trong corpus.")
        method, duration = _scenario(case) if case is not None else (None, None)
        trial, errors = _trial(row, dataset, method, duration)
        expected_n = len(case["places"]) if case is not None else None
        if row.get("n") != expected_n:
            errors.append("Số điểm không khớp corpus.")
        if dataset == "oracle":
            oracle = row.get("oracle", {})
            value = tuple(oracle.get(key) for key in ("utility", "travel_minutes", "objective"))
            if (trial["oracle_conclusion"] != "optimal_match" or trial["valid"] is not True
                    or trial["status"] != "OPTIMAL" or trial["exact_optimal"] is not True
                    or any(type(part) is not int for part in value)
                    or value != (trial["U"], trial["travel_minutes"], trial["Z"])):
                errors.append("Cần trạng thái OPTIMAL đã chứng minh và lịch khớp mục tiêu vét cạn.")
            else:
                optima[method, duration].add(value)
        if errors:
            trial["errors"] = " | ".join(errors)
            issues.extend(f"{dataset}/{row.get('trial_id')}: {error}" for error in errors)
        trials.append(trial)
    if dataset == "oracle" and any(len(optima[key]) != 1 for key in SCENARIOS):
        issues.append("oracle: mỗi ca cần một kết quả vét cạn nhất quán qua mọi cấu hình.")
    return corpus, manifest, trials, optima


def _trial(row, dataset, method, duration):
    errors = [str(error) for key in ("validation_errors", "metadata_errors") for error in row.get(key, [])]
    if row.get("error"):
        errors.append(str(row["error"]))
    status = row.get("status")
    has_solution = status in ("OPTIMAL", "FEASIBLE")
    if (status not in STATUSES or row.get("has_solution") is not has_solution
            or row.get("validator_valid") is not (True if has_solution else None)):
        errors.append("Trạng thái nghiệm hoặc xác nhận hợp lệ không khớp.")
    if status == "OPTIMAL" and row.get("exact_optimal") is not True:
        errors.append("Thiếu xác nhận tối ưu nguyên.")
    if status == "UNKNOWN" and any(row.get(key) is not None for key in (
        "U", "T", "Z", "first_solution_seconds", "first_nonempty_seconds", "first_nonempty_total_seconds",
    )):
        errors.append("Lượt UNKNOWN không có căn cứ ghi mục tiêu hoặc thời điểm nghiệm.")
    params = dict(line.split(": ", 1) for line in row.get("parameters", "").splitlines() if ": " in line)
    if (row.get("time_limit_seconds") != 2 or params.get("max_time_in_seconds") != "2"
            or params.get("num_search_workers") != "1" or params.get("num_workers", "0") not in ("0", "1")
            or params.get("random_seed") != str(row["seed"])
            or params.get("linearization_level") != ("0" if row["config"] == "lin0" else "1")):
        errors.append("Thiết lập solver của lượt không khớp worker, seed, thời hạn hoặc cấu hình LP.")
    plan = row.get("plan", {})
    timing = row.get("metrics", {})
    trial = {
        "dataset": dataset, "trial_id": row.get("trial_id"), "case_id": row["case_id"],
        "method": method, "visit_minutes": duration, "config": row["config"], "seed": row["seed"],
        "n": row.get("n"),
        **{key: row.get(key) for key in ("first_solution_seconds", "first_nonempty_seconds",
                                         "first_nonempty_total_seconds", "U", "Z", "bound")},
        "solve_seconds": timing.get("solve_seconds"), "total_seconds": timing.get("total_seconds"),
        "stops": len(plan["stops"]) if has_solution and "stops" in plan else None,
        "ticket_vnd": plan.get("total_cost_vnd") if has_solution else None,
        "travel_minutes": row.get("T"), "return_time": plan.get("return_time") if has_solution else None,
        "status": status, "trip_status": row.get("trip_status"), "exact_optimal": row.get("exact_optimal"),
        "valid": row.get("validator_valid"),
        "oracle_conclusion": row.get("oracle_assessment", {}).get("conclusion"), "errors": None,
    }
    return trial, errors


def _check_cases(full, oracle, issues):
    main = {_scenario(case): case for case in full}
    reference = full[0]
    version = tuple(reference["data"].get(key) for key in VERSION_FIELDS)
    reference_places = {place["id"]: place for place in reference["places"]}
    base_ids = [place["id"] for place in reference["places"]]
    if len(reference_places) != len(base_ids):
        issues.append("full: danh sách ca gốc có mã địa điểm trùng.")
    for case in [*full, *oracle]:
        if any(not value for value in version) or tuple(case["data"].get(k) for k in VERSION_FIELDS) != version:
            issues.append(f"{case['id']}: phiên bản snapshot, ma trận hoặc căn cứ không giống ca gốc.")
        if ({k: v for k, v in case["request"].items() if k != "visit_minutes"} !=
                {k: v for k, v in reference["request"].items() if k != "visit_minutes"}):
            issues.append(f"{case['id']}: yêu cầu khách khác ca gốc ngoài thời lượng.")
        duration = case["request"]["visit_minutes"]
        for place in case["places"]:
            expected = reference_places.get(place["id"])
            if expected is not None and expected.get("access_mode") != "fixed_start":
                expected = {**expected, "visit_minutes": duration}
            if place != expected:
                issues.append(f"{case['id']}: dữ liệu hoặc thời lượng của {place['id']} khác ca gốc.")
    for case in full:
        if [place["id"] for place in case["places"]] != base_ids:
            issues.append(f"{case['id']}: tập điểm hoặc thứ tự khác ca gốc.")
    for method in ("osrm", "estimated"):
        short, long = (main.get((method, duration)) for duration in (45, 90))
        if short is not None and long is not None and short.get("travel_minutes") != long.get("travel_minutes"):
            issues.append(f"{method}: ma trận khác nhau giữa hai thời lượng.")
    oracle_ids = [place["id"] for place in oracle[0]["places"]]
    if not 1 <= len(oracle_ids) <= 8 or len(set(oracle_ids)) != len(oracle_ids) or set(oracle_ids) - set(base_ids):
        issues.append("oracle: cần một tập con từ một đến tám địa điểm của ca đầy đủ.")
    for case in oracle:
        if [place["id"] for place in case["places"]] != oracle_ids:
            issues.append(f"{case['id']}: tập con bộ vét cạn khác ca gốc.")
        parent = main.get(_scenario(case), {}).get("travel_minutes")
        if parent is not None:
            ids = [case["request"]["origin_id"], *oracle_ids]
            if case.get("travel_minutes") != {a: {b: parent[a][b] for b in ids} for a in ids}:
                issues.append(f"{case['id']}: ma trận tập con khác ma trận đầy đủ.")
    return reference["data"], reference["request"], len(base_ids), len(oracle_ids)


def _range(rows, key, digits=3):
    values = [row[key] for row in rows if row.get(key) is not None]
    if not values:
        return "—"
    number_format = f".{digits}f" if digits else "g"
    low, middle, high = (format(value, number_format) for value in (min(values), median(values), max(values)))
    return f"{middle} [{low}–{high}] ({len(values)}/{len(rows)})"


def _table(trials):
    lines = [
        "| Phương pháp | Phút/điểm | Cấu hình | Lượt | OPTIMAL | FEASIBLE | UNKNOWN | "
        "Nghiệm đầu tiên (s) | Lịch có điểm đầu tiên (s) | Lịch có điểm, gồm chuẩn bị (s) | "
        "Tổng xử lý (s) | Số điểm | Phút đi đường | Vé (VND) | U | Z | Cận trên Z |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: | "
        "---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    groups = defaultdict(list)
    for row in trials:
        groups[row["method"], row["visit_minutes"], row["config"]].append(row)
    for method, minutes in SCENARIOS:
        for config in CONFIGS:
            subset = groups[method, minutes, config]
            counts = Counter(row["status"] for row in subset)
            metrics = [
                *(_range(subset, key) for key in ("first_solution_seconds", "first_nonempty_seconds",
                                                  "first_nonempty_total_seconds", "total_seconds")),
                *(_range(subset, key, 0) for key in ("stops", "travel_minutes", "ticket_vnd", "U", "Z", "bound")),
            ]
            cells = [method, minutes, config, len(subset), *(counts[key] for key in STATUSES), *metrics]
            lines.append("| " + " | ".join(map(str, cells)) + " |")
    return lines


def write_report(folder: Path):
    """Write derived tables while preserving all trials, then reject invalid acceptance data."""
    folder = Path(folder)
    issues = []
    full, settings, trials, _ = _run(folder, "full", issues)
    oracle, _, checked, optima = _run(folder, "oracle", issues)
    if not full["cases"] or not oracle["cases"]:
        raise ValueError("Thiếu ca chạy đầy đủ hoặc ca đối chiếu vét cạn.")
    version, request, total_places, oracle_places = _check_cases(full["cases"], oracle["cases"], issues)
    with (folder / "trials.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=TRIAL_FIELDS)
        writer.writeheader()
        writer.writerows([*trials, *checked])

    status_counts = Counter(row["status"] for row in trials)
    valid = sum(row["valid"] is True for row in trials)
    matched = sum(row["oracle_conclusion"] == "optimal_match" and not row["errors"] for row in checked)
    graph = version.get("routing_graph", {})
    graph_info = [f"- OSRM {graph['osrm_version']} dùng dữ liệu OpenStreetMap chốt lúc "
                  f"`{graph['osm_timestamp']}`."] if graph.get("osrm_version") and graph.get("osm_timestamp") else []
    lines = [
        "# Kết quả thực nghiệm trên dữ liệu Đà Nẵng",
        "",
        f"Ngày tham quan {request['visit_date']}. Thử nghiệm chính dùng {total_places} điểm đủ điều kiện.",
        f"Snapshot `{version.get('snapshot_id')}`.",
        "",
        f"- SHA-256 ma trận `{version.get('matrix_sha256')}`.",
        f"- SHA-256 căn cứ giá vé và giờ mở cửa `{version.get('visit_data_sha256')}`.",
        f"- SHA-256 danh mục lập lịch `{version.get('catalog_sha256')}`.",
        *graph_info,
        f"- Khung giờ {request.get('start', '—')}–{request.get('end', '—')}, "
        f"ngân sách vé {request.get('budget_vnd', 0):,} VND, điểm xuất phát `{request['origin_id']}`. "
        "Thẻ sở thích gồm " + ", ".join(request.get("interests", [])) + ".",
        "- OSRM dùng thời gian ô tô làm tròn lên phút. Phương pháp estimated dùng "
        "`ceil(6 × khoảng cách Haversine tính bằng km)`. Hai phương pháp áp dụng cùng tập chặng ô tô.",
        f"- Dùng OR-Tools {settings.get('ortools')} và Python {settings.get('python')}. "
        f"Thứ tự chạy được trộn với seed {settings.get('order_seed')}.",
        "- Bốn cấu hình baseline, prune, hint và lin0 dùng cùng yêu cầu, một worker, "
        "seed 0, 1, 2 và giới hạn 2 giây trong CP-SAT. Mỗi cấu hình chạy với hai thời lượng "
        "45 và 90 phút mỗi điểm, theo ma trận OSRM và ma trận phút ước tính.",
        "",
        "## So sánh theo từng ca",
        "",
        f"Ghi nhận {len(trials)}/48 lượt, gồm " + ", ".join(f"{status_counts[status]} {status}" for status in STATUSES)
        + f". Có {valid}/{len(trials)} lịch qua bộ kiểm tra. "
        "Các ô số ghi trung vị [nhỏ nhất–lớn nhất] và số quan sát trên số lượt của đúng ca và cấu hình.",
        "",
        *_table(trials),
        "",
        "Nghiệm đầu tiên là nghiệm đầu tiên CP-SAT ghi nhận, kể cả lịch rỗng. Đồng hồ bắt đầu ngay trước "
        "lời gọi bộ giải. Lịch có điểm đầu tiên gồm chuẩn bị còn tính thời gian nạp yêu cầu, dựng mô hình, "
        "lọc cung và tạo gợi ý khi áp dụng. Tổng xử lý tính thêm trích xuất và kiểm tra lịch. "
        "Việc thu dữ liệu, tính ma trận, đọc và ghi tệp, và vét cạn diễn ra ngoài các khoảng đo này.",
        "",
        "Z là mục tiêu nguyên của bộ giải. Cận trên cũng tính theo Z. Phút đi đường gồm chiều quay về. "
        "FEASIBLE có nghiệm nhưng chưa chứng minh tối ưu. UNKNOWN chưa có nghiệm trả về. "
        "Ô trống trong CSV biểu thị chưa có số liệu. Số 0 biểu thị giá trị đã ghi nhận.",
        "",
        "## Đối chiếu bằng vét cạn",
        "",
        f"Tập con có {oracle_places} điểm. Có {matched}/16 lượt được CP-SAT chứng minh OPTIMAL "
        "và khớp nghiệm vét cạn, với seed 0 cho mỗi cấu hình.",
        "",
        *([oracle["selection"], ""] if oracle.get("selection") else []),
        "| Phương pháp | Phút/điểm | Tiện ích U | Đi đường T (phút) | Mục tiêu Z |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for method, minutes in SCENARIOS:
        expected = optima[method, minutes]
        values = next(iter(expected)) if len(expected) == 1 else ("—", "—", "—")
        lines.append("| " + " | ".join(map(str, (method, minutes, *values))) + " |")
    lines.extend(["", "[Chi tiết từng lượt](trials.csv) · [Dữ liệu đầy đủ](full/rows.json) · "
                  "[Đối chiếu vét cạn](oracle/rows.json).", ""])
    if issues:
        lines.extend(["## Lỗi kiểm tra", "", *(f"- {issue}" for issue in issues), ""])
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")
    if issues:
        raise ValueError(f"Có {len(issues)} lỗi kiểm tra. Xem {folder / 'report.md'}.")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Tạo báo cáo và bảng từng lượt thực nghiệm trên dữ liệu Đà Nẵng.")
    parser.add_argument("folder", type=Path)
    args = parser.parse_args(argv)
    try:
        write_report(args.folder)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Lỗi báo cáo: {error}", file=sys.stderr)
        return 1
    print(args.folder / "report.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
