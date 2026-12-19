"""Prepare Đà Nẵng cases from saved travel data for the CP-SAT runner."""

import argparse
from pathlib import Path
import sys

from data_pipeline.catalog.visit import _json
from data_pipeline.paths import DATA_DIR
from data_pipeline.snapshot import replay
from evaluation.oracle import evaluate_route
from travel_planner.plan import _read, _save_directory, load_saved_dataset
from travel_planner.solver_input import METHODS, parse_request, prepare_solver_input


DURATIONS = (45, 90)
ORACLE_SIZE = 7
SELECTION = (
    "Ưu tiên một điểm công bố giờ nhận khách cuối, điểm vé cao nhất trong ngân sách, "
    "điểm vượt ngân sách có khứ hồi ngắn nhất, điểm mở muộn nhất còn kịp ghé 45 phút "
    "và quay về, rồi điểm miễn phí khớp nhiều sở thích nhất. Điền đủ tối đa 7 bằng "
    "các điểm khứ hồi OSRM ngắn nhất. Mọi tiêu chí đồng hạng ưu tiên khứ hồi ngắn hơn, "
    "sau đó mã địa điểm. Dùng cùng tập cho cả bốn ca."
)


def _restrict(case, selected):
    places = [place for place in case["places"] if place["id"] in selected]
    nodes = [case["request"]["origin_id"], *(place["id"] for place in places)]
    travel = case["travel_minutes"]
    return {
        **case, "places": places, "n": len(places),
        "travel_minutes": {source: {dest: travel[source][dest] for dest in nodes} for source in nodes},
    }


def _can_visit_alone(case, place):
    pid = place["id"]
    return evaluate_route(_restrict(case, {pid}), [pid])["feasible"]


def _oracle_ids(case):
    origin = case["request"]["origin_id"]
    travel = case["travel_minutes"]
    budget = case["request"]["budget_vnd"]
    interests = set(case["request"]["interests"])
    nearest = sorted(case["places"], key=lambda p: (travel[origin][p["id"]] + travel[p["id"]][origin], p["id"]))
    selected = set()

    def take(matches, priority):
        candidates = [place for place in nearest if place["id"] not in selected and matches(place)]
        best = max(candidates, key=priority, default=None)
        if best is not None:
            selected.add(best["id"])

    take(lambda p: "last_admission" in p, lambda p: 0)
    take(lambda p: 0 < p["ticket_vnd"] <= budget, lambda p: p["ticket_vnd"])
    take(lambda p: p["ticket_vnd"] > budget, lambda p: 0)
    take(lambda p: _can_visit_alone(case, p), lambda p: p["open"])
    take(lambda p: p["ticket_vnd"] == 0, lambda p: len(interests.intersection(p["tags"])))
    remaining = [place["id"] for place in nearest if place["id"] not in selected]
    selected.update(remaining[:ORACLE_SIZE - len(selected)])
    return selected


def build_corpora(request, matrix, catalog, version):
    cases = []
    for method in METHODS:
        for duration in DURATIONS:
            native_request, places, travel = prepare_solver_input({**request, "visit_minutes": duration}, catalog,
                                                                 matrix, method)
            case = {
                "id": f"B4-{method}-{duration}m", "split": "b4", "group": "danang", "method": method,
                "n": len(places), "request": native_request, "places": places, "travel_minutes": travel,
                "data": version,
            }
            # A one-stop witness establishes nonempty feasibility without solving the full instance.
            witness = next((place["id"] for place in places if _can_visit_alone(case, place)), None)
            if witness is not None:
                case["witness_route"] = [witness]
            cases.append(case)

    reference = next(case for case in cases if case["method"] == "osrm"
                     and case["request"]["visit_minutes"] == DURATIONS[0])
    selected = _oracle_ids(reference)
    small_cases = []
    for case in cases:
        small = _restrict(case, selected)
        small.pop("witness_route", None)
        small.update(id=case["id"].replace("B4-", "B4-oracle-", 1), split="b4-oracle")
        small_cases.append(small)

    return {"schema_version": 1, "cases": cases}, {
        "schema_version": 1, "selection": SELECTION, "cases": small_cases,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Xuất bộ ca Đà Nẵng từ ma trận và danh mục đã lưu.")
    parser.add_argument("--snapshot", required=True, metavar="ID")
    parser.add_argument("--request", type=Path, default=DATA_DIR / "request-example.json")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--dataset-dir", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        request = _read(args.request)
        parse_request(request)
        manifest = replay(args.data_dir, args.snapshot)
        matrix, catalog, version, _ = load_saved_dataset(args.data_dir, manifest, request, args.dataset_dir)
        full, small = build_corpora(request, matrix, catalog, version)
        _save_directory(args.output_dir, {"corpus.json": _json(full).encode(),
                                           "oracle-corpus.json": _json(small).encode()})
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Lỗi tạo bộ ca: {error}", file=sys.stderr)
        return 1
    print(f"{manifest['snapshot_id']}: {len(full['cases'])} ca đầy đủ, {len(small['cases'])} ca vét cạn.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
