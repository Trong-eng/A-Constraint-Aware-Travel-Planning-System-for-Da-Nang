"""Plan a round trip from Ga Đà Nẵng or one of the 100 landmarks."""

from functools import lru_cache
import json
from pathlib import Path

from data_pipeline.paths import DATA_DIR
from data_pipeline.routing.matrix import export_solver
from data_pipeline.snapshot import replay
from travel_planner.greedy_hint import apply_greedy_hint
from travel_planner.models import InputError, Place
from travel_planner.plan import REVIEWED_SNAPSHOT, load_saved_dataset
from travel_planner.solver import SolverError, plan_trip
from travel_planner.solver_input import _candidate_inputs, parse_request
from travel_planner.validator import validate_plan
from travel_planner.weather import RAIN_THRESHOLD, apply_weather, peak_probability, validate_weather

from .forecast import TIMEZONE, get_weather, local_today


REFERENCE_DATE = "2026-12-05"
DEFAULT_TIME_LIMIT_SECONDS = 10


@lru_cache(maxsize=1)
def _manifest():
    return replay(DATA_DIR, REVIEWED_SNAPSHOT)


@lru_cache(maxsize=8)
def _dataset(visit_date):
    # Project the archived weekly/seasonal schedules and tariffs for this date.
    matrix, catalog, _, _ = load_saved_dataset(
        DATA_DIR, _manifest(), {"visit_date": visit_date}, force_enriched=True,
    )
    return matrix, catalog


@lru_cache(maxsize=1)
def catalog_for_demo():
    """Keep all reference landmarks selectable even when a venue is closed on another day."""
    matrix, catalog = _dataset(REFERENCE_DATE)
    nodes = {node["place_id"]: node for node in matrix["nodes"]}
    areas = {p["place_id"]: p["area"] or "" for p in catalog["places"]}
    environments = json.loads(Path(__file__).with_name("environments.json").read_text(encoding="utf-8"))
    if {p["id"]: p["name"] for p in catalog["solver_candidates"]} != {
        pid: row["name"] for pid, row in environments.items()
    }:
        raise InputError("Phân loại môi trường chưa khớp với danh mục địa điểm.")
    station = nodes[matrix["origin_id"]]
    places = [{
        "id": station["place_id"], "name": station["name"], "area": "Đà Nẵng",
        "lat": station["latitude"], "lng": station["longitude"], "origin_only": True,
        "tags": [], "ticket_vnd": 0, "access_mode": "continuous", "ticket_group": None, "windows": [],
    }]
    for p in catalog["solver_candidates"]:
        node = nodes[p["id"]]
        places.append({
            "id": p["id"], "name": p["name"], "area": areas[p["id"]],
            "lat": node["latitude"], "lng": node["longitude"], "origin_only": False,
            "tags": p["tags"], "ticket_vnd": p["ticket_vnd"],
            "environment": environments[p["id"]]["environment"],
            "access_mode": p.get("access_mode", "continuous"), "ticket_group": p.get("ticket_group"),
            "windows": p.get("windows", [[p["open"], p["close"]]]),
        })
    return {
        "visit_date": REFERENCE_DATE, "min_date": catalog["case"]["checked_on"],
        "tags": catalog["tags"], "places": places,
    }


def prepare_trip(payload):
    request = parse_request(payload)
    demo = catalog_for_demo()
    origins = {p["id"]: p for p in demo["places"]}
    if request.origin_id not in origins:
        raise InputError("Hãy chọn điểm xuất phát trong danh sách địa điểm.")
    if set(request.interests) - demo["tags"].keys():
        raise InputError("Hãy chọn sở thích có trong danh sách.")
    if payload["visit_date"] < demo["min_date"]:
        raise InputError(f"Dữ liệu chuyến đi có từ ngày {demo['min_date']}.")

    matrix, catalog = _dataset(payload["visit_date"])
    # The origin is a rendezvous point. It earns no reward and requires no entry ticket.
    places = [
        Place.from_dict({**p, "environment": origins[p["id"]]["environment"]})
        for p in _candidate_inputs(catalog, request.visit_minutes)
        if p["id"] in origins and not origins[p["id"]]["origin_only"] and p["id"] != request.origin_id
    ]
    ids = [request.origin_id, *(p.id for p in places)]
    # Change only the depot metadata on a copy. export_solver indexes the original
    # directed OSRM rows and columns by ID, including the return leg.
    routes = export_solver(
        {**matrix, "origin_id": request.origin_id}, request.end_minutes - request.start_minutes, ids,
    )
    return request, places, routes["osrm_minutes"]


def _start_count(place, request):
    """Count start minutes in the requested time span, before travel and ticket constraints."""
    if place is None:
        return 0
    count = 0
    for i, (opens, closes) in enumerate(place.windows):
        earliest = max(opens, request.start_minutes)
        latest = min(closes, request.end_minutes) - request.duration_for(place, i)
        if place.last_admission_minutes is not None:
            latest = min(latest, place.last_admission_minutes)
        count += max(0, latest - earliest + 1)
    return count


def _weather_candidates(original, request, hourly_by_id):
    places, affected, excluded = [], [], []
    for place in original:
        before = _start_count(place, request)
        if not before:
            # A closed venue or a visit already too long is not an exclusion caused by rain.
            continue
        adjusted = apply_weather(place, hourly_by_id[place.id], request.visit_minutes)
        after = _start_count(adjusted, request)
        if after < before:
            affected.append(place.id)
            if after == 0:
                excluded.append(place.id)
                continue
        places.append(adjusted)
    return places, affected, excluded


def solve_trip(payload):
    request, original, travel = prepare_trip(payload)
    forecast = get_weather(payload["visit_date"], catalog_for_demo())
    places, affected, excluded = _weather_candidates(original, request, forecast.hourly_by_id)
    plan = plan_trip(
        request, places, travel,
        time_limit_seconds=payload.get("time_limit_seconds", DEFAULT_TIME_LIMIT_SECONDS),
        add_hint=apply_greedy_hint,
    )
    if plan.status != "unknown":
        # Independently verify against the original opening hours and the actual hourly data.
        errors = validate_plan(request, original, travel, plan)
        errors.extend(validate_weather(original, forecast.hourly_by_id, plan))
        if errors:
            raise SolverError("Lịch không qua kiểm tra ràng buộc. " + " | ".join(errors))
    result = plan.to_dict()
    solver = result["solver"]
    score, bound = solver["objective_value"], solver["best_objective_bound"]
    solver["gap_percent"] = (100 * max(0, bound - score) / max(1, abs(score))
                             if plan.status == "ok" and bound is not None and score is not None else None)

    by_id = {p.id: p for p in places}
    previous = request.origin_id
    for stop, visit in zip(result["stops"], plan.stops, strict=True):
        place = by_id[stop["place_id"]]
        stop.update(
            travel_minutes=travel[previous][place.id],
            reward=1 + len(set(request.interests).intersection(place.tags)),
            access_mode=place.access_mode, ticket_group=place.ticket_group,
            environment=place.environment,
            rain_probability=peak_probability(forecast.hourly_by_id[place.id], visit.start_minutes, visit.end_minutes),
        )
        previous = place.id
    return {
        **result, "request": payload, "candidate_count": len(places),
        "weather": {
            "provider": "Open-Meteo", "timezone": TIMEZONE.key, "threshold": RAIN_THRESHOLD,
            "historical": payload["visit_date"] < local_today().isoformat(),
            "fetched_at": forecast.fetched_at, "hourly_by_id": forecast.hourly_by_id,
            "original_count": len(original), "time_eligible_count": len(places) + len(excluded),
            "affected_ids": affected, "excluded_ids": excluded,
        },
        "return_travel_minutes": travel[previous][request.origin_id],
        "validation": {"valid": True if plan.status == "ok" else None, "errors": []},
    }
