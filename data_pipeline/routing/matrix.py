"""Build and export the travel matrix for a saved place snapshot."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import csv
import hashlib
from io import StringIO
import json
from math import asin, ceil, cos, radians, sin, sqrt
import os
from pathlib import Path
import sqlite3
import sys
from tempfile import NamedTemporaryFile

from ..paths import DATA_DIR, ROOT, ROUTING_RULES
from ..snapshot import _snapshot_dir
from .coordinates import coordinate, load_points
from .osrm import OSRM, RoutingError


DEFAULT_GRAPH = ROOT / "docker" / "osrm" / "road-graph.json"
DEFAULT_DECISIONS = ("coordinates_source_audit.json", "coordinates_reviewed.json", "coordinates_local.json")
ROUTING_POLICY = {"version": 1, "exclude": ["ferry"]}


def haversine_km(first, second):
    lon1, lat1 = map(radians, first)
    lon2, lat2 = map(radians, second)
    chord = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * 6371.0088 * asin(sqrt(min(1, chord)))


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def _chunks(values, limit):
    for index in range(0, len(values), limit):
        yield values[index:index + limit]


def _setup_cache(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS snap (
            namespace TEXT NOT NULL, point TEXT NOT NULL, result TEXT NOT NULL,
            PRIMARY KEY (namespace, point)
        );
        CREATE TABLE IF NOT EXISTS pair (
            namespace TEXT NOT NULL, origin TEXT NOT NULL, destination TEXT NOT NULL,
            metres REAL, seconds REAL,
            PRIMARY KEY (namespace, origin, destination)
        );
    """)


def _road_data(point_lookup, osrm, graph, cache_path, radius, block_size):
    namespace = hashlib.sha256(_json([graph, ROUTING_POLICY, radius]).encode()).hexdigest()
    points = {coord: _json(coord) for coord in dict.fromkeys(point_lookup.values()) if coord is not None}
    snaps, routes, errors = {}, {}, []
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(cache_path, timeout=30)) as db:
        _setup_cache(db)
        stored_snaps = dict(db.execute("SELECT point, result FROM snap WHERE namespace = ?", (namespace,)))
        for coord, key in points.items():
            if key in stored_snaps:
                snaps[coord] = json.loads(stored_snaps[key])
                continue
            try:
                snap = osrm.nearest(coord, radius)
            except RoutingError as error:
                snaps[coord] = {"status": "service_error"}
                errors.append({"step": "nearest", "coordinate": coord, "message": str(error)})
                continue
            snaps[coord] = snap
            with db:
                db.execute("INSERT OR REPLACE INTO snap VALUES (?, ?, ?)", (namespace, key, _json(snap)))

        active = [coord for coord in points if snaps[coord]["status"] == "snapped"]
        lookup = {points[coord]: coord for coord in active}
        for src, dst, metres, seconds in db.execute(
            "SELECT origin, destination, metres, seconds FROM pair WHERE namespace = ?", (namespace,)
        ):
            if src in lookup and dst in lookup:
                routes[lookup[src], lookup[dst]] = (metres, seconds)
        missing = defaultdict(list)
        for origin in active:
            gaps = tuple(dest for dest in active if (origin, dest) not in routes)
            if gaps:
                missing[gaps].append(origin)
        hints = {coord: snaps[coord].get("hint") for coord in active}
        for destinations, origins in missing.items():
            for origin_block in _chunks(origins, block_size):
                for dest_block in _chunks(destinations, block_size):
                    try:
                        table = osrm.table(origin_block, dest_block, radius, hints=hints)
                    except RoutingError as error:
                        errors.append({"step": "table", "sources": origin_block, "destinations": dest_block,
                                       "message": str(error)})
                        continue
                    entries = []
                    for origin, row in zip(origin_block, table, strict=True):
                        for dest, (metres, seconds) in zip(dest_block, row, strict=True):
                            routes[origin, dest] = (metres, seconds)
                            entries.append((namespace, points[origin], points[dest], metres, seconds))
                    with db:
                        db.executemany("INSERT OR REPLACE INTO pair VALUES (?, ?, ?, ?, ?)", entries)
    by_id = {}
    for pid, point in point_lookup.items():
        by_id[pid] = {key: value for key, value in snaps.get(point, {}).items() if key != "hint"}
    return by_id, routes, errors


def _road_pair(p, q, a, b, snaps, routes):
    if a is None or b is None:
        return "missing_coordinates", None, None
    statuses = {snaps[p]["status"], snaps[q]["status"]}
    if "no_car_access" in statuses:
        return "no_car_route", None, None
    if "service_error" in statuses:
        return "service_error", None, None
    if "no_segment" in statuses:
        return "snap_unresolved", None, None
    if a != b and (a, b) not in routes:
        return "service_error", None, None
    metres, seconds = (0, 0) if a == b else routes[a, b]
    if metres is None and seconds is None:
        return "no_car_route", None, None
    return "ok", float(metres), float(seconds)


def build_matrix(points, osrm, graph, cache_path, *, max_snap_metres=350, block_size=25):
    if not 1 <= max_snap_metres <= 5000 or not 1 <= block_size <= 50:
        raise ValueError("Giới hạn ghim đường (m) phải trong 1–5000, kích thước khối trong 1–50.")
    ids = [p["place_id"] for p in points]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Danh sách ma trận rỗng hoặc có mã điểm trùng.")
    locations = {p["place_id"]: coordinate(p) for p in points}
    lookup = {
        p["place_id"]: locations[p["place_id"]]
        for p in points if p.get("road_access") != "no_car"
    }
    snaps, routes, errors = _road_data(lookup, osrm, graph, cache_path, max_snap_metres, block_size)
    for pid in ids:
        if pid not in snaps:
            snaps[pid] = {"status": "no_car_access"}
        elif locations[pid] is None:
            snaps[pid] = {"status": "missing_coordinates"}

    metric_names = ("haversine_km", "estimated_minutes", "road_status", "osrm_distance_m", "osrm_duration_s")
    metrics = {name: [] for name in metric_names}
    counts = Counter()
    points_with_routes = set()
    for p in ids:
        rows = {name: [] for name in metric_names}
        a = locations[p]
        for q in ids:
            b = locations[q]
            direct = 0 if p == q else haversine_km(a, b) if a is not None and b is not None else None
            road = ("diagonal", 0, 0) if p == q else _road_pair(p, q, a, b, snaps, routes)
            values = (direct, ceil(6 * direct) if direct is not None else None, *road)
            for name, value in zip(metric_names, values, strict=True):
                rows[name].append(value)
            counts[road[0]] += 1
            if road[0] == "ok":
                points_with_routes.update([p, q])
        for name in metric_names:
            metrics[name].append(rows[name])
    place_ids = set(ids[1:])
    origin_reachable = sum(
        metrics["road_status"][0][i] == "ok" and metrics["road_status"][i][0] == "ok"
        for i in range(1, len(ids))
    )
    return {
        "format": 1,
        "node_ids": ids,
        "origin_id": ids[0],
        "nodes": points,
        "routing": {"metadata": graph, **ROUTING_POLICY, "max_snap_metres": max_snap_metres},
        "snaps": snaps,
        **metrics,
        "coverage": {
            "places": len(place_ids),
            "axis_size": len(ids),
            "total_cells": len(ids) ** 2,
            "directed_off_diagonal": len(ids) * (len(ids) - 1),
            "points_with_coordinates": sum(locations[pid] is not None for pid in place_ids),
            "places_with_car_routes": len(points_with_routes & place_ids),
            "places_reachable_both_ways_from_origin": origin_reachable,
            "road_cells": {status: counts[status] for status in
                           ("diagonal", "ok", "no_car_route", "missing_coordinates", "snap_unresolved", "service_error")},
            "air_distance_cells": sum(value is not None for row in metrics["haversine_km"] for value in row),
            "coordinate_status": dict(Counter(p.get("status", "provided") for p in points[1:])),
            "snap_status": dict(Counter(snaps[pid]["status"] for pid in place_ids)),
        },
        "service_errors": errors,
    }


def export_solver(matrix, trip_minutes, selected_ids=None):
    if type(trip_minutes) is not int or trip_minutes <= 0:
        raise ValueError("Tổng số phút của chuyến phải là số nguyên dương.")
    ids = matrix["node_ids"] if selected_ids is None else selected_ids
    index = {pid: i for i, pid in enumerate(matrix["node_ids"])}
    if (not isinstance(ids, list) or matrix["origin_id"] not in ids or len(ids) != len(set(ids))
            or any(pid not in index for pid in ids)):
        raise ValueError("Danh sách xuất phải có điểm xuất phát và các mã điểm hợp lệ không trùng.")
    car, estimated = {}, {}
    no_route = trip_minutes + 1
    for p in ids:
        i = index[p]
        car[p], estimated[p] = {}, {}
        for q in ids:
            j = index[q]
            status = matrix["road_status"][i][j]
            if status in {"ok", "diagonal"}:
                car[p][q] = ceil(matrix["osrm_duration_s"][i][j] / 60)
                estimated[p][q] = matrix["estimated_minutes"][i][j]
            elif status == "no_car_route":
                car[p][q] = estimated[p][q] = no_route
            else:
                raise ValueError(f"{p} → {q}: {status}. Cần xử lý dữ liệu trước khi xuất.")
    return {"origin_id": matrix["origin_id"], "node_ids": ids, "blocked_minutes": no_route,
            "osrm_minutes": car, "estimated_minutes": estimated}


def _read(path):
    return json.loads(path.read_bytes())


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=".matrix-", delete=False) as stream:
        staged = Path(stream.name)
        try:
            stream.write(content.encode("utf-8"))
            stream.close()
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)


def _decisions(files, *, required=False):
    merged = {}
    for path in files:
        if required or path.exists():
            values = _read(path)
            if not isinstance(values, dict):
                raise ValueError(f"{path}: cần một đối tượng quyết định theo place_id.")
            overlap = set(values) & set(merged)
            if overlap:
                raise ValueError(f"{path}: đồng thời có nhiều quyết định cho {sorted(overlap)}.")
            merged.update(values)
    return merged


def _coordinate_csv(points, snaps):
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow([
        "place_id", "name", "role", "latitude", "longitude", "coordinate_status", "kind", "checked_at",
        "road_access", "snap_status", "snap_latitude", "snap_longitude", "snap_distance_m", "snap_street",
        "reason", "evidence",
    ])
    point_fields = ("place_id", "name", "role", "latitude", "longitude", "status", "kind", "checked_at", "road_access")
    snap_fields = ("status", "latitude", "longitude", "distance_m", "street")
    for point in points:
        snap = snaps[point["place_id"]]
        writer.writerow([*(point.get(key) for key in point_fields), *(snap.get(key) for key in snap_fields),
                         point["reason"], _json(point["evidence"])])
    return output.getvalue()


def build_snapshot_matrix(snapshot, origin, decisions, graph, osrm_endpoint, cache_path, *,
                          max_snap_metres=350, block_size=25):
    place_file = snapshot / "places.json"
    raw_places = place_file.read_bytes()
    saved_manifest = _read(snapshot / "manifest.json")
    checksum = hashlib.sha256(raw_places).hexdigest()
    if saved_manifest["outputs_sha256"]["places.json"] != checksum:
        raise ValueError("Danh sách địa điểm đã thay đổi kể từ lúc công bố snapshot.")
    points = load_points(json.loads(raw_places), decisions, origin, snapshot.name)
    if (not isinstance(graph, dict) or graph.get("vehicle_profile") != "car"
            or not all(graph.get(key) for key in ("osm_timestamp", "extract_sha256", "osrm_version", "source_url"))):
        raise ValueError("Metadata OSRM cần phiên bản, ngày bản đồ, nguồn, SHA-256 và profile car.")
    west, south, east, north = graph["bbox"]
    for point in points:
        position = coordinate(point)
        if position and not (west <= position[0] <= east and south <= position[1] <= north):
            raise ValueError(f"{point['name']}: tọa độ nằm ngoài vùng dữ liệu OSRM đã lưu.")
    osrm = OSRM(osrm_endpoint, data_version=graph["osm_timestamp"])
    if osrm.nearest(coordinate(points[0]), max_snap_metres)["status"] != "snapped":
        raise ValueError("Điểm xuất phát không ghim được vào mạng đường của OSRM.")
    result = build_matrix(
        points, osrm, graph, cache_path, max_snap_metres=max_snap_metres, block_size=block_size,
    )
    result["snapshot_id"] = snapshot.name
    result["places_sha256"] = checksum
    result["coordinates_sha256"] = hashlib.sha256(_json(points).encode()).hexdigest()
    return result


def _build_for_cli(args):
    snapshot = _snapshot_dir(args.data_dir, args.snapshot)
    decisions = _decisions(args.coordinates or [ROUTING_RULES / filename for filename in DEFAULT_DECISIONS],
                          required=args.coordinates is not None)
    result = build_snapshot_matrix(
        snapshot, _read(args.origin), decisions, _read(args.graph_metadata), args.osrm,
        args.cache or args.data_dir / "routing" / "osrm-cache.sqlite3",
        max_snap_metres=args.max_snap_metres, block_size=args.block_size,
    )
    points = result["nodes"]
    report = {
        "snapshot_id": snapshot.name, "origin_id": result["origin_id"], **result["coverage"],
        "coordinates_sha256": result["coordinates_sha256"],
        "point_issues": [
            {"place_id": point["place_id"], "name": point["name"], "snap": result["snaps"][point["place_id"]]}
            for point in points if result["snaps"][point["place_id"]]["status"] != "snapped"
        ],
    }
    destination = args.output_dir or args.data_dir / "routing" / snapshot.name
    suffix = ".partial" if result["service_errors"] else ""
    formatted_report = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    _write(destination / f"matrix{suffix}.json", _json(result) + "\n")
    _write(destination / f"coverage{suffix}.json", formatted_report)
    _write(destination / f"coordinates{suffix}.csv", _coordinate_csv(points, result["snaps"]))
    print(formatted_report, end="")
    if suffix:
        print(f"OSRM báo lỗi. Xem {destination / 'matrix.partial.json'}.", file=sys.stderr)
        return 1
    for name in ("matrix.partial.json", "coverage.partial.json", "coordinates.partial.csv"):
        (destination / name).unlink(missing_ok=True)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ma trận di chuyển cho một snapshot địa điểm Đà Nẵng.")
    modes = parser.add_subparsers(dest="mode", required=True)
    build = modes.add_parser("build", help="Tính hoặc tiếp tục ma trận từ OSRM cục bộ.")
    build.add_argument("--data-dir", type=Path, default=DATA_DIR)
    build.add_argument("--snapshot", default="latest")
    build.add_argument("--origin", type=Path, default=DATA_DIR / "origin-ga-da-nang.json")
    build.add_argument("--coordinates", action="append", type=Path, help="Tệp quyết định tọa độ. Có thể lặp.")
    build.add_argument("--osrm", default="http://127.0.0.1:5000")
    build.add_argument("--graph-metadata", type=Path, default=DEFAULT_GRAPH)
    build.add_argument("--cache", type=Path)
    build.add_argument("--output-dir", type=Path)
    build.add_argument("--max-snap-metres", type=int, default=350)
    build.add_argument("--block-size", type=int, default=25)
    export = modes.add_parser("export", help="Xuất hai ma trận số nguyên cùng tập cung.")
    export.add_argument("--matrix", required=True, type=Path)
    export.add_argument("--trip-minutes", required=True, type=int)
    export.add_argument("--point-ids", type=Path, help="Tệp JSON danh sách place_id đã chọn, gồm điểm xuất phát.")
    export.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.mode == "build":
            return _build_for_cli(args)
        selected = _read(args.point_ids) if args.point_ids else None
        _write(args.output, _json(export_solver(_read(args.matrix), args.trip_minutes, selected)) + "\n")
        return 0
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, RoutingError) as error:
        print(f"Ma trận: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
