import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from evaluation.cp_sat.run import run_one
from travel_planner.models import InputError, Place, TripRequest
from travel_planner.solver import plan_trip
from travel_planner.validator import validate_plan
from evaluation.oracle import evaluate_route, exhaustive_optimum


ROOT = Path(__file__).resolve().parents[1]


def make_case(visit_minutes, *, count=1, leg=30, keep_place_duration=True):
    request = {
        "origin_id": "station", "start": "09:00", "end": "11:00",
        "budget_vnd": 0, "interests": [],
    }
    if visit_minutes is not None:
        request["visit_minutes"] = visit_minutes
    places = [
        {"id": str(i), "name": f"Place {i}", "tags": [],
         "open": "09:00", "close": "13:00", "ticket_vnd": 0,
         **({"visit_minutes": 20 + i} if keep_place_duration else {})}
        for i in range(count)
    ]
    ids = ["station", *(place["id"] for place in places)]
    matrix = {a: {b: 0 if a == b else leg for b in ids} for a in ids}
    return {"id": "request-duration", "request": request, "places": places, "travel_minutes": matrix}


class RequestDurationTests(unittest.TestCase):
    def run_cli(self, case):
        with TemporaryDirectory() as directory:
            for name in ("request", "places", "travel_minutes"):
                (Path(directory) / f"{name}.json").write_text(json.dumps(case[name]))
            result = subprocess.run(
                [sys.executable, "-m", "travel_planner.native_cli", "--data-dir", directory, "--json"],
                cwd=ROOT, capture_output=True, text=True, check=True,
            )
        return json.loads(result.stdout)

    def test_cli_uses_common_duration_and_keeps_legacy_fallback(self):
        for visit, expected, elapsed in [
            (45, "10:45", ("09:30", "10:15")),
            (90, "09:00", None),
            (None, "10:20", ("09:30", "09:50")),
        ]:
            with self.subTest(visit=visit):
                output = self.run_cli(make_case(visit))
                self.assertEqual(output["return_time"], expected)
                self.assertTrue(output["validation"]["valid"])
                actual = [(s["start"], s["end"]) for s in output["stops"]]
                self.assertEqual(actual, [] if elapsed is None else [elapsed])

    def test_cli_uses_sixty_minutes_per_stop_and_keeps_travel_and_wait(self):
        case = make_case(60, count=3, leg=10, keep_place_duration=False)
        case["request"]["end"] = "13:00"
        for place in case["places"]:
            place["open"] = "09:15"
        output = self.run_cli(case)
        self.assertEqual(output["return_time"], "12:45")
        self.assertEqual(output["total_travel_minutes"], 40)
        self.assertEqual(len({s["place_id"] for s in output["stops"]}), 3)
        self.assertEqual([(s["start"], s["end"]) for s in output["stops"]],
                         [("09:15", "10:15"), ("10:25", "11:25"), ("11:35", "12:35")])

    def test_experiment_paths_support_missing_place_duration_and_exact_admission(self):
        for config in ("baseline", "prune", "hint", "lin0", "bounds", "redundant"):
            for visit, cutoff, expected in [
                (45, "09:30", "10:45"), (45, "09:29", "09:00"), (90, "09:30", "09:00"),
            ]:
                with self.subTest(config=config, visit=visit, cutoff=cutoff):
                    case = make_case(visit, keep_place_duration=False)
                    case["places"][0]["last_admission"] = cutoff
                    row = run_one(case, config, 0, 2.0)[0]
                    self.assertEqual(row["status"], "OPTIMAL")
                    self.assertEqual(row["plan"]["return_time"], expected)
                    self.assertTrue(row["validator_valid"], row["validation_errors"])
                    if config == "prune" and expected == "09:00":
                        self.assertEqual(row["diagnostics"]["impossible_places"], ["0"])

    def test_validator_and_independent_oracle_reject_late_admission(self):
        case = make_case(45)
        request = TripRequest.from_dict(case["request"])
        place = Place.from_dict(case["places"][0])
        plan = plan_trip(request, [place], case["travel_minutes"])
        self.assertEqual(plan.return_minutes, 645)
        case["places"][0]["last_admission"] = "09:29"
        restricted = Place.from_dict(case["places"][0])
        errors = validate_plan(request, [restricted], case["travel_minutes"], plan)
        self.assertTrue(any(err.startswith("last_admission:") for err in errors), errors)
        checked = evaluate_route(case, ["0"])
        self.assertIn("last_admission:0", checked["errors"])
        self.assertEqual(checked["return_minutes"], plan.return_minutes)

    def test_one_minute_visit_beats_maximum_driving_savings(self):
        # H=120. Stop 0 uses 119 minutes of travel, stop 1 uses zero.
        # Either order needs at least 119 minutes of travel plus two visits.
        case = make_case(1, count=2, leg=60)
        case["travel_minutes"]["0"]["station"] = 59
        case["travel_minutes"]["station"]["1"] = case["travel_minutes"]["1"]["station"] = 0
        case["places"][0]["tags"] = ["culture"]
        for interests, route, score in [(["culture"], ["0"], 121), ([], ["1"], 120)]:
            with self.subTest(interests=interests):
                case["request"]["interests"] = interests
                optimum = exhaustive_optimum(case)
                self.assertEqual((optimum["route"], optimum["objective"]), (route, score))
                row, _ = run_one(case, "hint", 0, 2, optimum=optimum)
                self.assertEqual(row["oracle_assessment"]["conclusion"], "optimal_match")
                self.assertEqual(row["plan"]["solver"]["utility_weight"], 120)
                self.assertEqual((row["hint"]["route"], row["hint"]["objective"]), (route, score))

    def test_explicit_invalid_request_durations_are_rejected(self):
        for invalid in (0, -1, True, "45", 45.0, None):
            case = make_case(45)
            case["request"]["visit_minutes"] = invalid
            with self.subTest(invalid=invalid):
                with self.assertRaises(InputError):
                    TripRequest.from_dict(case["request"])
                with self.assertRaises(ValueError):
                    evaluate_route(case, ["0"])

    def test_admission_cutoff_is_valid_time_inside_opening_window(self):
        raw = make_case(45)["places"][0]
        for invalid in ("8:59", "08:59", "13:01", "24:00"):
            with self.subTest(invalid=invalid), self.assertRaises(InputError):
                Place.from_dict({**raw, "last_admission": invalid})


if __name__ == "__main__":
    unittest.main()
