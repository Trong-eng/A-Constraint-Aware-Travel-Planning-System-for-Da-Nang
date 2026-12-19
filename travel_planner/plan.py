"""Refresh or replay a Đà Nẵng dataset and plan a validated one-day itinerary."""

import argparse
import hashlib
import json
from math import isfinite
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory

from data_pipeline.__main__ import _decisions as registry_decisions
from data_pipeline.catalog.enrichment import enriched_catalog
from data_pipeline.catalog.visit import EVIDENCE_FILES, _evidence, _json, bind_catalog
from data_pipeline.paths import DATA_DIR, ROUTING_RULES, VISIT_RULES
from data_pipeline.routing.matrix import DEFAULT_DECISIONS, DEFAULT_GRAPH, _decisions as coordinates_decisions
from data_pipeline.routing.matrix import _json as matrix_json, build_snapshot_matrix
from data_pipeline.routing.osrm import RoutingError
from data_pipeline.snapshot import _snapshot_dir, capture_sources, publish, replay

from .greedy_hint import apply_greedy_hint
from .models import Place
from .solver import SolverError, plan_trip
from .solver_input import parse_request, prepare_solver_input
from .validator import validate_plan


REVIEWED_SNAPSHOT = "b4-8e2fba578efd72824581fe19"


def _read(path):
    return json.loads(path.read_bytes())


def _sha256(content):
    return hashlib.sha256(content).hexdigest()


def _require_empty_directory(destination):
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ValueError(f"Thư mục đã có nội dung: {destination}.")
    for parent in destination.parents:
        if parent.exists():
            if not parent.is_dir():
                raise ValueError(f"Đường dẫn xuất kết quả nằm dưới một tệp: {parent}.")
            break


def _save_directory(destination, files):
    _require_empty_directory(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination.parent, prefix=".plan-") as temporary:
        staged = Path(temporary) / "files"
        staged.mkdir()
        for name, body in files.items():
            (staged / name).write_bytes(body)
        os.rename(staged, destination)


def load_saved_dataset(data, manifest, request, requested_dataset=None, *, force_enriched=False):
    """Read verified solver inputs and indicate whether the enriched hint applies."""
    if requested_dataset is not None:
        paths = requested_dataset / "matrix.json", requested_dataset / "catalog.json"
        return (*_load_dataset(data, manifest, paths), False)

    snapshot_id = manifest["snapshot_id"]
    research = data / "enriched" / "research.json"
    if force_enriched or (research.is_file() and _read(research)["snapshot_id"] == snapshot_id):
        matrix_path, matrix_bytes, catalog_bytes = enriched_catalog(data, manifest, request)
        dated = data / "enriched" / "dated" / request["visit_date"] / _sha256(catalog_bytes) / "catalog.json"
        published = dated if dated.is_file() and dated.read_bytes() == catalog_bytes else None
        dataset = _decode_dataset(data, manifest, matrix_path, published, matrix_bytes, catalog_bytes)
        return (*dataset, True)

    visit_date, origin = request["visit_date"], request["origin_id"]
    matrix = data / "routing" / snapshot_id / "matrix.json"
    catalog = data / "visit" / visit_date / snapshot_id / "catalog.json"
    candidates = {}
    if matrix.is_file() and catalog.is_file() and _read(catalog)["origin_id"] == origin:
        candidates[_sha256(catalog.read_bytes())] = (matrix, catalog)
    for path in sorted((data / "planning-datasets" / snapshot_id).glob("*/catalog.json")):
        head = _read(path)
        if head["case"]["visit_date"] == visit_date and head["origin_id"] == origin:
            candidates[path.parent.name] = (path.with_name("matrix.json"), path)
    if not candidates:
        raise ValueError(f"Chưa có bộ dữ liệu đã lưu cho {snapshot_id}, ngày {visit_date}, điểm xuất phát {origin}.")
    if len(candidates) > 1:
        versions = ", ".join(candidates)
        raise ValueError(f"Có nhiều phiên bản ({versions}); cần chọn bằng --dataset-dir.")
    return (*_load_dataset(data, manifest, next(iter(candidates.values()))), False)


def _load_dataset(data, manifest, paths):
    matrix_path, catalog_path = paths
    return _decode_dataset(data, manifest, matrix_path, catalog_path, matrix_path.read_bytes(), catalog_path.read_bytes())


def _decode_dataset(data, manifest, matrix_path, catalog_path, matrix_bytes, catalog_bytes):
    matrix, catalog = json.loads(matrix_bytes), json.loads(catalog_bytes)
    if matrix["snapshot_id"] != manifest["snapshot_id"] or catalog["snapshot_id"] != manifest["snapshot_id"]:
        raise ValueError("Danh mục và ma trận phải thuộc cùng snapshot được yêu cầu.")
    if (matrix["places_sha256"] != manifest["outputs_sha256"]["places.json"]
            or catalog["matrix_sha256"] != _sha256(matrix_bytes)):
        raise ValueError("SHA-256 của ma trận hoặc danh sách địa điểm không khớp dữ liệu đã lưu.")
    catalog_hash = _sha256(catalog_bytes)
    archive = catalog_path.resolve().parent if catalog_path is not None else None
    if (archive is not None and archive.parent.name == manifest["snapshot_id"] and archive.parent.parent.name == "planning-datasets"
            and archive.name != catalog_hash):
        raise ValueError("SHA-256 của danh mục không khớp phiên bản được lưu.")
    if matrix["service_errors"]:
        raise ValueError("Ma trận còn lỗi kỹ thuật OSRM.")
    return matrix, catalog, {
        "snapshot_id": manifest["snapshot_id"],
        "places_sha256": matrix["places_sha256"],
        "matrix_sha256": catalog["matrix_sha256"],
        "visit_data_sha256": catalog["visit_data_sha256"],
        "catalog_sha256": catalog_hash,
        "matrix_path": os.path.relpath(matrix_path, data),
        "catalog_path": os.path.relpath(catalog_path, data) if catalog_path is not None else None,
        "routing_graph": matrix["routing"]["metadata"],
        "visit_case": catalog["case"],
    }


def _refresh_plan(args, raw_request, request):
    case = _read(VISIT_RULES / "visit_case.json")
    if raw_request["visit_date"] != case["visit_date"]:
        raise ValueError(f"Bộ căn cứ giờ và vé hiện áp dụng cho ngày {case['visit_date']}.")
    origin = _read(args.origin or DATA_DIR / "origin-ga-da-nang.json")
    if request.origin_id != origin["place_id"]:
        raise ValueError("Điểm xuất phát trong yêu cầu phải khớp tệp --origin.")

    from data_pipeline.catalog.refresh_evidence import align_reviewed_data

    reference = _snapshot_dir(DATA_DIR, REVIEWED_SNAPSHOT)
    replay(DATA_DIR, REVIEWED_SNAPSHOT)
    reference_places = _read(reference / "places.json")
    evidence = _evidence(EVIDENCE_FILES, case)
    coordinate_data = coordinates_decisions([ROUTING_RULES / name for name in DEFAULT_DECISIONS], required=True)
    graph = _read(args.graph_metadata)
    taxonomy = _read(VISIT_RULES / "visit_taxonomy.json")
    result = None

    def prepare(manifest):
        nonlocal result
        snapshot = _snapshot_dir(args.data_dir, manifest["snapshot_id"])
        places = _read(snapshot / "places.json")
        places_evidence, verified_coordinates = align_reviewed_data(places, reference_places, evidence, coordinate_data)
        for place in places:
            for category in place["categories"]:
                taxonomy["category_tags"].setdefault(category, [])
        matrix = build_snapshot_matrix(
            snapshot, origin, verified_coordinates, graph, args.osrm,
            args.data_dir / "routing" / "osrm-cache.sqlite3",
        )
        if matrix["service_errors"]:
            detail = matrix["service_errors"][0]
            raise RoutingError(f"OSRM chưa tính xong {len(matrix['service_errors'])} khối: {detail['message']}")
        matrix_bytes = (matrix_json(matrix) + "\n").encode("utf-8")
        catalog = bind_catalog(snapshot, manifest, matrix_bytes, places_evidence, case, taxonomy)
        catalog_bytes = _json(catalog).encode("utf-8")
        folder = args.data_dir / "planning-datasets" / snapshot.name / _sha256(catalog_bytes)
        dataset_paths = folder / "matrix.json", folder / "catalog.json"
        if folder.exists():
            if tuple(path.read_bytes() for path in dataset_paths) != (matrix_bytes, catalog_bytes):
                raise ValueError(f"Dữ liệu đã lưu bị thay đổi: {folder}.")
        else:
            _save_directory(folder, {"matrix.json": matrix_bytes, "catalog.json": catalog_bytes})
        result = _plan_dataset(args, _load_dataset(args.data_dir, manifest, dataset_paths), raw_request, request)

    publish(args.data_dir, capture_sources(), registry_decisions(None), prepare=prepare)
    return result


def _plan_dataset(args, dataset, raw_request, request, *, use_hint=False):
    matrix, catalog, version = dataset
    native_request, native_places, travel = prepare_solver_input(raw_request, catalog, matrix, args.method)
    places = [Place.from_dict(place) for place in native_places]
    add_hint = apply_greedy_hint if use_hint or catalog.get("format") == 2 else None
    plan = plan_trip(request, places, travel, time_limit_seconds=args.time_limit, add_hint=add_hint)
    errors = [] if plan.status == "unknown" else validate_plan(request, places, travel, plan)
    if errors:
        raise SolverError("Lịch không hợp lệ: " + " | ".join(errors))
    result = {
        **plan.to_dict(),
        "request": native_request,
        "data": version,
        "method": args.method,
        "coverage": catalog["coverage"],
        "excluded_places": [
            {"place_id": row["place_id"], "name": row["name"], "reasons": row["exclusion_reasons"]}
            for row in catalog["places"] if not row["solver_eligible"]
        ],
        "validation": {"valid": None if plan.status == "unknown" else True, "errors": []},
    }
    if args.output_dir:
        case = {
            "id": f"B4-{args.method}-{request.visit_minutes}m", "split": "b4", "group": "danang",
            "n": len(native_places), "request": native_request, "places": native_places,
            "travel_minutes": travel, "method": args.method, "data": version,
        }
        _save_directory(args.output_dir, {
            name: _json(value).encode("utf-8")
            for name, value in (("request.json", native_request), ("places.json", native_places),
                                ("travel_minutes.json", travel), ("plan.json", result),
                                ("corpus.json", {"schema_version": 1, "cases": [case]}))
        })
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Lập lịch tham quan Đà Nẵng trong một ngày từ dữ liệu du lịch Đà Nẵng.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--refresh", action="store_true", help="Thu lại hai nguồn và tính dữ liệu cho ca đã kiểm chứng.")
    mode.add_argument("--snapshot", metavar="ID", help="Dùng snapshot đã lưu (hoặc latest), không truy cập mạng.")
    parser.add_argument("--request", required=True, type=Path, help="Tệp JSON yêu cầu chuyến đi.")
    parser.add_argument("--method", choices=("osrm", "estimated"), default="osrm")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--output-dir", type=Path, help="Thư mục mới hoặc rỗng để lưu lịch, đầu vào và ca thí nghiệm.")
    parser.add_argument("--dataset-dir", type=Path, help="Thư mục matrix.json và catalog.json khi tái lập.")
    parser.add_argument("--enriched", action="store_true", help="Dùng dữ liệu bổ sung theo ngày đi trong yêu cầu.")
    parser.add_argument("--origin", type=Path, help="Tệp tọa độ điểm xuất phát đã xác minh khi cập nhật.")
    parser.add_argument("--osrm", default="http://127.0.0.1:5000")
    parser.add_argument("--graph-metadata", type=Path, default=DEFAULT_GRAPH)
    parser.add_argument("--time-limit", type=float, default=10.0, help="Số giây tối đa cho CP-SAT.")
    args = parser.parse_args(argv)
    if args.refresh and args.dataset_dir:
        parser.error("--dataset-dir dùng cùng --snapshot.")
    if args.enriched and (args.refresh or args.dataset_dir):
        parser.error("--enriched dùng cùng --snapshot và tự chọn bộ dữ liệu bổ sung.")
    if args.snapshot and args.origin:
        parser.error("--origin dùng cùng --refresh.")
    if not isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error("--time-limit phải là số giây hữu hạn lớn hơn 0.")

    try:
        if args.output_dir:
            _require_empty_directory(args.output_dir)
        raw_request = _read(args.request)
        request = parse_request(raw_request)
        if args.refresh:
            result = _refresh_plan(args, raw_request, request)
        else:
            manifest = replay(args.data_dir, args.snapshot)
            matrix, catalog, version, use_hint = load_saved_dataset(
                args.data_dir, manifest, raw_request, args.dataset_dir, force_enriched=args.enriched,
            )
            result = _plan_dataset(args, (matrix, catalog, version), raw_request, request, use_hint=use_hint)
    except (OSError, sqlite3.Error, SolverError, RoutingError, RuntimeError) as error:
        print(f"Lập lịch: {error}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, ValueError) as error:
        print(f"Lập lịch: {error}", file=sys.stderr)
        return 2

    print(_json(result), end="")
    return 3 if result["status"] == "unknown" else 0


if __name__ == "__main__":
    raise SystemExit(main())
