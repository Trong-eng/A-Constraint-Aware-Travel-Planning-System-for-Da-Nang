"""Verify B5 benchmark inputs and one-stop feasibility independently of CP-SAT."""

from collections import Counter
import hashlib
import json

from evaluation.b5_scenarios import PROFILES, reward_histogram
from travel_planner.models import Place, Stop, TripPlan, TripRequest
from travel_planner.validator import validate_plan


_SIZES = {"small": range(5, 11), "medium": range(11, 31), "large": range(31, 101)}
_INTERESTS = {"uniform": [], "common": ["culture"], "rare": ["wellness"]}


def input_digest(case):
    """Fingerprint the actual inputs, independent of case labels and candidate order."""
    request = {**case["request"], "interests": sorted(set(case["request"]["interests"]))}
    payload = [request, sorted(case["places"], key=lambda p: p["id"]), case["travel_minutes"]]
    serialized = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _one_stop(request, place, travel):
    outward = travel[request.origin_id][place.id]
    home = travel[place.id][request.origin_id]
    if place.ticket_vnd > request.budget_vnd:
        return None
    if request.max_travel_minutes is not None and outward + home > request.max_travel_minutes:
        return None
    arrival = request.start_minutes + outward
    visit = place.earliest_visit(arrival, request.visit_minutes)
    if visit is None or visit[2] + home > request.end_minutes:
        return None
    _, start, end = visit
    stop = Stop(place.id, place.name, arrival, start, end, place.ticket_vnd)
    return TripPlan("ok", (stop,), end + home, place.ticket_vnd, outward + home)


def find_witness(case):
    """Return an independently validated nonempty route, or None if no singleton works."""
    request = TripRequest.from_dict(case["request"])
    places = [Place.from_dict(p, default_visit_minutes=request.visit_minutes) for p in case["places"]]
    travel = case["travel_minutes"]
    for place in places:
        plan = _one_stop(request, place, travel)
        if plan is not None:
            errors = validate_plan(request, places, travel, plan)
            if errors:
                raise ValueError(f"{place.id}: invalid one-stop plan: {errors}")
            return [place.id]
    return None


def _window_start_ranges(source, request):
    """Allowed integer starts of a continuous synthetic window within a source interval."""
    if source.access_mode != "continuous":
        return []
    duration = request.visit_minutes
    width = duration + 30
    last = source.last_admission_minutes
    if last is not None and last < request.start_minutes:
        return []
    ranges = []
    for opens, closes in source.windows:
        if closes - opens <= width:
            continue
        low = max(opens, request.start_minutes - 30)
        high = min(closes - width, request.end_minutes - duration)
        if last is not None:
            low = max(low, last - width)
            high = min(high, last)
        if low <= high:
            ranges.append(range(low, high + 1))
    return ranges


def _verify_places(case, request, source_places):
    reduced = case["profile"] in ("time_windows", "combined")
    narrowed = case["narrowed_ids"]
    if not isinstance(narrowed, list) or narrowed != sorted(set(narrowed)):
        raise ValueError("narrowed_ids must contain sorted, distinct place IDs")
    narrowed_set = set(narrowed)
    places = []
    eligible_count = 0
    for raw in case["places"]:
        pid = raw["id"]
        original = source_places[pid]
        source = Place.from_dict(original, default_visit_minutes=request.visit_minutes)
        ranges = _window_start_ranges(source, request) if reduced else []
        eligible_count += bool(ranges)
        place = Place.from_dict(raw, default_visit_minutes=request.visit_minutes)
        if pid in narrowed_set:
            width = request.visit_minutes + 30
            if (place.close_minutes - place.open_minutes != width
                    or not any(place.open_minutes in options for options in ranges)):
                raise ValueError(f"{pid}: narrowed window violates the source interval or profile width")
            expected = {**original, "open": raw["open"], "close": raw["close"],
                        "windows": [[raw["open"], raw["close"]]]}
        else:
            expected = original
        if raw != expected:
            raise ValueError(f"{pid}: place data differs from its source beyond the permitted overlay")
        places.append(place)
    if not narrowed_set.issubset(p.id for p in places) or len(narrowed) != eligible_count // 2:
        raise ValueError("narrowed_ids does not identify exactly half of the eligible places (rounded down)")
    return places


def _verify_rewards(case):
    interests = case["request"]["interests"]
    n, mode = case["n"], case["reward_mode"]
    if interests != _INTERESTS[mode]:
        raise ValueError(f"interests do not match reward mode {mode}")
    histogram = reward_histogram(case["places"], interests)
    boosted = histogram.get("2", 0)
    if mode == "common" and not (n + 2) // 3 <= boosted <= n - 1:
        raise ValueError("common reward needs at least a third of places boosted and at least one ordinary place")
    if mode == "rare" and not 1 <= boosted <= max(1, n // 5):
        raise ValueError("rare reward needs between one and one fifth of places boosted (at least one)")
    if "reward_histogram" in case and histogram != case["reward_histogram"]:
        raise ValueError("reward_histogram differs from the actual reward distribution")


def _verify_case(case, references):
    group, profile = case["group"], case["profile"]
    if profile not in PROFILES or case["method"] != "osrm" or case["split"] not in ("tuning", "holdout"):
        raise ValueError("unknown profile, travel method or benchmark split")
    n = case["n"]
    if type(n) is not int or n not in _SIZES[group] or n != len(case["places"]):
        raise ValueError("number of places is inconsistent with the size group")
    template, source_places, source_travel = references[profile]
    native = case["request"]
    if native != {**template, "interests": _INTERESTS[case["reward_mode"]]}:
        raise ValueError("request differs from its profile and reward settings")
    request = TripRequest.from_dict(native)
    places = _verify_places(case, request, source_places)
    _verify_rewards(case)
    nodes = {p.id for p in places} | {request.origin_id}
    travel = case["travel_minutes"]
    if len(nodes) != n + 1 or set(travel) != nodes:
        raise ValueError("place IDs and OSRM matrix axes do not match")
    for src in nodes:
        if set(travel[src]) != nodes or any(travel[src][dst] != source_travel[src][dst] for dst in nodes):
            raise ValueError(f"{src}: directed travel times differ from the OSRM submatrix")
    route = case["witness_route"]
    by_id = {p.id: p for p in places}
    if not isinstance(route, list) or len(route) != 1 or route[0] not in by_id:
        raise ValueError("witness_route must name one of the case's places")
    plan = _one_stop(request, by_id[route[0]], travel)
    if plan is None:
        raise ValueError(f"witness_route cannot visit {route[0]} within the final constraints")
    errors = validate_plan(request, places, travel, plan)
    if errors:
        raise ValueError(f"invalid witness_route: {errors}")


def verify_corpus(cases, references):
    """Check every case against its source inputs and enforce the 300-case design."""
    if len(cases) != 300:
        raise ValueError("B5 requires exactly 300 cases")
    indexed = {profile: (template, {p["id"]: p for p in places}, travel)
               for profile, (template, places, travel) in references.items()}
    ids, digests = set(), set()
    sizes, splits, rewards = Counter(), Counter(), Counter()
    for i, case in enumerate(cases):
        try:
            identifier = case["id"]
            if not isinstance(identifier, str) or not identifier.strip() or identifier in ids:
                raise ValueError("empty or duplicate case ID")
            _verify_case(case, indexed)
            digest = input_digest(case)
            if digest in digests:
                raise ValueError("duplicate solver inputs under different case metadata")
            digests.add(digest)
            ids.add(identifier)
            sizes[case["group"], case["n"]] += 1
            splits[case["group"], case["profile"], case["split"]] += 1
            rewards[case["group"], case["profile"], case["reward_mode"]] += 1
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as error:
            label = case.get("id") if isinstance(case, dict) else None
            raise ValueError(f"B5 case {label or i + 1}: {error}") from error
    for group, allowed in _SIZES.items():
        counts = [sizes[group, n] for n in allowed]
        if sum(counts) != 100 or min(counts) == 0 or max(counts) - min(counts) > 1:
            raise ValueError(f"{group}: case sizes must cover the full range evenly across 100 cases")
        for profile in PROFILES:
            if splits[group, profile, "tuning"] != 20 or splits[group, profile, "holdout"] != 5:
                raise ValueError(f"{group}/{profile}: expected 20 tuning and 5 holdout cases")
            if any(rewards[group, profile, mode] not in (8, 9) for mode in _INTERESTS):
                raise ValueError(f"{group}/{profile}: expected 8 or 9 cases for each reward mode")
