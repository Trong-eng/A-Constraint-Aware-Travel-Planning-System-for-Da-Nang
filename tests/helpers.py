from models import Place, TripRequest


def make_request(**overrides):
    data = {
        "origin_id": "hotel", "start": "08:00", "end": "17:00",
        "budget_vnd": 100000, "interests": ["history", "culture"],
    }
    return TripRequest.from_dict(dict(data, **overrides))


def make_place(place_id="a", **overrides):
    data = {
        "id": place_id, "name": f"Điểm {place_id}", "tags": ["history"],
        "open": "08:00", "close": "17:00",
        "visit_minutes": 60, "ticket_vnd": 50000,
    }
    return Place.from_dict(dict(data, **overrides))


def make_matrix(*place_ids, minutes=10):
    ids = ("hotel",) + place_ids
    return {source: {dest: 0 if source == dest else minutes for dest in ids}
            for source in ids}
