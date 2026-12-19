from dataclasses import replace
import unittest

from ortools.sat.python import cp_model

from travel_planner.greedy_hint import apply_greedy_hint
from travel_planner.models import InputError, Place, TripRequest
from travel_planner.solver import DayTripPlanner
from travel_planner.validator import validate_plan


def place(pid, **fields):
    return Place.from_dict({"id": pid, "name": pid, "tags": ["culture"],
                            "windows": [["00:00", "24:00"]], "ticket_vnd": 0,
                            **fields}, default_visit_minutes=45)


def planner(places, *, start="10:00", end="18:00", leg=0, budget=0, visit_minutes=45):
    request = TripRequest.from_dict({"origin_id": "station", "start": start, "end": end,
                                     "budget_vnd": budget, "interests": ["culture"],
                                     "visit_minutes": visit_minutes})
    ids = [request.origin_id, *(p.id for p in places)]
    travel = {a: {b: 0 if a == b else leg for b in ids} for a in ids}
    return DayTripPlanner(request, places, travel)


class VisitConstraintTests(unittest.TestCase):
    def check_plan(self, model, result):
        return validate_plan(model.request, list(model.places.values()), model.travel_minutes, result)

    def test_split_hours_whole_visit_and_break(self):
        museum = place("museum", windows=[["08:00", "11:30"], ["13:30", "17:00"]])
        for arrival, start, end in [("10:45", 645, 690), ("11:10", 810, 855)]:
            with self.subTest(arrival=arrival):
                model = planner([museum], start=arrival)
                plan = model.solve()
                self.assertEqual([(s.start_minutes, s.end_minutes) for s in plan.stops], [(start, end)])
                self.assertEqual(self.check_plan(model, plan), [])
        crossing = replace(plan.stops[0], start_minutes=670, end_minutes=715)
        self.assertTrue(any(error.startswith("closing:") for error in self.check_plan(
            model, replace(plan, stops=(crossing,), return_minutes=715))))

    def test_fixed_shows_arrival_and_selected_duration(self):
        show = place("show", access_mode="fixed_start", windows=[["10:00", "10:20"], ["15:00", "15:50"]])
        for start, expected in [("09:55", [(600, 620)]), ("10:00", [(600, 620)]),
                                ("10:01", [(900, 950)]), ("15:01", [])]:
            with self.subTest(start=start):
                model = planner([show], start=start, visit_minutes=90)
                plan = model.solve(add_hint=apply_greedy_hint)
                self.assertEqual([(s.start_minutes, s.end_minutes) for s in plan.stops], expected)
                self.assertEqual(self.check_plan(model, plan), [])
        model = planner([show], start="10:01")
        plan = model.solve()
        for stop in (replace(plan.stops[0], start_minutes=601), replace(plan.stops[0], end_minutes=945)):
            self.assertTrue(self.check_plan(model, replace(plan, stops=(stop,))))

    def test_charge_first_stop_of_each_group_and_score_every_visit(self):
        points = [place("gate", ticket_vnd=40_000, ticket_group="mountain"),
                  place("cave", ticket_vnd=40_000, ticket_group="mountain"),
                  place("museum", ticket_vnd=10_000, ticket_group="village"),
                  place("stage", ticket_vnd=10_000, ticket_group="village")]
        for subset, budget, count, price in [(points, 50_000, 4, 50_000), (points[:2], 39_999, 0, 0),
                                              (points[1:2], 40_000, 1, 40_000)]:
            with self.subTest(budget=budget):
                model = planner(subset, budget=budget)
                result = model.solve(add_hint=apply_greedy_hint)
                self.assertEqual(result.total_cost_vnd, price)
                self.assertEqual(result.solver.total_utility, 2 * count)
                self.assertEqual(len(result.stops), count)
                self.assertEqual(self.check_plan(model, result), [])
        model = planner(points[:2], budget=40_000)
        plan = model.solve()
        first, second = plan.stops
        self.assertEqual([first.ticket_vnd, second.ticket_vnd], [40_000, 0])
        for charges in ((0, 0), (0, 40_000), (40_000, 40_000)):
            stops = (replace(first, ticket_vnd=charges[0]), replace(second, ticket_vnd=charges[1]))
            self.assertTrue(any(error.startswith("ticket:") for error in self.check_plan(
                model, replace(plan, stops=stops, total_cost_vnd=sum(charges)))))
        with self.assertRaises(InputError):
            planner([points[0], replace(points[1], ticket_vnd=0)])

    def test_complete_hint_survives_rebuild_with_skipped_slots_and_cutoff(self):
        venue = place("venue", windows=[["08:00", "08:10"], ["10:00", "11:00"], ["15:00", "16:00"]],
                      last_admission="14:30", ticket_group="pass", ticket_vnd=100)
        show = place("show", windows=[["09:00", "09:45"], ["12:00", "12:35"]],
                     access_mode="fixed_start", ticket_group="pass", ticket_vnd=100)
        model = planner([venue, show], start="09:45", budget=100)
        for _ in range(2):
            model.build_model()
            hint = apply_greedy_hint(model)
            self.assertEqual(len(hint["route"]), 2)
            self.assertEqual(len(model.model.proto.solution_hint.vars), len(model.model.proto.variables))
            solver = cp_model.CpSolver()
            solver.parameters.fix_variables_to_their_hinted_value = True
            status = solver.solve(model.model)
            self.assertEqual(status, cp_model.OPTIMAL)
            self.assertEqual(self.check_plan(model, model.extract_plan(solver, status)), [])
        model = planner([venue], start="11:15", budget=100)
        self.assertEqual(model.solve().status, "no_feasible_plan")
