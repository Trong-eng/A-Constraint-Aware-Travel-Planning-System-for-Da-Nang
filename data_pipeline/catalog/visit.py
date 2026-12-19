"""Prepare a date-scoped visit catalog and its solver eligibility report."""

import argparse
from collections import Counter
import csv
from datetime import date
import hashlib
from io import StringIO
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit

from travel_planner.models import parse_time

from ..paths import DATA_DIR, VISIT_RULES
from ..registry import normalized
from ..routing.matrix import _write
from ..snapshot import _snapshot_dir


EVIDENCE_FILES = tuple(VISIT_RULES / f"visit_evidence_{number}.json" for number in range(1, 5))
EVIDENCE_TYPES = {"operator", "authority", "tourism_portal", "publisher"}
ROAD_STATES = {"ok", "missing_coordinates", "no_car_route", "snap_unresolved", "service_error"}
CASE_FIELDS = ("visit_date", "timezone", "ticket_type", "nationality", "resident_danang")
AREA_NAMES = {"da nang": "Đà Nẵng", "hoi an": "Hội An", "quang nam": "Quảng Nam (cũ)",
              "da nang hue": "Đà Nẵng – Huế"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _date(value):
    if not _text(value) or date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Ngày không hợp lệ: {value!r}.")
    return date.fromisoformat(value)


def _check_claim(claim, allowed, checked_on):
    if claim.get("status") not in allowed or not _text(claim.get("condition")):
        raise ValueError("Cần trạng thái và điều kiện áp dụng.")
    evidence = claim.get("evidence")
    if not isinstance(evidence, list) or (not evidence and claim["status"] != "unknown"):
        raise ValueError("Thiếu căn cứ cho trường đã xác định.")
    for item in evidence:
        url = urlsplit(item.get("url", ""))
        if (url.scheme != "https" or not url.hostname or item.get("source_type") not in EVIDENCE_TYPES
                or not _text(item.get("note"))):
            raise ValueError("Nguồn cần URL HTTPS, loại nguồn và ghi chú kiểm chứng.")
        if _date(item.get("checked_on")) > checked_on:
            raise ValueError("Nguồn có ngày kiểm tra sau ngày chốt dữ liệu.")


def _validate_ticket(ticket, checked_on):
    _check_claim(ticket, {"known", "unknown"}, checked_on)
    amount = ticket["amount_vnd"]
    if ticket["status"] == "known":
        if type(amount) is not int or amount < 0:
            raise ValueError("Giá vé phải là số nguyên VND không âm.")
    elif amount is not None:
        raise ValueError("Giá vé chưa xác định phải để trống.")


def _visit_windows(hours, checked_on):
    _check_claim(hours, {"known", "closed", "unknown"}, checked_on)
    if hours.get("access_mode", "continuous") not in {"continuous", "fixed_start"}:
        raise ValueError("Kiểu khung giờ không hợp lệ.")
    windows = hours["windows"]
    if not isinstance(windows, list) or bool(windows) != (hours["status"] == "known"):
        raise ValueError("Số khung giờ không khớp với trạng thái mở cửa.")
    previous_end = -1
    result = []
    for interval in windows:
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("Mỗi khung giờ cần giờ mở và giờ đóng.")
        start_text, end_text = interval
        start = parse_time(start_text)
        end = 1440 if end_text == "24:00" else parse_time(end_text)
        if start >= end or start < previous_end:
            raise ValueError("Các khung giờ phải có thứ tự, nằm trong ngày và không trùng.")
        if start == previous_end and hours.get("access_mode") != "fixed_start":
            result[-1][1] = end_text
        else:
            result.append(interval[:])
        previous_end = end
    if (last := hours.get("last_admission")) is not None:
        stop = parse_time(last)
        if not any(parse_time(start) <= stop < (1440 if end == "24:00" else parse_time(end))
                   for start, end in result):
            raise ValueError("Giờ ngừng đón khách phải nằm trong khung mở cửa.")
    return result


def _ticket_groups(tickets):
    """Use the parent place ID as the shared admission ID, including for the parent itself."""
    groups = {}
    group_prices = {}
    for pid, ticket in tickets.items():
        parent = ticket.get("included_in")
        if parent is None:
            continue
        if not _text(parent) or parent not in tickets or parent == pid or tickets[parent].get("included_in") is not None:
            raise ValueError(f"{pid}: mã điểm có vé chung không hợp lệ.")
        groups[pid] = groups[parent] = parent
        for member in (ticket, tickets[parent]):
            if member["status"] == "known":
                price = member["amount_vnd"]
                if group_prices.setdefault(parent, price) != price:
                    raise ValueError(f"{pid}: giá vé chung mâu thuẫn trong nhóm {parent}.")
    return groups


def _solver_candidate(row, windows, group):
    hours = row["hours"]
    result = {
        "id": row["place_id"], "name": row["name"], "tags": row["tags"],
        "ticket_vnd": row["ticket"]["amount_vnd"], "open": windows[0][0], "close": windows[-1][1],
    }
    if len(windows) > 1 or hours.get("access_mode") == "fixed_start":
        result["windows"] = windows
    if hours.get("access_mode") == "fixed_start":
        result["access_mode"] = "fixed_start"
    if hours.get("last_admission") is not None:
        result["last_admission"] = hours["last_admission"]
    if group is not None:
        result["ticket_group"] = group
    return result


def _tags_for(place, taxonomy):
    category_tags = taxonomy["category_tags"]
    source_tags = taxonomy["source_tags"]
    tags = set()
    for category in place["categories"]:
        if category not in category_tags:
            raise ValueError(f"Loại hình chưa ánh xạ thẻ: {category!r}.")
        tags.update(category_tags[category])
    for row in place["sources"]:
        tags.update(source_tags.get(f"{row['source']}:{row['source_id']}", []))
    if tags - taxonomy["tags"].keys():
        raise ValueError("Có thẻ nằm ngoài bộ từ vựng đã công bố.")
    return sorted(tags)


def build_catalog(places, matrix, evidence, case, taxonomy):
    visit_on, checked_on = _date(case["visit_date"]), _date(case["checked_on"])
    if checked_on > visit_on:
        raise ValueError("Ngày kiểm tra phải trước hoặc trùng ngày tham quan.")
    if case["timezone"] != "Asia/Ho_Chi_Minh" or case["ticket_type"] != "adult_standard":
        raise ValueError("Ca cần múi giờ địa phương và vé phổ thông một người lớn.")

    origin = matrix["origin_id"]
    ids = [place["place_id"] for place in places]
    if len(set(ids)) != len(ids) or origin in ids:
        raise ValueError("Trùng mã địa điểm hoặc mã điểm xuất phát.")
    if set(evidence) != set(ids):
        raise ValueError(f"Độ phủ căn cứ không khớp, thiếu {len(set(ids) - set(evidence))} "
                         f"và thừa {len(set(evidence) - set(ids))} mã địa điểm.")
    statuses = matrix["road_status"]
    if matrix["node_ids"] != [origin, *ids] or len(statuses) != len(ids) + 1 or any(
            len(row) != len(ids) + 1 for row in statuses):
        raise ValueError("Danh sách địa điểm không khớp hai trục ma trận.")

    groups = _ticket_groups({pid: claims["ticket"] for pid, claims in evidence.items()})
    rows, solver_candidates = [], []
    counters, exclusions = Counter(), Counter()
    for index, place in enumerate(places, 1):
        pid = place["place_id"]
        ticket, hours = (evidence[pid][name] for name in ("ticket", "hours"))
        try:
            _validate_ticket(ticket, checked_on)
            windows = _visit_windows(hours, checked_on)
            tags = _tags_for(place, taxonomy)
        except (TypeError, ValueError, KeyError) as error:
            raise ValueError(f"{place['name']} ({pid}): {error}") from error
        road = {"from_origin": statuses[0][index], "to_origin": statuses[index][0]}
        road_states = set(road.values())
        if road_states - ROAD_STATES:
            raise ValueError(f"{pid}: trạng thái đường ô tô không hợp lệ.")
        reasons = []
        reasons.extend(f"road_{status}" for status in sorted(road_states - {"ok"}))
        counters["places_with_round_trip"] += road_states == {"ok"}

        if ticket["status"] == "known":
            counters["tickets_known"] += 1
            counters["tickets_free"] += ticket["amount_vnd"] == 0
        else:
            reasons.append("ticket_unknown")
        if hours["status"] == "known":
            counters["hours_known"] += 1
            if hours.get("access_mode") != "fixed_start" and len(windows) == 1:
                counters["hours_one_window"] += 1
            if (windows == [["23:59", "24:00"]] or
                    (hours.get("access_mode") == "fixed_start" and all(end == "24:00" for _, end in windows))):
                reasons.append("hours_window_outside_solver_day")
        else:
            counters["hours_closed"] += hours["status"] == "closed"
            reasons.append(f"hours_{hours['status']}")
        if not tags:
            reasons.append("tags_missing")
        exclusions.update(reasons)

        name = " ".join(place["name"].split())
        source_area = place.get("area")
        row = {
            "place_id": pid, "name": name, "source_name": place["name"],
            "aliases": place.get("aliases") or [],
            "source_area": source_area, "area": AREA_NAMES.get(normalized(source_area), (source_area or "").strip() or None),
            "categories": place["categories"], "tags": tags,
            "ticket": ticket, "hours": hours, "road_to_origin": road,
            "solver_eligible": not reasons, "exclusion_reasons": reasons,
        }
        rows.append(row)
        if not reasons:
            solver_candidates.append(_solver_candidate(row, windows, groups.get(pid)))

    route_coverage = matrix.get("coverage", {})
    return {
        "format": 2,
        "case": case,
        "origin_id": origin,
        "tags": taxonomy["tags"],
        "coverage": {
            "places": len(rows),
            "places_with_any_car_routes": route_coverage.get("places_with_car_routes"),
            **{key: counters[key] for key in (
                "places_with_round_trip", "tickets_known", "tickets_free",
                "hours_known", "hours_one_window", "hours_closed",
            )},
            "tags_assigned": sum(bool(row["tags"]) for row in rows),
            "solver_eligible": len(solver_candidates),
            "excluded_places": len(rows) - len(solver_candidates),
            "exclusion_reason_counts": dict(sorted(exclusions.items())),
        },
        "places": rows,
        "solver_candidates": solver_candidates,
    }


def _evidence(paths, case):
    merged = {}
    scope = {name: case[name] for name in CASE_FIELDS}
    for path in paths:
        bundle = json.loads(path.read_bytes())
        if bundle["case"] != scope:
            raise ValueError(f"{path.name}: ngày hoặc đối tượng vé không khớp ca đã kiểm chứng.")
        rows = bundle["places"]
        overlap = set(merged) & set(rows)
        if overlap:
            raise ValueError(f"Trùng căn cứ giữa các tệp cho {sorted(overlap)}.")
        merged.update(rows)
    return merged


def _eligibility_csv(rows):
    output = StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(["place_id", "name", "tags", "ticket_vnd", "ticket_status", "hours", "hours_status",
                     "from_origin", "to_origin", "solver_eligible", "exclusion_reasons",
                     "ticket_condition", "hours_condition", "ticket_sources", "hours_sources"])
    for row in rows:
        ticket, hours, road = (row[field] for field in ("ticket", "hours", "road_to_origin"))
        writer.writerow([
            row["place_id"], row["name"], ", ".join(row["tags"]), ticket["amount_vnd"], ticket["status"],
            ", ".join("–".join(window) for window in hours["windows"]), hours["status"],
            road["from_origin"], road["to_origin"], row["solver_eligible"], ", ".join(row["exclusion_reasons"]),
            ticket["condition"], hours["condition"],
            ", ".join(entry["url"] for entry in ticket["evidence"]),
            ", ".join(entry["url"] for entry in hours["evidence"]),
        ])
    return output.getvalue()


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def bind_catalog(snapshot, manifest, matrix_bytes, evidence, case, taxonomy, *, selected_ids=None):
    place_bytes = (snapshot / "places.json").read_bytes()
    matrix = json.loads(matrix_bytes)
    place_hash = hashlib.sha256(place_bytes).hexdigest()
    if (snapshot.name != matrix["snapshot_id"] or matrix["places_sha256"] != place_hash
            or manifest["outputs_sha256"]["places.json"] != place_hash):
        raise ValueError("Ma trận và danh sách địa điểm không cùng snapshot.")
    places = json.loads(place_bytes)
    if selected_ids is not None:
        if selected_ids != matrix["node_ids"][1:]:
            raise ValueError("Danh sách địa điểm được chọn không khớp hai trục ma trận.")
        selected = set(selected_ids)
        places = [place for place in places if place["place_id"] in selected]
    catalog = build_catalog(places, matrix, evidence, case, taxonomy)
    catalog["snapshot_id"] = snapshot.name
    catalog["matrix_sha256"] = hashlib.sha256(matrix_bytes).hexdigest()
    catalog["visit_data_sha256"] = hashlib.sha256(_json([case, taxonomy, evidence]).encode("utf-8")).hexdigest()
    return catalog


def main(argv=None):
    parser = argparse.ArgumentParser(description="Dựng danh sách địa điểm đủ dữ liệu cho ngày mẫu 05/12/2026.")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--snapshot", default="latest")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    try:
        snapshot = _snapshot_dir(args.data_dir, args.snapshot)
        matrix_path = args.data_dir / "routing" / snapshot.name / "matrix.json"
        manifest = json.loads((snapshot / "manifest.json").read_bytes())
        taxonomy = json.loads((VISIT_RULES / "visit_taxonomy.json").read_bytes())
        case = json.loads((VISIT_RULES / "visit_case.json").read_bytes())
        evidence = _evidence(EVIDENCE_FILES, case)
        catalog = bind_catalog(snapshot, manifest, matrix_path.read_bytes(), evidence, case, taxonomy)
        report = {
            "snapshot_id": snapshot.name, "visit_date": case["visit_date"],
            "origin_id": catalog["origin_id"], "matrix_sha256": catalog["matrix_sha256"],
            "visit_data_sha256": catalog["visit_data_sha256"],
            **catalog["coverage"],
        }
        output = args.output_dir or args.data_dir / "visit" / case["visit_date"] / snapshot.name
        _write(output / "eligibility.csv", _eligibility_csv(catalog["places"]))
        _write(output / "coverage.json", _json(report))
        _write(output / "eligible-ids.json", _json([catalog["origin_id"], *(r["id"] for r in catalog["solver_candidates"])]))
        _write(output / "catalog.json", _json(catalog))
        print(_json(report), end="")
        return 0
    except (OSError, TypeError, ValueError, KeyError) as error:
        print(f"Danh mục: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
