"""Carry reviewed data forward only for matching physical destinations."""

from copy import deepcopy


PLACE_FIELDS = ("name", "area", "address", "latitude", "longitude", "coordinate_status")
SOURCE_FIELDS = (
    "source", "source_id", "name", "area", "address", "latitude", "longitude", "url",
    "map_url", "vr_url", "publisher_url", "record_kind", "place_type", "coordinate_note",
)


def _physical_signature(place):
    sources = sorted(place["sources"], key=lambda row: (row["source"], row["source_id"]))
    return (
        tuple(place.get(field) for field in PLACE_FIELDS),
        tuple(sorted(place.get("categories", []))),
        tuple(tuple(row.get(field) for field in SOURCE_FIELDS) for row in sources),
    )


def _unknown_ticket(reason):
    return {"status": "unknown", "amount_vnd": None, "condition": reason, "evidence": []}


def align_reviewed_data(places, reference_places, evidence, coordinate_decisions) -> tuple[dict, dict]:
    """Return visit evidence for all current places and matching coordinate overrides."""
    reference = {place["place_id"]: place for place in reference_places}
    aligned, pins = {}, {}
    for place in places:
        pid = place["place_id"]
        same_location = (
            pid in reference and place["sources"]
            and _physical_signature(place) == _physical_signature(reference[pid])
        )
        if same_location and pid in coordinate_decisions:
            pins[pid] = deepcopy(coordinate_decisions[pid])
        if same_location and pid in evidence:
            aligned[pid] = deepcopy(evidence[pid])
            continue

        reason = "Chưa có căn cứ giá vé hoặc giờ mở cửa đã xác minh cho dữ liệu địa điểm hiện tại."
        aligned[pid] = {
            "ticket": _unknown_ticket(reason),
            "hours": {"status": "unknown", "windows": [], "condition": reason, "evidence": []},
        }

    for row in aligned.values():
        parent = row["ticket"].get("included_in")
        if parent and (parent not in aligned or aligned[parent]["ticket"]["status"] != "known"):
            row["ticket"] = _unknown_ticket("Cần xác minh lại vé chung vì điểm bán vé chính đã thay đổi hoặc thiếu căn cứ.")
    return aligned, pins
