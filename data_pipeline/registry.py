"""Deterministic reconciliation of source records into physical places."""

from collections import defaultdict
from itertools import combinations
from math import asin, cos, isfinite, radians, sin, sqrt
import re
import unicodedata
from uuid import NAMESPACE_URL, uuid5


SOURCE_ORDER = {"fantasticity": 0, "local_attractions": 1}
JURISDICTION_URL = "https://vanban.chinhphu.vn/?classid=0&docid=213930&pageid=27160"
INSIDE = ("da nang", "quang nam", "hoi an")
OUTSIDE = ("hue", "thua thien hue", "quang ngai", "quang tri")


def normalized(value):
    text = unicodedata.normalize("NFKD", (value or "").casefold().replace("đ", "d"))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(re.findall(r"[a-z0-9]+", text))


def _contains(text, values):
    return any(f" {value} " in f" {text} " for value in values)


def _coordinates(record):
    lat, lon = record.get("latitude"), record.get("longitude")
    if (
        type(lat) in (int, float) and type(lon) in (int, float)
        and isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
        and (lat, lon) != (0, 0)
    ):
        return lat, lon
    return None


def _distance_m(a, b):
    lat1, lon1 = map(radians, a)
    lat2, lon2 = map(radians, b)
    chord = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 12_742_000 * asin(sqrt(min(1, chord)))


def _scope(record):
    area = normalized(record.get("area"))
    address = normalized(record.get("address"))
    inside = _contains(area, INSIDE) or any(address.endswith(" " + name) or address == name for name in INSIDE)
    outside = _contains(area, OUTSIDE) or any(address.endswith(" " + name) or address == name for name in OUTSIDE)
    hue_scope = (
        record.get("conversation_region") == "hue"
        and "hue-heritage-local-life" in (record.get("categories") or [])
        and _contains(address, ("hue",))
    )
    if not area and hue_scope:
        outside = True
    if inside and outside:
        return "needs_review", "Nhãn vị trí có cả địa danh trong và ngoài Đà Nẵng.", [JURISDICTION_URL]
    if outside:
        return "out_of_scope", "Địa chỉ hoặc khu vực nguồn ghi thuộc tỉnh, thành khác.", [JURISDICTION_URL]
    kind = normalized(record.get("record_kind"))
    festival_category = any(
        normalized(category).startswith(("le hoi ", "vu hoi "))
        for category in (record.get("categories") or [])
    )
    if (kind in {"event", "festival", "experience"} or festival_category) and not record.get("fixed_venue"):
        # A street address or coordinates are only automatic venue evidence for an event
        # when they identify the destination, rather than a route or entire area.
        numbered_address = bool(re.match(r"^(so )?\d+\w* ", address))
        if not numbered_address:
            return "needs_review", "Chưa xác định được một địa điểm tổ chức hoặc điểm đón cụ thể.", []
    if inside or record["source"] == "fantasticity":
        return "in_scope", "Khu vực thuộc Đà Nẵng hoặc Quảng Nam trước sáp nhập.", [JURISDICTION_URL]
    return "needs_review", "Chưa có căn cứ địa chỉ để xác nhận thuộc Đà Nẵng sau sáp nhập.", [JURISDICTION_URL]


def _names(record):
    return {normalized(name) for name in [record["name"], *(record.get("aliases") or [])]} - {""}


def _match(left, right):
    if not (_names(left) & _names(right)):
        return None
    a, b = (normalized(record.get("address")) for record in (left, right))
    a_coords = _coordinates(left) if not left.get("coordinate_note") else None
    b_coords = _coordinates(right) if not right.get("coordinate_note") else None
    distance = _distance_m(a_coords, b_coords) if a_coords and b_coords else None
    if distance is not None and distance > 500:
        return None
    if a and b and a != b:
        house_number = r"^(?:so )?(\d+[a-z]?)\s"
        first, second = re.match(house_number, a), re.match(house_number, b)
        if first and second and first[1] != second[1]:
            return None
        if not (a.startswith(b + " ") or b.startswith(a + " ")):
            # Two concrete addresses are independent evidence of separate venues.
            return None if first and second else "review"
    has_specific_address = len(a.split()) >= 3 and bool(re.search(r"\d", a))
    if a == b and has_specific_address:
        return "address"
    if distance is not None and distance <= 100:
        return "coordinates"
    return "review"


def _place(place_id, members):
    primary = members[0]
    names = dict.fromkeys(name for r in members for name in [r["name"], *(r.get("aliases") or [])])
    names.pop(primary["name"])
    coordinates = list(dict.fromkeys(point for r in members if (point := _coordinates(r))))
    disputed = any(_distance_m(a, b) > 100 for a, b in combinations(coordinates, 2))
    usable = [point for r in members if not r.get("coordinate_note") and (point := _coordinates(r))]
    flagged = any(r.get("coordinate_note") for r in members)
    lat, lon = usable[0] if usable and not disputed else (None, None)
    status = "sourced" if usable else "needs_review" if flagged else "missing"
    return {
        "place_id": place_id,
        "name": primary["name"],
        "aliases": list(names),
        "categories": list(dict.fromkeys(tag for r in members for tag in (r.get("categories") or []))),
        "area": next((r["area"] for r in members if r.get("area")), None),
        "address": next((r["address"] for r in members if r.get("address")), None),
        "latitude": lat,
        "longitude": lon,
        "coordinate_status": "disputed" if disputed else status,
        "sources": members,
    }


def build_registry(sources, decisions=None, previous_ids=None):
    """Return places, one reconciliation row per input, and the inherited ID map."""
    decisions = {} if decisions is None else decisions
    if not isinstance(decisions, dict):
        raise ValueError("Tệp quyết định phải là đối tượng JSON.")
    overrides = decisions.get("scope", {})
    merges = decisions.get("merges", [])
    if not isinstance(overrides, dict) or not isinstance(merges, list):
        raise ValueError("Quyết định cần scope dạng đối tượng và merges dạng danh sách.")
    identities = dict(previous_ids or {})
    records, rows = {}, {}
    for source in sorted(sources, key=SOURCE_ORDER.__getitem__):
        seen = set()
        for record in sorted(sources[source], key=lambda item: item["source_id"]):
            source_id, name = record["source_id"], record["name"]
            if not isinstance(source_id, str) or not source_id or source_id in seen:
                raise ValueError(f"{source}: source_id bị thiếu hoặc trùng: {source_id!r}")
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{source}:{source_id}: thiếu tên.")
            seen.add(source_id)
            key = f"{source}:{source_id}"
            records[key] = {**record, "source": source}
            override = overrides.get(key)
            if override:
                status, reason, evidence = (override[field] for field in ("status", "reason", "evidence"))
                if status not in {"in_scope", "out_of_scope", "needs_review"} or not reason or not evidence:
                    raise ValueError(f"{key}: quyết định phạm vi thiếu trạng thái hoặc bằng chứng.")
                if override.get("coordinate_note"):
                    records[key]["coordinate_note"] = override["coordinate_note"]
            else:
                status, reason, evidence = _scope(records[key])
            rows[key] = {
                "source": source, "source_id": source_id, "name": name,
                "url": record.get("url"), "area": record.get("area"), "address": record.get("address"),
                "status": status, "place_id": None, "reason": reason, "evidence": evidence, "candidates": [],
                "coordinate_note": records[key].get("coordinate_note"),
            }

    groups = []
    claimed = set()
    for merger in merges:
        keys = merger["members"]
        primary = merger.get("primary", keys[0] if keys else None)
        if (len(keys) < 2 or len(set(keys)) != len(keys) or primary not in keys
                or not merger["reason"] or not merger["evidence"]):
            raise ValueError(f"Quyết định gộp thiếu bằng chứng hoặc lặp mã: {keys}")
        active = [key for key in records if key in keys]
        if len(active) < 2:
            continue
        for key in active:
            if key in claimed or rows[key]["status"] != "in_scope":
                raise ValueError(f"Quyết định gộp mâu thuẫn: {key}")
        if primary in active:
            active.remove(primary)
            active.insert(0, primary)
        groups.append((active, merger["reason"], merger["evidence"]))
        claimed.update(active)

    remaining = [key for key in records if key not in claimed and rows[key]["status"] == "in_scope"]
    candidates = defaultdict(dict)
    for first, second in combinations(remaining, 2):
        if rows[first]["source"] == rows[second]["source"]:
            continue
        match = _match(records[first], records[second])
        if match:
            candidates[first][second] = candidates[second][first] = match
    for first in remaining:
        if first in claimed:
            continue
        links = candidates[first]
        if len(links) == 1:
            second, match = next(iter(links.items()))
            if len(candidates[second]) == 1 and match != "review":
                basis = "địa chỉ cụ thể" if match == "address" else "tọa độ cách nhau tối đa 100 m"
                groups.append(([first, second], f"Tên hoặc tên khác khớp, cùng {basis}.", []))
                claimed.update([first, second])
                continue
        if links and rows[first]["source"] == "local_attractions":
            rows[first].update(
                status="needs_review",
                reason="Tên trùng hoặc tương tự, cần thêm căn cứ để xác định cùng địa điểm.",
                candidates=sorted(links),
            )
        else:
            groups.append(([first], None, []))

    places = []
    active_ids = set()
    for members, reason, evidence in groups:
        anchor = members[0]
        place_id = next((identities[key] for key in members if key in identities), None)
        if place_id is None:
            place_id = f"danang-{uuid5(NAMESPACE_URL, 'danang-b4/' + anchor).hex}"
        if place_id in active_ids:
            raise ValueError(f"{place_id}: dữ liệu hiện tại tách các bản ghi trước đây đã cùng địa điểm.")
        active_ids.add(place_id)
        for key in members:
            identities[key] = place_id
            row = rows[key]
            row.update(status="kept" if key == anchor else "merged", place_id=place_id)
            if key != anchor:
                row.update(reason=reason, evidence=list(dict.fromkeys([*row["evidence"], *evidence])))
        places.append(_place(place_id, [records[key] for key in members]))

    return {
        "places": sorted(places, key=lambda place: place["place_id"]),
        "reconciliation": list(rows.values()),
        "identities": identities,
    }
