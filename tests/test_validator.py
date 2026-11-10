from dataclasses import replace
import unittest

from models import Stop, TripPlan
from tests.helpers import make_matrix, make_place, make_request
from validator import validate_plan


class ValidatorTests(unittest.TestCase):
    def setUp(self):
        self.request = make_request()
        self.places = [make_place(open="09:00", close="10:00")]
        self.matrix = make_matrix("a")
        self.matrix["a"]["hotel"] = 20
        # Tính bằng tay: đến 08:10, chờ 09:00, thăm 60 phút, về 10:20.
        self.stop = Stop("a", "Điểm a", 490, 540, 600, 50000)
        self.plan = TripPlan("ok", (self.stop,), 620, 50000, 30)

    def errors(self, plan, request=None, places=None, matrix=None):
        return validate_plan(request or self.request, self.places if places is None else places,
                             self.matrix if matrix is None else matrix, plan)

    def assert_issue(self, plan, code, **kwargs):
        errors = self.errors(plan, **kwargs)
        self.assertTrue(any(error.startswith(code + ":") for error in errors), errors)

    def test_accepts_hand_calculated_plan_without_calling_planner(self):
        self.assertEqual(self.errors(self.plan), [])

    def test_detects_missing_travel_and_overlap(self):
        changed = replace(self.stop, arrival_minutes=480)
        self.assert_issue(replace(self.plan, stops=(changed,)), "arrival")
        second = Stop("b", "Điểm b", 590, 590, 650, 50000)
        plan = TripPlan("ok", (self.stop, second), 660, 100000, 30)
        self.assert_issue(plan, "arrival", places=self.places + [make_place("b")],
                          matrix=make_matrix("a", "b"))

    def test_detects_visit_before_arrival_or_opening(self):
        for start in (480, 500):
            with self.subTest(start=start):
                stop = replace(self.stop, start_minutes=start, end_minutes=start + 60)
                self.assert_issue(replace(self.plan, stops=(stop,)), "start")

    def test_detects_shortened_visit_and_late_closing(self):
        short = replace(self.stop, end_minutes=599)
        self.assert_issue(replace(self.plan, stops=(short,)), "duration")
        late = replace(self.stop, start_minutes=541, end_minutes=601)
        self.assert_issue(replace(self.plan, stops=(late,)), "closing")

    def test_recomputes_budget_from_catalog_even_if_reported_cost_is_lower(self):
        cheap = replace(self.stop, ticket_vnd=0)
        plan = replace(self.plan, stops=(cheap,), total_cost_vnd=0)
        self.assert_issue(plan, "budget", request=make_request(budget_vnd=49999))
        self.assert_issue(plan, "ticket")
        self.assert_issue(plan, "total_cost")

    def test_recomputes_return_and_total_travel(self):
        plan = replace(self.plan, return_minutes=600, total_travel_minutes=10)
        self.assert_issue(plan, "return_time")
        self.assert_issue(plan, "total_travel")
        self.assert_issue(plan, "deadline", request=make_request(end="10:19"))

    def test_exact_return_deadline_and_budget_are_accepted(self):
        self.assertEqual(self.errors(self.plan, request=make_request(end="10:20", budget_vnd=50000)), [])

    def test_detects_duplicate_and_unknown_place(self):
        self.assert_issue(replace(self.plan, stops=(self.stop, self.stop)), "duplicate")
        unknown = replace(self.stop, place_id="unknown")
        self.assert_issue(replace(self.plan, stops=(unknown,)), "unknown_place")

    def test_detects_inconsistent_display_name(self):
        changed = replace(self.stop, name="Sai tên")
        self.assert_issue(replace(self.plan, stops=(changed,)), "name")

    def test_empty_plan_must_have_zero_totals_and_return_at_start(self):
        empty = TripPlan("no_feasible_plan", (), 480, 0, 0, "Không có điểm phù hợp.")
        self.assertEqual(self.errors(empty), [])
        self.assert_issue(replace(empty, total_cost_vnd=1), "total_cost")
        self.assert_issue(replace(empty, return_minutes=500), "return_time")
        self.assert_issue(replace(empty, reason=None), "reason")

    def test_status_must_match_presence_of_stops(self):
        self.assert_issue(replace(self.plan, status="no_feasible_plan"), "status")
        self.assert_issue(replace(self.plan, status="unknown"), "status")

    def test_malformed_numeric_output_is_rejected_without_crashing(self):
        for field, value in [("arrival_minutes", "08:10"), ("start_minutes", -1),
                             ("end_minutes", 1440), ("ticket_vnd", True)]:
            with self.subTest(field=field):
                stop = replace(self.stop, **{field: value})
                self.assert_issue(replace(self.plan, stops=(stop,)), "stop_values")
        for field in ("return_minutes", "total_cost_vnd", "total_travel_minutes"):
            with self.subTest(field=field):
                self.assert_issue(replace(self.plan, **{field: True}), "plan_values")


if __name__ == "__main__":
    unittest.main()
