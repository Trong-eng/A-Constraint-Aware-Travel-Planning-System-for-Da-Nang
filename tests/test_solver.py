"""Kiểm tra CP-SAT bằng vét cạn độc lập trên các bài toán nhỏ."""

from itertools import permutations
import math
import random
import unittest
from unittest.mock import PropertyMock, patch

from ortools.sat.python import cp_model

from models import InputError, SolverInfo, format_time
from planner import plan_trip
from tests.helpers import make_matrix, make_place, make_request
from validator import validate_plan


def exhaustive_best(request, places, matrix):
    """Liệt kê mọi tập con/thứ tự; so sánh hai tiêu chí, không dùng CP-SAT."""
    best = (0, 0)
    for count in range(1, len(places) + 1):
        for route in permutations(places, count):
            clock = request.start_minutes
            previous = request.origin_id
            cost = travel = utility = 0
            for place in route:
                leg = matrix[previous][place.id]
                clock = max(clock + leg, place.open_minutes) + place.visit_minutes
                cost += place.ticket_vnd
                travel += leg
                utility += 1 + len(set(request.interests) & set(place.tags))
                if clock > place.close_minutes or cost > request.budget_vnd:
                    break
                previous = place.id
            else:
                home = matrix[previous][request.origin_id]
                within_travel_cap = (request.max_travel_minutes is None
                                     or travel + home <= request.max_travel_minutes)
                if clock + home <= request.end_minutes and within_travel_cap:
                    best = max(best, (utility, -(travel + home)))
    return best


class SolverTests(unittest.TestCase):
    def test_independent_oracle_obeys_round_trip_travel_cap(self):
        places = [make_place('a', open='09:00', visit_minutes=60)]
        matrix = make_matrix('a', minutes=10)
        for cap, expected in [(None, (2, -20)), (20, (2, -20)),
                              (19, (0, 0)), (0, (0, 0))]:
            with self.subTest(cap=cap):
                self.assertEqual(exhaustive_best(make_request(max_travel_minutes=cap),
                                                 places, matrix), expected)
        self.assertEqual(exhaustive_best(make_request(max_travel_minutes=0),
                                         places, make_matrix('a', minutes=0)), (2, 0))

    def test_finds_better_combination_than_local_choice(self):
        request = make_request(end="10:00", budget_vnd=50000)
        places = [
            make_place("a", tags=["history", "culture"], visit_minutes=90),
            make_place("b", tags=["history"], visit_minutes=35, ticket_vnd=25000),
            make_place("c", tags=["culture"], visit_minutes=35, ticket_vnd=25000),
        ]
        matrix = make_matrix("a", "b", "c")
        plan = plan_trip(request, places, matrix)
        self.assertEqual({s.place_id for s in plan.stops}, {"b", "c"})
        self.assertEqual(plan.total_travel_minutes, 30)
        self.assertEqual(plan.return_minutes, 580)
        self.assertEqual(plan.solver.total_utility, 4)
        self.assertEqual(plan.solver.status, "OPTIMAL")
        self.assertEqual(validate_plan(request, places, matrix, plan), [])

    def test_minimizes_whole_route_not_just_next_leg(self):
        matrix = {"hotel": {"hotel": 0, "a": 1, "b": 10},
                  "a": {"hotel": 1, "a": 0, "b": 50},
                  "b": {"hotel": 10, "a": 1, "b": 0}}
        plan = plan_trip(make_request(end="10:00"),
                         [make_place("a", visit_minutes=10), make_place("b", visit_minutes=10)], matrix)
        self.assertEqual([s.place_id for s in plan.stops], ["b", "a"])
        self.assertEqual(plan.total_travel_minutes, 12)
        self.assertEqual(plan.return_minutes, 512)

    def test_one_utility_point_has_priority_over_any_feasible_travel_saving(self):
        matrix = make_matrix("a", "b", minutes=0)
        matrix["hotel"]["a"] = matrix["a"]["hotel"] = 59
        places = [make_place("a", tags=["history", "culture"], visit_minutes=1),
                  make_place("b", tags=["history"], visit_minutes=1)]
        plan = plan_trip(make_request(end="10:00", budget_vnd=50000), places, matrix)
        self.assertEqual([s.place_id for s in plan.stops], ["a"])
        self.assertEqual(plan.solver.utility_weight, 121)
        self.assertEqual(plan.solver.objective_value, 245)

    def test_route_must_include_hotel_even_if_places_form_a_cheap_cycle(self):
        matrix = make_matrix("a", "b", minutes=0)
        matrix["hotel"]["a"] = matrix["hotel"]["b"] = 1000
        plan = plan_trip(make_request(end="10:00"),
                         [make_place("a", visit_minutes=10), make_place("b", visit_minutes=10)], matrix)
        self.assertEqual(plan.status, "no_feasible_plan")
        self.assertEqual(plan.stops, ())
        self.assertEqual(plan.solver.status, "OPTIMAL")
        self.assertEqual(plan.solver.objective_value, 0)

    def test_optional_closed_place_does_not_make_whole_model_infeasible(self):
        places = [make_place("closed", open="13:00", close="14:00"),
                  make_place("a", visit_minutes=10)]
        plan = plan_trip(make_request(end="10:00"), places, make_matrix("a", "closed"))
        self.assertEqual([s.place_id for s in plan.stops], ["a"])
        self.assertEqual(plan.solver.status, "OPTIMAL")

    def test_empty_catalog_is_optimal_empty(self):
        plan = plan_trip(make_request(), [], make_matrix())
        self.assertEqual(plan.status, "no_feasible_plan")
        self.assertEqual(plan.solver.status, "OPTIMAL")
        self.assertEqual(plan.solver.total_utility, 0)
        self.assertIn("best_objective_bound", plan.to_dict()["solver"])
        self.assertEqual(plan.to_dict()["solver"]["best_objective_bound"], 0.0)

    def test_matches_exhaustive_optimum_on_small_directed_instances(self):
        rng = random.Random(42)
        for case in range(12):
            request = make_request(end="10:30", budget_vnd=rng.choice([0, 50000, 100000]))
            places = [make_place(str(i), open=format_time(480 + rng.randrange(0, 60)),
                                 close=format_time(600 + rng.randrange(0, 90)),
                                 visit_minutes=rng.randrange(10, 61),
                                 ticket_vnd=rng.choice([0, 25000, 50000]),
                                 tags=rng.choice([[], ["history"], ["culture", "history"]]))
                      for i in range(4)]
            matrix = make_matrix(*(p.id for p in places))
            for source, row in matrix.items():
                for dest in row:
                    row[dest] = 0 if source == dest else rng.randrange(0, 31)
            for cap in (None, 0, 15, 30, 60):
                capped_request = make_request(end="10:30", budget_vnd=request.budget_vnd,
                                              max_travel_minutes=cap)
                with self.subTest(case=case, cap=cap):
                    plan = plan_trip(capped_request, places, matrix)
                    self.assertEqual(plan.solver.status, "OPTIMAL")
                    self.assertEqual((plan.solver.total_utility, -plan.total_travel_minutes),
                                     exhaustive_best(capped_request, places, matrix))
                    if cap is not None:
                        self.assertLessEqual(plan.total_travel_minutes, cap)
                    self.assertIn("best_objective_bound", plan.to_dict()["solver"])
                    bound = plan.to_dict()["solver"]["best_objective_bound"]
                    self.assertTrue(math.isfinite(bound))
                    self.assertGreaterEqual(bound, plan.solver.objective_value)
                    self.assertEqual(validate_plan(capped_request, places, matrix, plan), [])

    def test_result_exposes_solver_and_objective_for_presentation(self):
        plan = plan_trip(make_request(), [make_place()], make_matrix("a"))
        info = plan.to_dict()["solver"]
        self.assertEqual(info["name"], "OR-Tools CP-SAT")
        self.assertEqual(info["status"], "OPTIMAL")
        self.assertTrue(info["optimal"])
        self.assertEqual(info["total_utility"], 2)
        self.assertEqual(info["objective_value"], 1062)
        self.assertIn("best_objective_bound", info)
        self.assertEqual(info["best_objective_bound"], 1062.0)

    def test_existing_five_argument_solver_info_serializes_absent_bound_as_null(self):
        info = SolverInfo("UNKNOWN", None, None, 541, 0.001)
        self.assertIn("best_objective_bound", info.to_dict())
        self.assertIsNone(info.to_dict()["best_objective_bound"])

    def test_nonpositive_nonfinite_or_boolean_time_limit_is_input_error(self):
        for limit in (0, -1, float("inf"), float("nan"), True, "10"):
            with self.subTest(limit=limit), self.assertRaises(InputError):
                plan_trip(make_request(), [], make_matrix(), time_limit_seconds=limit)

    def test_oversized_integers_produce_input_error_not_native_overflow(self):
        for request, place, matrix in [
            (make_request(budget_vnd=10**30), make_place(), make_matrix("a")),
            (make_request(), make_place(ticket_vnd=10**30), make_matrix("a")),
            (make_request(), make_place(visit_minutes=10**30), make_matrix("a")),
            (make_request(), make_place(), make_matrix("a", minutes=10**30)),
        ]:
            with self.subTest(request=request, place=place), self.assertRaises(InputError):
                plan_trip(request, [place], matrix)

    def solver_status_override(self, status):
        # Chạy solver thật để có response hợp lệ, chỉ giả lập trạng thái ngắt tìm kiếm.
        original_solve = cp_model.CpSolver.solve

        def solve_with_status(solver, model, *args, **kwargs):
            original_solve(solver, model, *args, **kwargs)
            return status

        return patch.object(cp_model.CpSolver, "solve", solve_with_status)

    def test_feasible_nonempty_is_not_reported_as_proven_optimal(self):
        with self.solver_status_override(cp_model.FEASIBLE), patch.object(
                cp_model.CpSolver, "best_objective_bound", new_callable=PropertyMock,
                return_value=1100.0):
            plan = plan_trip(make_request(), [make_place()], make_matrix("a"))
        self.assertEqual(plan.status, "ok")
        self.assertEqual(plan.solver.status, "FEASIBLE")
        self.assertFalse(plan.to_dict()["solver"]["optimal"])
        self.assertIn("best_objective_bound", plan.to_dict()["solver"])
        bound = plan.to_dict()["solver"]["best_objective_bound"]
        self.assertEqual(bound, 1100.0)
        self.assertTrue(math.isfinite(bound))
        self.assertGreaterEqual(bound, plan.solver.objective_value)

    def test_feasible_empty_does_not_claim_no_feasible_itinerary_exists(self):
        with self.solver_status_override(cp_model.FEASIBLE):
            plan = plan_trip(make_request(), [], make_matrix())
        self.assertEqual(plan.status, "unknown")
        self.assertTrue(plan.reason)
        self.assertFalse(plan.to_dict()["solver"]["optimal"])
        self.assertIn("best_objective_bound", plan.to_dict()["solver"])
        self.assertEqual(plan.to_dict()["solver"]["best_objective_bound"], 0.0)

    def test_unknown_does_not_read_unavailable_solution_or_claim_infeasibility(self):
        with self.solver_status_override(cp_model.UNKNOWN), patch.object(
                cp_model.CpSolver, "value", side_effect=AssertionError("No solution values")), patch.object(
                cp_model.CpSolver, "best_objective_bound", new_callable=PropertyMock,
                side_effect=AssertionError("No certified bound")):
            plan = plan_trip(make_request(), [make_place()], make_matrix("a"))
        self.assertEqual(plan.status, "unknown")
        self.assertEqual(plan.solver.status, "UNKNOWN")
        self.assertIsNone(plan.solver.objective_value)
        self.assertIsNone(plan.solver.total_utility)
        self.assertIn("best_objective_bound", plan.to_dict()["solver"])
        self.assertIsNone(plan.to_dict()["solver"]["best_objective_bound"])

    def test_invalid_or_unexpected_infeasible_model_is_a_solver_error(self):
        for status in (cp_model.MODEL_INVALID, cp_model.INFEASIBLE):
            with self.subTest(status=status), self.solver_status_override(status), self.assertRaises(RuntimeError):
                plan_trip(make_request(), [], make_matrix())


if __name__ == "__main__":
    unittest.main()
