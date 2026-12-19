import copy
import json
from pathlib import Path
import unittest

from evaluation.oracle import evaluate_route, exhaustive_optimum


FIXTURES = Path(__file__).resolve().parents[1] / "evaluation" / "fixtures"


def cases_by_id():
    return {case["id"]: case for case in json.loads(
        (FIXTURES / "hand_cases.json").read_text())["cases"]}


class OracleTests(unittest.TestCase):
    def setUp(self):
        self.cases = cases_by_id()

    def test_all_hand_derived_optima_and_witnesses(self):
        expected = json.loads((FIXTURES / "hand_expected.json").read_text())["cases"]
        self.assertEqual(len(expected), 12)
        self.assertEqual(set(self.cases), {item["id"] for item in expected})
        for answer in expected:
            with self.subTest(case=answer["id"]):
                case = self.cases[answer["id"]]
                optimum = exhaustive_optimum(case)
                witness = evaluate_route(case, answer["route"])
                self.assertTrue(witness["feasible"], witness["errors"])
                for key in ("utility", "travel_minutes", "objective"):
                    self.assertEqual(optimum[key], answer[key])
                    self.assertEqual(witness[key], answer[key])
                self.assertEqual(optimum["candidates"], 16)

    def test_enumerates_all_ordered_subsets_and_keeps_ties(self):
        result = exhaustive_optimum(self.cases["H01"])
        routes = {tuple(row["route"]) for row in result["routes"]}
        self.assertEqual(len(routes), 16)
        self.assertIn((), routes)
        self.assertIn(("C", "B", "A"), routes)
        self.assertEqual(result["feasible_count"], 10)
        self.assertEqual(result["optimal_count"], 2)
        self.assertEqual(result["objective"], 875)

    def test_waiting_and_order_determine_deadline_feasibility(self):
        result = evaluate_route(self.cases["H06"], ["B", "A"])
        self.assertTrue(result["feasible"])
        self.assertEqual(result["stops"][1]["arrival_minutes"], 530)
        self.assertEqual(result["stops"][1]["start_minutes"], 540)
        self.assertEqual(result["return_minutes"], 580)
        self.assertEqual(result["objective"], 475)
        other = evaluate_route(self.cases["H06"], ["A", "B"])
        self.assertFalse(other["feasible"])
        self.assertIn("deadline", other["errors"])

    def test_asymmetric_return_leg_changes_objective(self):
        forward = evaluate_route(self.cases["H11"], ["A", "B"])
        reverse = evaluate_route(self.cases["H11"], ["B", "A"])
        self.assertTrue(forward["feasible"])
        self.assertEqual((forward["travel_minutes"], forward["objective"]), (100, 805))
        self.assertEqual((reverse["travel_minutes"], reverse["objective"]), (30, 875))

    def test_split_visit_and_fixed_show_keep_full_utility_with_one_ticket(self):
        case = self.cases["H01"]
        case["request"].update(visit_minutes=45, budget_vnd=40_000)
        a, b, _ = case["places"]
        a.update(ticket_vnd=40_000, ticket_group="pass",
                 windows=[["08:00", "08:25"], ["09:00", "11:00"]])
        b.pop("visit_minutes")
        b.pop("open")
        b.pop("close")
        b.update(ticket_group="pass", access_mode="fixed_start",
                 windows=[["08:30", "08:42"], ["10:00", "10:07"]])
        route = evaluate_route(case, ["A", "B"])
        self.assertTrue(route["feasible"], route["errors"])
        self.assertEqual([(s["arrival_minutes"], s["start_minutes"], s["end_minutes"], s["ticket_vnd"])
                          for s in route["stops"]], [(490, 540, 585, 40_000), (595, 600, 607, 0)])
        self.assertEqual((route["utility"], route["cost_vnd"]), (5, 40_000))
        self.assertEqual(evaluate_route(case, ["B"])["cost_vnd"], 40_000)
        self.assertEqual(exhaustive_optimum(case)["utility"], 5)

        case["travel_minutes"]["hotel"]["B"] = 30
        self.assertEqual(evaluate_route(case, ["B"])["stops"][0]["end_minutes"], 522)
        case["travel_minutes"]["hotel"]["B"] = 31
        self.assertEqual(evaluate_route(case, ["B"])["stops"][0]["start_minutes"], 600)
        case["travel_minutes"]["hotel"]["B"] = 121
        self.assertIn("fixed_start:B", evaluate_route(case, ["B"])["errors"])

    def test_records_budget_closing_deadline_and_cap_rejections(self):
        for case_id, route, error in [
            ("H02", ["A", "B"], "budget"),
            ("H07", ["A"], "closing:A"),
            ("H05", ["A", "B"], "deadline"),
            ("H09", ["A", "B"], "travel_limit"),
        ]:
            with self.subTest(case=case_id):
                result = evaluate_route(self.cases[case_id], route)
                self.assertFalse(result["feasible"])
                self.assertIn(error, result["errors"])

    def test_empty_is_optimal_only_when_no_nonempty_route_is_feasible(self):
        for case_id in ("H03", "H10"):
            with self.subTest(case=case_id):
                result = exhaustive_optimum(self.cases[case_id])
                self.assertEqual(result["route"], [])
                self.assertEqual(result["feasible_count"], 1)
                self.assertFalse(result["has_nonempty_feasible"])
                self.assertEqual(result["objective"], 0)
        self.assertTrue(exhaustive_optimum(self.cases["H01"])["has_nonempty_feasible"])

    def test_unknown_and_duplicate_places_are_not_valid_routes(self):
        for route in (["missing"], ["A", "A"]):
            with self.subTest(route=route):
                self.assertFalse(evaluate_route(self.cases["H01"], route)["feasible"])

    def test_zero_cap_allows_zero_travel_and_tags_are_sets(self):
        case = copy.deepcopy(self.cases["H10"])
        for row in case["travel_minutes"].values():
            for key in row:
                row[key] = 0
        case["request"]["interests"].append("culture")
        case["places"][0]["tags"].append("culture")
        result = exhaustive_optimum(case)
        self.assertEqual((result["utility"], result["travel_minutes"], result["objective"]),
                         (5, 0, 905))

    def test_rejects_invalid_data_instead_of_certifying_it(self):
        mutations = [
            lambda c: c["travel_minutes"]["A"].pop("hotel"),
            lambda c: c["travel_minutes"]["A"].update(hotel=-1),
            lambda c: c["request"].update(max_travel_minutes=True),
            lambda c: c["request"].update(end="24:00"),
            lambda c: c["places"][0].update(visit_minutes=0),
            lambda c: c["places"][0].update(id="hotel"),
            lambda c: c["places"][0].update(windows=[["08:00", "09:00"], ["08:45", "11:00"]]),
            lambda c: [p.update(ticket_group="pass") for p in c["places"]],
        ]
        for mutation in mutations:
            case = copy.deepcopy(self.cases["H01"])
            mutation(case)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                exhaustive_optimum(case)

    def test_empty_catalog_is_a_single_empty_candidate(self):
        case = copy.deepcopy(self.cases["H01"])
        case["places"] = []
        case["travel_minutes"] = {"hotel": {"hotel": 0}}
        result = exhaustive_optimum(case)
        self.assertEqual((result["candidates"], result["feasible_count"], result["objective"]),
                         (1, 1, 0))


if __name__ == "__main__":
    unittest.main()
