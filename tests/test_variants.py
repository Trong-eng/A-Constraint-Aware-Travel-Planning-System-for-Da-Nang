"""Đối chứng cải tiến với oracle; không dùng oracle trong heuristic production."""

import copy
import json
from pathlib import Path
import random
import unittest

from ortools.sat.python import cp_model

from travel_planner.greedy_hint import apply_greedy_hint
from evaluation.cp_sat.variants import VariantPlanner
from travel_planner.models import Place, TripRequest
from travel_planner.validator import validate_plan
from evaluation.oracle import exhaustive_optimum


ROOT = Path(__file__).resolve().parents[1]
HAND = {c["id"]: c for c in json.loads(
    (ROOT / "evaluation/fixtures/hand_cases.json").read_text())["cases"]}


def nonmetric_case():
    """No singleton fits, but hotel→B→A→hotel takes only five minutes."""
    return {
        "request": {"origin_id": "hotel", "start": "08:00", "end": "08:10",
                    "budget_vnd": 0, "interests": [], "max_travel_minutes": 3},
        "places": [{"id": p, "name": p, "open": "08:00", "close": "08:10",
                    "visit_minutes": 1, "ticket_vnd": 0, "tags": []}
                   for p in ("A", "B")],
        "travel_minutes": {"hotel": {"hotel": 0, "A": 20, "B": 1},
                           "A": {"hotel": 1, "A": 0, "B": 20},
                           "B": {"hotel": 20, "A": 1, "B": 0}},
    }


def planner_for(case, **flags):
    return VariantPlanner(TripRequest.from_dict(case["request"]),
                          [Place.from_dict(p) for p in case["places"]],
                          case["travel_minutes"], **flags)


def solve_model(planner, *, fix_hint=False):
    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_time_in_seconds = 5.0
    solver.parameters.absolute_gap_limit = 0.0
    solver.parameters.relative_gap_limit = 0.0
    solver.parameters.fix_variables_to_their_hinted_value = fix_hint
    status = solver.solve(planner.model)
    return solver, status


def random_case(seed):
    rng = random.Random(seed)
    n = 3 + seed % 4
    ids = ["hotel"] + [f"P{i}" for i in range(n)]
    horizon = rng.randrange(30, 121)
    clock = lambda m: f"{m // 60:02d}:{m % 60:02d}"
    places = []
    for index, place_id in enumerate(ids[1:]):
        opening = rng.randrange(470, 560)
        closing = opening + rng.randrange(5, 100)
        places.append({"id": place_id, "name": place_id,
                       "open": clock(opening), "close": clock(closing),
                       "visit_minutes": rng.randrange(1, 21),
                       "ticket_vnd": rng.randrange(0, 5),
                       "tags": rng.sample(["a", "b", "c"], rng.randrange(4))})
        if seed % 2 and index < 2:
            middle = (opening + closing) // 2
            places[-1].update(windows=[[clock(opening), clock(middle)],
                                       [clock(middle + 1), clock(closing)]],
                              ticket_group="shared", ticket_vnd=2)
            if index == 1:
                places[-1]["access_mode"] = "fixed_start"
    return {"request": {"origin_id": "hotel", "start": "08:00",
                        "end": clock(480 + horizon), "budget_vnd": rng.randrange(0, 14),
                        "interests": ["a", "b"],
                        "max_travel_minutes": rng.choice([None, 0, 25, 60])},
            "places": places,
            "travel_minutes": {a: {b: 0 if a == b else rng.randrange(0, 31)
                                   for b in ids} for a in ids}}


class VariantTests(unittest.TestCase):
    def assert_optimum(self, case, flags):
        expected = exhaustive_optimum(case)
        planner = planner_for(case, **flags)
        planner.build_model()
        self.assertEqual(planner.model.validate(), "")
        solver, status = solve_model(planner)
        self.assertEqual(status, cp_model.OPTIMAL)
        plan = planner.extract_plan(solver, status)
        self.assertEqual(validate_plan(planner.request, list(planner.places.values()),
                                       planner.travel_minutes, plan), [])
        self.assertEqual((plan.solver.total_utility, plan.total_travel_minutes,
                          plan.solver.objective_value),
                         (expected["utility"], expected["travel_minutes"],
                          expected["objective"]))
        return planner, solver, plan

    def test_prunes_direct_arcs_without_losing_nonmetric_combo(self):
        planner, _, plan = self.assert_optimum(nonmetric_case(),
                                              {"bounds": True, "prune": True})
        self.assertEqual([s.place_id for s in plan.stops], ["B", "A"])
        self.assertEqual((plan.return_minutes, plan.total_travel_minutes), (485, 3))
        self.assertNotIn((0, 1), planner.variables.arc)
        self.assertNotIn((2, 0), planner.variables.arc)
        self.assertIn((2, 1), planner.variables.arc)
        self.assertGreater(planner.diagnostics["pruned_arc_count"], 0)

    def test_late_unselected_opening_keeps_max_aux_feasible(self):
        case = copy.deepcopy(HAND["H01"])
        case["places"][2].update(open="15:00", close="16:00")
        planner, solver, plan = self.assert_optimum(case, {"bounds": True, "prune": True})
        self.assertEqual(plan.solver.objective_value, 870)
        self.assertEqual(solver.value(planner.variables.arrival[3]), 480)
        self.assertEqual(solver.value(planner.variables.start[3]), 480)
        index = next(i for i, v in enumerate(planner.model.proto.variables)
                     if v.name == "earliest_start_C")
        self.assertEqual(solver.value(planner.model.get_int_var_from_proto_index(index)), 900)

    def test_close_before_departure_preserves_empty_route(self):
        case = nonmetric_case()
        for place in case["places"]:
            place.update(open="06:00", close="07:00")
        _, _, plan = self.assert_optimum(case, {"bounds": True, "prune": True,
                                              "redundant": True})
        self.assertEqual(plan.status, "no_feasible_plan")
        self.assertEqual(plan.solver.objective_value, 0)

    def test_zero_travel_cap_keeps_zero_travel_visits(self):
        case = copy.deepcopy(HAND["H10"])
        for row in case["travel_minutes"].values():
            row.update({key: 0 for key in row})
        _, _, plan = self.assert_optimum(case, {"bounds": True, "prune": True,
                                              "redundant": True})
        self.assertEqual((plan.solver.total_utility, plan.total_travel_minutes), (5, 0))

    def test_empty_catalog_keeps_depot_self_loop(self):
        case = nonmetric_case()
        case["places"] = []
        case["travel_minutes"] = {"hotel": {"hotel": 0}}
        _, _, plan = self.assert_optimum(case, {"bounds": True, "prune": True,
                                              "redundant": True})
        self.assertEqual((plan.status, plan.return_minutes), ("no_feasible_plan", 480))

    def test_each_variant_matches_independent_oracle_on_seeded_directed_cases(self):
        flags = [{"bounds": True}, {"prune": True}, {"redundant": True},
                 {"bounds": True, "prune": True, "redundant": True}]
        for seed in range(16):
            for config in flags:
                with self.subTest(seed=seed, config=config):
                    self.assert_optimum(random_case(seed), config)

    def test_all_feasible_routes_survive_combined_formulation(self):
        for name, case in [("H01", HAND["H01"]), ("H06", HAND["H06"]),
                           ("nonmetric", nonmetric_case())]:
            feasible = [r for r in exhaustive_optimum(case)["routes"] if r["feasible"]]
            for route in feasible:
                with self.subTest(case=name, route=route["route"]):
                    planner = planner_for(case, bounds=True, prune=True, redundant=True)
                    planner.build_model()
                    nodes = [planner.node_ids.index(p) for p in route["route"]]
                    edges = set(zip([0] + nodes, nodes + [0])) if nodes else set()
                    self.assertTrue(edges.issubset(planner.variables.arc))
                    for i, visit in planner.variables.visit.items():
                        planner.model.add(visit == int(i in nodes))
                    for edge, arc in planner.variables.arc.items():
                        planner.model.add(arc == int(edge in edges))
                    planner.model.add(planner.variables.empty == int(not nodes))
                    solver, status = solve_model(planner)
                    self.assertEqual(status, cp_model.OPTIMAL)
                    self.assertEqual(solver.value(planner.objective), route["objective"])

    def test_hint_is_valid_and_does_not_lock_solver_to_empty(self):
        planner = planner_for(nonmetric_case(), bounds=True, prune=True, redundant=True)
        planner.build_model()
        info = apply_greedy_hint(planner)
        self.assertTrue(info["valid"])
        self.assertEqual(info["route"], [])
        fixed, status = solve_model(planner, fix_hint=True)
        self.assertEqual(status, cp_model.OPTIMAL)
        self.assertEqual(fixed.value(planner.objective), 0)
        free, status = solve_model(planner)
        self.assertEqual(status, cp_model.OPTIMAL)
        self.assertEqual(free.value(planner.objective), 17)

    def test_hint_respects_waiting_and_unselected_aux_and_can_be_reapplied(self):
        case = copy.deepcopy(HAND["H06"])
        case["places"][2].update(open="15:00", close="16:00")
        planner = planner_for(case, bounds=True, prune=True, redundant=True)
        planner.build_model()
        first = apply_greedy_hint(planner)
        second = apply_greedy_hint(planner)
        self.assertEqual(first["route"], second["route"])
        self.assertTrue(second["valid"])
        self.assertGreaterEqual(second["seconds"], 0)
        self.assertEqual(planner.model.validate(), "")
        solver, status = solve_model(planner, fix_hint=True)
        self.assertEqual(status, cp_model.OPTIMAL)
        self.assertEqual((second["utility"], second["travel_minutes"], second["objective"]),
                         (5, 30, 470))
        self.assertEqual(solver.value(planner.objective), second["objective"])


if __name__ == "__main__":
    unittest.main()
