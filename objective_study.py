"""Reproducible teaching experiments; production policy is never modified.

The small-instance oracle below uses only stdlib and raw fixture JSON. It does
not import planner scoring, scheduling, validation, or another experiment's
oracle. CP-SAT is called separately only for the unchanged production policy.
"""

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import itertools
import json
from pathlib import Path
import platform
import sys


ROOT = Path(__file__).resolve().parent


def _minutes(value):
    hours, minutes = map(int, value.split(":"))
    return hours * 60 + minutes


def load_stage1():
    folder = ROOT / "docs" / "examples" / "stage1"
    return {key: json.loads((folder / filename).read_text(encoding="utf-8"))
            for key, filename in (("request", "request.json"), ("places", "places.json"),
                                  ("travel_minutes", "travel_minutes.json"))}


def evaluate_route(data, route):
    """Evaluate one order at earliest starts; return None for an invalid order.

    Inputs are the documented, well-formed teaching fixture schema, not an API
    replacing validate_inputs. Nonnegative fixed travel and one window per
    place mean delaying a start cannot rescue a route rejected by this check.
    """
    request = data["request"]
    places = {place["id"]: place for place in data["places"]}
    if len(set(route)) != len(route) or any(node not in places for node in route):
        return None
    now = _minutes(request["start"])
    previous = request["origin_id"]
    travel = cost = utility = waiting = 0
    stops = []
    for node in route:
        place = places[node]
        leg = data["travel_minutes"][previous][node]
        arrival = now + leg
        start = max(arrival, _minutes(place["open"]))
        end = start + place["visit_minutes"]
        if end > _minutes(place["close"]):
            return None
        cost += place["ticket_vnd"]
        if cost > request["budget_vnd"]:
            return None
        utility += 1 + len(set(request["interests"]) & set(place["tags"]))
        travel += leg
        waiting += start - arrival
        stops.append({"place_id": node, "arrival_minutes": arrival,
                      "start_minutes": start, "end_minutes": end})
        now, previous = end, node
    if route:
        leg = data["travel_minutes"][previous][request["origin_id"]]
        travel += leg
        now += leg
    if now > _minutes(request["end"]):
        return None
    cap = request.get("max_travel_minutes")
    if cap is not None and travel > cap:
        return None
    return {"route": list(route), "utility": utility, "travel_minutes": travel,
            "ticket_vnd": cost, "wait_minutes": waiting, "return_minutes": now,
            "stops": stops}


def enumerate_feasible(data):
    """Exhaust every ordered subset, including the empty order (small n only)."""
    ids = sorted(place["id"] for place in data["places"])
    feasible = []
    for length in range(len(ids) + 1):
        for route in itertools.permutations(ids, length):
            evaluated = evaluate_route(data, route)
            if evaluated is not None:
                feasible.append(evaluated)
    return feasible


def choose_best(routes, weight):
    """Maximize positive integer weight * U - T, retaining all tie information."""
    if type(weight) is not int or weight <= 0:
        raise ValueError("weight must be a positive integer")
    value = max(weight * route["utility"] - route["travel_minutes"] for route in routes)
    tied = [route for route in routes
            if weight * route["utility"] - route["travel_minutes"] == value]
    # Only a presentation rule: production is allowed to return another tie.
    selected = min(tied, key=lambda route: route["route"])
    return {**selected, "weight": weight, "score": value, "tie_count": len(tied),
            "tied_routes": [route["route"] for route in tied]}


def pareto_front(routes):
    """Maximize U, minimize T; retain equal objective pairs as separate routes."""
    return [route for route in routes if not any(
        other["utility"] >= route["utility"]
        and other["travel_minutes"] <= route["travel_minutes"]
        and (other["utility"] > route["utility"]
             or other["travel_minutes"] < route["travel_minutes"])
        for other in routes)]


def _comparison_fixture():
    places = []
    for node in "ABCDEFR":
        places.append({"id": node, "name": "Minh họa " + node,
                       "tags": ["history", "culture"] if node in "ABR" else ["nature"],
                       "open": "08:00", "close": "12:00", "visit_minutes": 15,
                       "ticket_vnd": {"A": 40000, "B": 60000}.get(node, 0)})
    ids = ["hotel"] + [p["id"] for p in places]
    return {"request": {"origin_id": "hotel", "start": "08:00", "end": "12:00",
                        "budget_vnd": 100000, "interests": ["history", "culture"]},
            "places": places,
            "travel_minutes": {a: {b: 0 if a == b else 40 if "R" in (a, b) else 5
                                    for b in ids} for a in ids}}


def _comparisons(data):
    specifications = [
        ("count_over_match", ["C", "D", "E", "F"], ["A"]),
        ("equal_count_bonus", ["C", "D", "E"], ["A"]),
        ("repeated_experience", ["A", "B"], ["A", "C"]),
        ("longer_trip_for_utility", ["R"], ["C"]),
        ("travel_tiebreak", ["A"], ["R"]),
        ("ticket_not_objective", ["A"], ["B"]),
        ("baseline_reward", ["C"], []),
    ]
    weight = _minutes(data["request"]["end"]) - _minutes(data["request"]["start"]) + 1
    results = []
    for label, left, right in specifications:
        routes = [evaluate_route(data, route) for route in (left, right)]
        if any(route is None for route in routes):
            raise AssertionError("Comparison contains an infeasible route: " + label)
        scored = [{**route, "score": weight * route["utility"] - route["travel_minutes"]}
                  for route in routes]
        best = max(route["score"] for route in scored)
        results.append({"id": label, "weight": weight, "routes": scored,
                        "winners": [route["route"] for route in scored if route["score"] == best],
                        "scope": "pairwise comparison only, not optimization over all routes"})
    return results


def _sensitivity_inputs(stage1):
    variants = [{"id": "baseline", "changes": {}, "data": copy.deepcopy(stage1)}]
    for field, options in (("budget_vnd", (0, 40000, 70000, 130000)),
                           ("end", ("11:00", "13:00")),
                           ("interests", ([], ["culture"], ["nature"]))):
        for number, value in enumerate(options):
            data = copy.deepcopy(stage1)
            data["request"][field] = value
            variants.append({"id": f"{field}_{number}", "changes": {field: value}, "data": data})
    data = copy.deepcopy(stage1)
    next(p for p in data["places"] if p["id"] == "A")["close"] = "09:00"
    variants.append({"id": "A_closes_0900", "changes": {"A.close": "09:00"}, "data": data})
    return variants


def _cp_comparison(data, selected):
    # Production imports deliberately stay outside the independent oracle.
    from models import Place, TripRequest
    from planner import plan_trip

    plan = plan_trip(TripRequest.from_dict(data["request"]),
                     [Place.from_dict(place) for place in data["places"]],
                     data["travel_minutes"], time_limit_seconds=10.0)
    route = [stop.place_id for stop in plan.stops]
    checked = evaluate_route(data, route) if plan.solver.status in ("OPTIMAL", "FEASIBLE") else None
    matches = (checked is not None and plan.solver.status == "OPTIMAL"
               and (checked["utility"], checked["travel_minutes"])
               == (selected["utility"], selected["travel_minutes"])
               and plan.solver.objective_value == selected["score"])
    return {"solver_status": plan.solver.status, "plan_status": plan.status,
            "route": route, "utility": plan.solver.total_utility,
            "travel_minutes": plan.total_travel_minutes,
            "score": plan.solver.objective_value,
            "wall_time_seconds": plan.solver.wall_time_seconds,
            "independently_feasible": checked is not None,
            "matches_oracle": matches}


def _sha256(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode()).hexdigest()


def run_study(output_dir=ROOT / "docs" / "experiments" / "objective"):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    stage1 = load_stage1()
    comparison_data = _comparison_fixture()
    variants = _sensitivity_inputs(stage1)
    inputs = {"stage1": stage1, "comparison_fixture": comparison_data,
              "sensitivity": variants}
    sensitivity = []
    all_routes = {}
    for variant in variants:
        data = variant["data"]
        routes = enumerate_feasible(data)
        all_routes[variant["id"]] = routes
        horizon = _minutes(data["request"]["end"]) - _minutes(data["request"]["start"])
        selected = choose_best(routes, horizon + 1)
        sensitivity.append({"id": variant["id"], "changes": variant["changes"],
                            "horizon": horizon, "feasible_including_empty": len(routes),
                            "selected": selected, "cp_sat": _cp_comparison(data, selected)})
    baseline = all_routes["baseline"]
    results = {
        "metadata": {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "python": sys.version, "platform": platform.platform(),
            "ortools": importlib.metadata.version("ortools"),
            "input_sha256": _sha256(inputs),
            "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "planner_sha256": hashlib.sha256((ROOT / "planner.py").read_bytes()).hexdigest(),
            "solver_settings": {"max_time_in_seconds": 10.0, "num_search_workers": 1,
                                "random_seed": 0},
            "oracle": "all ordered subsets; independent raw-JSON schedule evaluation",
            "data_kind": "synthetic teaching fixtures, no survey or live place data",
            "reproducibility": "scores, feasible sets and oracle ties reproducible; timestamps and timings vary",
        },
        "comparisons": _comparisons(comparison_data),
        "sensitivity": sensitivity,
        "weight_sensitivity": [
            {"weight": weight, "selected": choose_best(baseline, weight),
             "scope": "offline enumeration only; not production solver statuses"}
            for weight in (1, 5, 10, 20, 241)],
        "pareto_baseline": pareto_front(baseline),
    }
    for filename, value in (("inputs.json", inputs), ("feasible_routes.json", all_routes),
                            ("results.json", results)):
        (output_dir / filename).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "docs" / "experiments" / "objective")
    args = parser.parse_args()
    results = run_study(args.output_dir)
    matches = sum(case["cp_sat"]["matches_oracle"] for case in results["sensitivity"])
    print(f"Saved {len(results['comparisons'])} pair comparisons; "
          f"CP-SAT matches {matches}/{len(results['sensitivity'])} exhaustive optima; "
          f"{len(results['weight_sensitivity'])} offline weights: {args.output_dir}")
    if matches != len(results["sensitivity"]):
        raise SystemExit("A production result did not match the exhaustive optimum; inspect results.json")


if __name__ == "__main__":
    main()
