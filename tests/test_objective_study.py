"""Literal expectations calculated from the published teaching fixtures."""

import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


class ObjectiveStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(__file__).resolve().parents[1] / "objective_study.py"

    def module(self):
        # An absent implementation is a failed requirement, not an import error.
        self.assertTrue(self.path.exists(), "objective study implementation is missing")
        spec = importlib.util.spec_from_file_location("objective_study", self.path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_stage1_oracle_includes_empty_and_all_twenty_feasible_routes(self):
        study = self.module()
        routes = study.enumerate_feasible(study.load_stage1())
        self.assertEqual(len(routes), 21)
        chosen = study.choose_best(routes, 241)
        self.assertEqual(chosen["route"], ["A", "D", "C"])
        self.assertEqual((chosen["utility"], chosen["travel_minutes"], chosen["score"]),
                         (7, 60, 1627))
        self.assertEqual((chosen["ticket_vnd"], chosen["return_minutes"]), (100000, 710))

    def test_schedule_counts_waiting_and_checks_full_visit_and_budget(self):
        study = self.module()
        data = study.load_stage1()
        route = study.evaluate_route(data, ["A", "B", "C"])
        self.assertEqual((route["utility"], route["travel_minutes"], route["wait_minutes"],
                          route["return_minutes"]), (6, 50, 20, 670))
        self.assertEqual(route["stops"][0]["start_minutes"], 510)
        self.assertIsNone(study.evaluate_route(data, ["A", "B", "D"]))
        self.assertIsNone(study.evaluate_route(data, ["A", "A"]))
        data["places"][0]["close"] = "09:00"
        self.assertIsNone(study.evaluate_route(data, ["A"]))

    def test_travel_cap_includes_return_but_excludes_waiting_and_visits(self):
        study = self.module()
        data = study.load_stage1()
        data["request"]["max_travel_minutes"] = 19
        self.assertIsNone(study.evaluate_route(data, ["A"]))
        data["request"]["max_travel_minutes"] = 20
        route = study.evaluate_route(data, ["A"])
        self.assertIsNotNone(route)
        self.assertEqual((route["travel_minutes"], route["wait_minutes"],
                          route["return_minutes"]), (20, 20, 565))
        chosen = study.choose_best(study.enumerate_feasible(data), 241)
        self.assertEqual((chosen["route"], chosen["utility"], chosen["score"]),
                         (["A"], 3, 703))

    def test_zero_travel_cap_allows_empty_and_zero_travel_routes(self):
        study = self.module()
        data = study.load_stage1()
        data["request"]["max_travel_minutes"] = 0
        self.assertEqual([route["route"] for route in study.enumerate_feasible(data)], [[]])
        data["travel_minutes"]["hotel"]["A"] = 0
        data["travel_minutes"]["A"]["hotel"] = 0
        chosen = study.choose_best(study.enumerate_feasible(data), 241)
        self.assertEqual((chosen["route"], chosen["travel_minutes"], chosen["score"]),
                         (["A"], 0, 723))

    def test_null_travel_cap_preserves_unrestricted_feasible_routes(self):
        study = self.module()
        data = study.load_stage1()
        unrestricted = study.enumerate_feasible(data)
        data["request"]["max_travel_minutes"] = None
        self.assertEqual(study.enumerate_feasible(data), unrestricted)

    def test_zero_budget_and_empty_interests_have_hand_checked_optima(self):
        study = self.module()
        data = study.load_stage1()
        data["request"]["budget_vnd"] = 0
        chosen = study.choose_best(study.enumerate_feasible(data), 241)
        self.assertEqual((chosen["route"], chosen["utility"], chosen["score"]),
                         (["C"], 1, 211))
        data = study.load_stage1()
        data["request"]["interests"] = []
        chosen = study.choose_best(study.enumerate_feasible(data), 241)
        self.assertEqual((chosen["route"], chosen["utility"], chosen["travel_minutes"],
                          chosen["score"]), (["A", "B", "C"], 3, 50, 673))

    def test_positive_weight_alternative_can_choose_empty_without_production_claim(self):
        study = self.module()
        routes = study.enumerate_feasible(study.load_stage1())
        chosen = study.choose_best(routes, 1)
        self.assertEqual((chosen["route"], chosen["score"]), ([], 0))
        with self.assertRaises(ValueError):
            study.choose_best(routes, 0)

    def test_pareto_excludes_dominated_but_keeps_equal_tradeoffs(self):
        study = self.module()
        routes = [dict(route=[name], utility=u, travel_minutes=t)
                  for name, u, t in [("a", 6, 50), ("b", 6, 55), ("c", 7, 60),
                                     ("d", 5, 70), ("e", 6, 50)]]
        self.assertEqual([r["route"] for r in study.pareto_front(routes)],
                         [["a"], ["c"], ["e"]])

    def test_distinct_tag_matching_and_exact_return_boundary(self):
        study = self.module()
        data = study.load_stage1()
        data["request"]["interests"] = ["history", "history", "culture"]
        data["places"][0]["tags"] = ["history", "history", "culture"]
        data["request"]["end"] = "09:25"
        chosen = study.evaluate_route(data, ["A"])
        self.assertEqual((chosen["utility"], chosen["return_minutes"]), (3, 565))
        data["request"]["end"] = "09:24"
        self.assertIsNone(study.evaluate_route(data, ["A"]))

    def test_reproducible_artifacts_contain_real_scores_and_solver_comparison(self):
        study = self.module()
        with tempfile.TemporaryDirectory() as tmp:
            result = study.run_study(Path(tmp))
            saved = json.loads((Path(tmp) / "results.json").read_text())
            self.assertEqual(saved, result)
            cases = saved["comparisons"]
            self.assertGreaterEqual(len(cases), 6)
            self.assertTrue(all(len(case["routes"]) == 2 for case in cases))
            self.assertEqual([(r["utility"], r["travel_minutes"], r["score"])
                              for r in cases[0]["routes"]], [(4, 25, 939), (3, 10, 713)])
            baseline = next(r for r in saved["sensitivity"] if r["id"] == "baseline")
            self.assertEqual(baseline["selected"]["score"], 1627)
            self.assertTrue(all(r["cp_sat"]["matches_oracle"]
                                for r in saved["sensitivity"]))
            weights = saved["weight_sensitivity"]
            self.assertEqual(weights[0]["selected"]["route"], [])
            self.assertEqual(weights[-1]["selected"]["score"], 1627)
            inputs = json.loads((Path(tmp) / "inputs.json").read_text())
            self.assertEqual(inputs["stage1"]["request"]["budget_vnd"], 100000)


if __name__ == "__main__":
    unittest.main()
