import unittest

from models import InputError
from planner import plan_trip
from tests.helpers import make_matrix, make_place, make_request


class PlannerTests(unittest.TestCase):
    def test_waits_for_opening_and_counts_asymmetric_return(self):
        matrix = make_matrix("a")
        matrix["a"]["hotel"] = 20
        plan = plan_trip(make_request(), [make_place(open="09:00")], matrix)
        output = plan.to_dict()
        self.assertEqual(output.pop("solver")["status"], "OPTIMAL")
        self.assertEqual(output, {
            "status": "ok", "reason": None,
            "stops": [{"place_id": "a", "name": "Điểm a", "arrival": "08:10",
                       "start": "09:00", "end": "10:00", "ticket_vnd": 50000}],
            "return_time": "10:20", "total_cost_vnd": 50000,
            "total_travel_minutes": 30,
        })

    def test_prioritizes_interest_matches_over_shorter_travel(self):
        matrix = make_matrix("a", "b")
        matrix["hotel"]["a"] = 20
        places = [make_place("b"), make_place("a", tags=["history", "culture"])]
        plan = plan_trip(make_request(budget_vnd=50000), places, matrix)
        self.assertEqual([stop.place_id for stop in plan.stops], ["a"])

    def test_ties_in_utility_choose_shorter_route_and_allow_equal_optima(self):
        matrix = make_matrix("b", "a")
        matrix["hotel"]["b"] = 5
        places = [make_place("b"), make_place("a")]
        request = make_request(budget_vnd=50000)
        self.assertEqual(plan_trip(request, places, matrix).stops[0].place_id, "b")
        matrix["hotel"]["a"] = 5
        for ordered_places in (places, list(reversed(places))):
            plan = plan_trip(request, ordered_places, matrix)
            self.assertIn(plan.stops[0].place_id, {"a", "b"})
            self.assertEqual((plan.solver.total_utility, plan.total_travel_minutes), (2, 15))

    def test_duplicate_tags_do_not_inflate_preference_score(self):
        places = [make_place("a", tags=["history"] * 3),
                  make_place("b", tags=["history", "culture"])]
        plan = plan_trip(make_request(budget_vnd=50000), places, make_matrix("a", "b"))
        self.assertEqual(plan.stops[0].place_id, "b")

    def test_cumulative_budget_prevents_second_paid_stop(self):
        plan = plan_trip(make_request(budget_vnd=75000),
                         [make_place("a"), make_place("b")], make_matrix("a", "b"))
        self.assertEqual(len(plan.stops), 1)
        self.assertEqual(plan.total_cost_vnd, 50000)

    def test_next_stop_uses_previous_location_and_departure(self):
        matrix = make_matrix("a", "b")
        matrix["a"]["b"] = 25
        plan = plan_trip(make_request(), [make_place("a"), make_place("b", visit_minutes=30)], matrix)
        self.assertEqual([(s.place_id, s.arrival_minutes, s.end_minutes) for s in plan.stops],
                         [("b", 490, 520), ("a", 530, 590)])
        self.assertEqual((plan.return_minutes, plan.total_travel_minutes), (600, 30))

    def test_exact_budget_closing_and_return_limits_are_allowed(self):
        plan = plan_trip(make_request(end="10:10", budget_vnd=50000),
                         [make_place(open="09:00", close="10:00")], make_matrix("a"))
        self.assertEqual(plan.status, "ok")
        self.assertEqual(plan.return_minutes, 610)

    def test_stop_that_leaves_no_time_to_return_is_rejected(self):
        plan = plan_trip(make_request(end="10:09"),
                         [make_place(open="09:00")], make_matrix("a"))
        self.assertEqual(plan.stops, ())
        self.assertEqual(plan.return_minutes, 480)

    def test_entire_visit_must_fit_before_closing(self):
        plan = plan_trip(make_request(), [make_place(close="09:00")], make_matrix("a"))
        self.assertEqual(plan.stops, ())

    def test_zero_budget_can_select_free_places_with_no_interests(self):
        plan = plan_trip(make_request(budget_vnd=0, interests=[]),
                         [make_place(ticket_vnd=0)], make_matrix("a"))
        self.assertEqual(plan.status, "ok")
        self.assertEqual(plan.total_cost_vnd, 0)

    def test_infeasible_high_ranked_place_does_not_block_other_places(self):
        places = [make_place("a", tags=["history", "culture"], ticket_vnd=200000),
                  make_place("b", tags=["nature"])]
        plan = plan_trip(make_request(), places, make_matrix("a", "b"))
        self.assertEqual([stop.place_id for stop in plan.stops], ["b"])

    def test_empty_or_unaffordable_catalog_returns_reason_and_zero_totals(self):
        for places, matrix in [([], make_matrix()), ([make_place(ticket_vnd=200000)], make_matrix("a"))]:
            with self.subTest(places=places):
                plan = plan_trip(make_request(), places, matrix)
                self.assertEqual(plan.status, "no_feasible_plan")
                self.assertTrue(plan.reason)
                self.assertEqual((plan.stops, plan.total_cost_vnd, plan.total_travel_minutes), ((), 0, 0))

    def test_missing_return_route_is_an_input_error(self):
        matrix = make_matrix("a")
        del matrix["a"]["hotel"]
        with self.assertRaises(InputError):
            plan_trip(make_request(), [make_place()], matrix)


if __name__ == "__main__":
    unittest.main()
