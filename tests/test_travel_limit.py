"""Travel caps constrain real routes, independently of the utility objective."""

from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from models import InputError, TripRequest
from planner import plan_trip
from tests.helpers import make_matrix, make_place, make_request
from tests.test_models import request_data
from validator import validate_plan


ROOT = Path(__file__).resolve().parents[1]


class TravelLimitTests(unittest.TestCase):
    def test_cap_excludes_higher_utility_route(self):
        places = [make_place("a", tags=["history", "culture"]), make_place("b")]
        matrix = make_matrix("a", "b")
        matrix["a"]["hotel"] = 20
        unrestricted = plan_trip(make_request(budget_vnd=50000), places, matrix)
        self.assertEqual([s.place_id for s in unrestricted.stops], ["a"])
        capped = plan_trip(make_request(budget_vnd=50000, max_travel_minutes=20), places, matrix)
        self.assertEqual([s.place_id for s in capped.stops], ["b"])
        self.assertEqual(capped.total_travel_minutes, 20)

    def test_cap_counts_return_but_excludes_waiting_and_visit(self):
        places = [make_place(open="09:00")]
        matrix = make_matrix("a")
        matrix["a"]["hotel"] = 20
        for cap, expected_status in ((29, "no_feasible_plan"), (30, "ok")):
            with self.subTest(cap=cap):
                request = make_request(max_travel_minutes=cap)
                result = plan_trip(request, places, matrix)
                self.assertEqual(result.status, expected_status)
                self.assertEqual(validate_plan(request, places, matrix, result), [])
                if cap == 30:
                    self.assertEqual((result.total_travel_minutes, result.return_minutes), (30, 620))

    def test_zero_cap_is_enforced_and_allows_zero_travel_visits(self):
        request = make_request(max_travel_minutes=0)
        for minutes, status in ((10, "no_feasible_plan"), (0, "ok")):
            with self.subTest(minutes=minutes):
                result = plan_trip(request, [make_place()], make_matrix("a", minutes=minutes))
                self.assertEqual(result.status, status)
                self.assertEqual(result.total_travel_minutes, 0)

    def test_missing_null_and_python_none_keep_previous_result(self):
        requests = [make_request(), make_request(max_travel_minutes=None),
                    TripRequest("hotel", 480, 1020, 100000, ("history", "culture"), None)]
        for request in requests:
            with self.subTest(request=request):
                self.assertIsNone(request.max_travel_minutes)
                result = plan_trip(request, [make_place()], make_matrix("a"))
                self.assertEqual((result.status, result.total_travel_minutes, result.solver.total_utility),
                                 ("ok", 20, 2))

    def test_invalid_cap_rejected_in_json_and_direct_constructor(self):
        for value in (-1, True, False, 1.5, "55", "", [], {}):
            with self.subTest(value=value):
                with self.assertRaises(InputError):
                    make_request(max_travel_minutes=value)
                with self.assertRaises(InputError):
                    TripRequest("hotel", 480, 1020, 100000, (), max_travel_minutes=value)

    def test_very_large_cap_is_effectively_unbounded_without_overflow(self):
        result = plan_trip(make_request(max_travel_minutes=10**30), [make_place()], make_matrix("a"))
        self.assertEqual((result.status, result.total_travel_minutes), ("ok", 20))

    def test_zero_cap_with_empty_catalog(self):
        result = plan_trip(make_request(max_travel_minutes=0), [], make_matrix())
        self.assertEqual((result.status, result.total_travel_minutes), ("no_feasible_plan", 0))

    def test_validator_recomputes_cap_even_when_reported_total_is_forged(self):
        places, matrix = [make_place()], make_matrix("a")
        plan = plan_trip(make_request(), places, matrix)
        for reported in (20, 0):
            with self.subTest(reported=reported):
                errors = validate_plan(make_request(max_travel_minutes=19), places, matrix,
                                       replace(plan, total_travel_minutes=reported))
                self.assertTrue(any(e.startswith("travel_limit:") for e in errors), errors)
        self.assertEqual(validate_plan(make_request(max_travel_minutes=20), places, matrix, plan), [])

    def test_json_cli_applies_optional_cap_and_validates_input(self):
        # A complete one-place fixture with 10 minutes outbound and 20 inbound.
        place = {"id": "a", "name": "A", "tags": ["history"], "open": "09:00",
                 "close": "17:00", "visit_minutes": 60, "ticket_vnd": 0}
        matrix = {"hotel": {"hotel": 0, "a": 10}, "a": {"hotel": 20, "a": 0}}
        for extra, code, status in (({}, 0, "ok"), ({"max_travel_minutes": None}, 0, "ok"),
                                    ({"max_travel_minutes": 30}, 0, "ok"),
                                    ({"max_travel_minutes": 29}, 0, "no_feasible_plan"),
                                    ({"max_travel_minutes": 0}, 0, "no_feasible_plan"),
                                    ({"max_travel_minutes": -1}, 2, "input_error")):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as directory:
                for name, data in (("request", request_data(**extra)), ("places", [place]),
                                   ("travel_minutes", matrix)):
                    (Path(directory) / f"{name}.json").write_text(json.dumps(data))
                result = subprocess.run([sys.executable, str(ROOT / "main.py"), "--json",
                                         "--data-dir", directory], text=True, capture_output=True, timeout=10)
                self.assertEqual(result.returncode, code, result.stderr)
                response = json.loads(result.stderr if code else result.stdout)
                self.assertEqual(response["status"], status)
                if not code:
                    self.assertTrue(response["validation"]["valid"])
