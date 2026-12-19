"""Correctness, solution quality and timing for the validated B5 benchmark."""

from collections import Counter
import math
from statistics import median

from evaluation.b5_scenarios import PROFILES
from travel_planner.models import parse_time


def _finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def _duration(value):
    return value if _finite(value) and value >= 0 else None


def _route_scores(case, route):
    request = case["request"]
    origin = request["origin_id"]
    places = {place["id"]: place for place in case["places"]}
    interests = set(request["interests"])
    utility = sum(1 + len(interests.intersection(places[pid]["tags"])) for pid in route)
    nodes = [origin, *route, origin]
    travel = sum(case["travel_minutes"][a][b] for a, b in zip(nodes, nodes[1:]))
    horizon = parse_time(request["end"]) - parse_time(request["start"])
    return utility, travel, (horizon + 1) * utility - travel


def make_trial(case, row):
    """Map a raw runner row to one trial. Only a measured incumbent has a score."""
    status = row["status"]
    has_solution = status in ("FEASIBLE", "OPTIMAL")
    known = bool(case["witness_route"]) if "witness_route" in case else row.get("known_nonempty_feasible")
    errors = list(row.get("metadata_errors", []))
    violations = Counter(message.partition(":")[0] for message in row.get("validation_errors", []))
    valid = row.get("validator_valid")
    checked = has_solution and type(valid) is bool
    error = row.get("error")
    if not error and status in ("ERROR", "MODEL_INVALID", "INFEASIBLE"):
        error = status
    nonempty = row.get("nonempty") is True
    scores = (row.get("U"), row.get("T"), row.get("Z"))
    bound = row.get("bound") if _finite(row.get("bound")) else None

    if has_solution and valid is True and not violations:
        plan = row.get("plan")
        if plan is None:
            errors.append("Missing returned plan for the recorded incumbent")
            nonempty = False
        else:
            try:
                route = [stop["place_id"] for stop in plan["stops"]]
                if bool(route) != nonempty:
                    errors.append("nonempty flag disagrees with the returned route")
                nonempty = bool(route)
                if _route_scores(case, route) != scores:
                    errors.append("U/T/Z disagree with the returned route")
            except (KeyError, TypeError, ValueError):
                errors.append("Cannot reconstruct the scores of the returned route")
        if not all(_finite(value) for value in scores):
            errors.append("Missing or nonfinite incumbent score")
        elif bound is not None and bound < scores[2] - 1e-6:
            errors.append("Upper bound is below incumbent")
        if status == "OPTIMAL":
            if known is True and not nonempty:
                errors.append("Empty optimum contradicts the nonempty witness")
            if (row.get("exact_optimal") is not True or bound is None
                    or not _finite(scores[2]) or bound - scores[2] >= 1):
                errors.append("OPTIMAL lacks an exact integer objective certificate")

    valid_solution = checked and valid and not violations and not error
    feasible = bool(valid_solution and nonempty)
    quality_valid = bool(valid_solution and not errors)
    utility, travel, objective = scores if quality_valid else (None, None, None)
    # Ignore floating point noise within the integer proof tolerance.
    gap = max(0, bound - objective) if objective is not None and bound is not None else None
    times = row.get("metrics", {})
    return {
        "case_id": case["id"], "method": f"cp-sat-{row.get('config', 'baseline')}", "seed": row["seed"],
        "split": case["split"], "group": case["group"], "n": case["n"],
        "profile": case["profile"], "reward_mode": case["reward_mode"], "status": status,
        "known_nonempty_feasible": known, "has_solution": has_solution, "nonempty": nonempty,
        "validator_valid": valid, "validation_scope": row.get("validation_scope"),
        "checked": checked, "feasible": feasible, "quality_valid": quality_valid,
        "optimal": quality_valid and status == "OPTIMAL",
        "violation_count": violations.total(), "violation_codes": dict(sorted(violations.items())),
        "error": error, "metadata_errors": list(dict.fromkeys(errors)),
        "U": utility, "T": travel, "Z": objective, "bound": bound,
        "gap_absolute": gap, "gap_percent": None if gap is None else 100 * gap / max(1, abs(objective)),
        "solve_seconds": _duration(times.get("solve_seconds")),
        "total_seconds": _duration(times.get("total_seconds")),
    }


def _summary(trials, dimension, value):
    runs = len(trials)
    known = [trial for trial in trials if trial["known_nonempty_feasible"] is True]
    feasible = sum(trial["feasible"] for trial in known)
    checked = sum(trial["checked"] for trial in trials)
    optimal = sum(trial["optimal"] for trial in trials)
    occurrences = Counter()
    affected = Counter()
    for trial in trials:
        occurrences.update(trial["violation_codes"])
        affected.update(trial["violation_codes"].keys())

    def observed(field):
        return [trial[field] for trial in trials if trial[field] is not None]

    absolute_gaps, percent_gaps = observed("gap_absolute"), observed("gap_percent")
    solve_times, latencies = observed("solve_seconds"), sorted(observed("total_seconds"))
    utility, travel, objectives = observed("U"), observed("T"), observed("Z")
    return {
        "dimension": dimension, "value": value, "runs": runs, "known_count": len(known),
        "feasible_count": feasible, "feasibility_rate": feasible / len(known) if known else None,
        "checked_count": checked, "unchecked_count": runs - checked,
        "violations": occurrences.total(), "affected_count": sum(bool(t["violation_count"]) for t in trials),
        "violation_counts": dict(sorted(occurrences.items())), "violation_affected": dict(sorted(affected.items())),
        "optimal_count": optimal, "optimality_rate": optimal / runs if runs else None,
        "quality_count": len(utility), "u_median": median(utility) if utility else None,
        "t_median": median(travel) if travel else None,
        "z_median": median(objectives) if objectives else None, "gap_count": len(absolute_gaps),
        "gap_absolute_median": median(absolute_gaps) if absolute_gaps else None,
        "gap_percent_median": median(percent_gaps) if percent_gaps else None,
        "solve_count": len(solve_times), "solve_median_seconds": median(solve_times) if solve_times else None,
        "latency_count": len(latencies),
        "p95_total_seconds": latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None,
        "error_count": sum(bool(t["error"]) for t in trials),
        "metadata_error_count": sum(bool(t["metadata_errors"]) for t in trials),
        "unknown_count": sum(t["status"] == "UNKNOWN" for t in trials),
    }


def summarize(trials):
    """Summarize the full run and each observed B5 split, size and request profile."""
    trials = list(trials)
    summaries = [_summary(trials, "all", "all")]
    for dimension, values in (("split", ("tuning", "holdout")), ("group", ("small", "medium", "large")),
                              ("profile", PROFILES)):
        for value in values:
            selected = [t for t in trials if t[dimension] == value]
            if selected:
                summaries.append(_summary(selected, dimension, value))
    return summaries
