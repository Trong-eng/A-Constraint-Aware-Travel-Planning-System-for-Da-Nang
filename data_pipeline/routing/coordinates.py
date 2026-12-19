"""Bind routing coordinates and their evidence to a saved place registry."""

from datetime import date
from math import isfinite


def coordinate(point):
    """Return OSRM longitude/latitude order, with missing pairs represented by None."""
    lat, lon = point.get("latitude"), point.get("longitude")
    if lat is None and lon is None:
        return None
    if (type(lat) not in (int, float) or type(lon) not in (int, float)
            or not isfinite(lat) or not isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180):
        raise ValueError(f"{point.get('place_id')}: tọa độ không hợp lệ.")
    return float(lon), float(lat)


def _check_evidence(place_id, decision):
    if not isinstance(decision, dict) or decision.get("status") not in {"verified", "source_pin", "needs_review"}:
        raise ValueError(f"{place_id}: quyết định tọa độ cần có trạng thái hợp lệ.")
    if (not decision.get("reason") or not decision.get("kind")
            or not isinstance(decision.get("evidence"), list)
            or not decision["evidence"] or not all(isinstance(link, str) and link for link in decision["evidence"])):
        raise ValueError(f"{place_id}: thiếu lý do, loại vị trí hoặc nguồn tọa độ.")
    try:
        date.fromisoformat(decision["checked_at"])
    except (KeyError, ValueError, TypeError) as error:
        raise ValueError(f"{place_id}: ngày kiểm tra tọa độ không hợp lệ.") from error
    coords = coordinate({**decision, "place_id": place_id})
    if (coords is not None) != (decision["status"] != "needs_review"):
        raise ValueError(f"{place_id}: tọa độ không khớp trạng thái xác minh.")
    if decision.get("road_access") not in (None, "no_car"):
        raise ValueError(f"{place_id}: trạng thái tiếp cận ô tô không hợp lệ.")


def _saved_pin(place, snapshot_id):
    point = coordinate(place)
    original = [
        {"source": row["source"], "source_id": row["source_id"], "latitude": row["latitude"],
         "longitude": row["longitude"], "url": row.get("map_url") or row.get("url")}
        for row in place.get("sources", []) if coordinate(row) is not None
    ]
    return {
        "latitude": place.get("latitude"), "longitude": place.get("longitude"),
        "status": "source_pin" if point else "needs_review",
        "kind": "published_pin" if point else "unknown",
        "reason": "Ghim từ snapshot nguồn." if point else "Chưa có vị trí đủ căn cứ trong snapshot nguồn.",
        "evidence": [f"{snapshot_id}/places.json#{place['place_id']}"],
        "source_coordinate_claims": original,
    }


def load_points(places, decisions, origin, snapshot_id):
    ids = {place["place_id"] for place in places}
    if len(ids) != len(places) or origin["place_id"] in ids:
        raise ValueError("Mã địa điểm hoặc điểm xuất phát bị trùng.")
    _check_evidence(origin["place_id"], origin)
    if origin["status"] != "verified":
        raise ValueError("Cần xác minh tọa độ điểm xuất phát.")
    points = [{**origin, "role": "origin"}]
    for place in places:
        pid = place["place_id"]
        point = _saved_pin(place, snapshot_id)
        if pid in decisions:
            decision = decisions[pid]
            _check_evidence(pid, decision)
            point.update(decision)
        points.append({**point, "place_id": pid, "name": place["name"], "role": "place"})
    return points
