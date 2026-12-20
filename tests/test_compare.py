from dataclasses import replace
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from travel_planner.models import Place, SolverInfo, Stop, TripPlan, TripRequest
from travel_planner.solver import SolverError, plan_trip
from evaluation.compare import assess_plan, run_comparison
from evaluation.oracle import exhaustive_optimum
from tests.test_oracle import FIXTURES, cases_by_id


CASES_PATH = FIXTURES / "hand_cases.json"
EXPECTED_PATH = FIXTURES / "hand_expected.json"
ROOT = Path(__file__).resolve().parents[1]


def solve_case(case):
    return plan_trip(TripRequest.from_dict(case["request"]),
                     [Place.from_dict(p) for p in case["places"]], case["travel_minutes"])


def only_b(status="FEASIBLE"):
    return TripPlan("ok", (Stop("B", "Địa điểm B", 490, 490, 520, 40000),),
                    530, 40000, 20,
                    solver=SolverInfo(status, 2, 340, 180, 0.0, 870.0))


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.case = cases_by_id()["H01"]
        self.optimum = exhaustive_optimum(self.case)

    def test_real_twelve_cases_match_hand_oracle_and_solver(self):
        result = run_comparison(CASES_PATH, EXPECTED_PATH)
        self.assertEqual(result["summary"]["cases"], 12)
        self.assertEqual(result["summary"]["hand_matches"], 12)
        self.assertEqual(result["summary"]["optimality_confirmed"], 12)
        self.assertTrue(result["summary"]["complete"])
        for row in result["cases"]:
            with self.subTest(case=row["id"]):
                self.assertEqual(row["assessment"]["delta"], 0)
                self.assertTrue(row["assessment"]["validator_valid"])
                self.assertEqual(row["oracle"]["candidates"], 16)
        self.assertIn("source_sha256", result["metadata"])
        self.assertIn("inputs_sha256", result["metadata"])

    def test_feasible_suboptimal_is_distinguished_from_optimality_mismatch(self):
        plan = only_b()
        # Names are presentation data, so use the fixture's actual name.
        plan = replace(plan, stops=(replace(plan.stops[0], name=self.case["places"][1]["name"]),))
        result = assess_plan(self.case, self.optimum, plan)
        self.assertTrue(result["validator_valid"])
        self.assertEqual(result["delta"], 530)
        self.assertEqual(result["conclusion"], "suboptimal_feasible")
        self.assertFalse(result["optimality_confirmed"])
        result = assess_plan(self.case, self.optimum,
                             replace(plan, solver=replace(plan.solver, status="OPTIMAL")))
        self.assertEqual(result["conclusion"], "optimality_mismatch")

    def test_feasible_equal_to_oracle_is_independently_confirmed(self):
        plan = solve_case(self.case)
        result = assess_plan(self.case, self.optimum,
                             replace(plan, solver=replace(plan.solver, status="FEASIBLE")))
        self.assertTrue(result["optimality_confirmed"])
        self.assertEqual(result["conclusion"], "optimal_match")

    def test_forged_objective_metadata_cannot_receive_clean_confirmation(self):
        plan = solve_case(self.case)
        forged = replace(plan, solver=replace(plan.solver, objective_value=871))
        result = assess_plan(self.case, self.optimum, forged)
        self.assertEqual(result["recomputed"]["objective"], 870)
        self.assertEqual(result["conclusion"], "metadata_error")
        self.assertTrue(result["metadata_errors"])
        self.assertFalse(result["optimality_confirmed"])

    def test_forged_utility_and_weight_are_detected(self):
        plan = solve_case(self.case)
        for field, value in (("total_utility", 999), ("utility_weight", 1)):
            with self.subTest(field=field):
                forged = replace(plan, solver=replace(plan.solver, **{field: value}))
                self.assertEqual(assess_plan(self.case, self.optimum, forged)["conclusion"],
                                 "metadata_error")

    def test_invalid_timetable_is_not_certified_even_if_objective_matches(self):
        plan = solve_case(self.case)
        forged = replace(plan, return_minutes=plan.return_minutes + 1)
        result = assess_plan(self.case, self.optimum, forged)
        self.assertFalse(result["validator_valid"])
        self.assertEqual(result["conclusion"], "invalid_plan")
        self.assertFalse(result["optimality_confirmed"])

    def test_extra_waiting_is_caught_even_when_production_validator_accepts_it(self):
        plan = solve_case(self.case)
        delayed = tuple(replace(stop,
                                arrival_minutes=stop.arrival_minutes + (1 if i else 0),
                                start_minutes=stop.start_minutes + 1,
                                end_minutes=stop.end_minutes + 1)
                        for i, stop in enumerate(plan.stops))
        result = assess_plan(self.case, self.optimum,
                             replace(plan, stops=delayed, return_minutes=plan.return_minutes + 1))
        self.assertTrue(result["validator_valid"])
        self.assertEqual(result["conclusion"], "schedule_error")
        self.assertTrue(result["schedule_errors"])
        self.assertFalse(result["optimality_confirmed"])

    def test_unknown_is_not_an_empty_optimum(self):
        plan = TripPlan("unknown", (), 480, 0, 0, "Chưa có nghiệm",
                        SolverInfo("UNKNOWN", None, None, 180, 0.0))
        result = assess_plan(self.case, self.optimum, plan)
        self.assertEqual(result["conclusion"], "no_solution")
        self.assertIsNone(result["validator_valid"])
        self.assertIsNone(result["delta"])
        self.assertFalse(result["optimality_confirmed"])

    def test_feasible_empty_remains_unresolved(self):
        plan = TripPlan("unknown", (), 480, 0, 0, "Mới tìm thấy lịch rỗng",
                        SolverInfo("FEASIBLE", 0, 0, 180, 0.0, 870.0))
        result = assess_plan(self.case, self.optimum, plan)
        self.assertEqual(result["conclusion"], "unresolved_empty")
        self.assertIsNone(result["validator_valid"])
        self.assertFalse(result["optimality_confirmed"])

    def test_false_no_plan_claim_is_detected_by_oracle(self):
        plan = TripPlan("no_feasible_plan", (), 480, 0, 0, "Claimed empty optimum",
                        SolverInfo("OPTIMAL", 0, 0, 180, 0.0, 0.0))
        result = assess_plan(self.case, self.optimum, plan)
        self.assertTrue(result["validator_valid"])
        self.assertEqual(result["conclusion"], "no_plan_claim_contradicted")
        self.assertFalse(result["optimality_confirmed"])

    def test_real_empty_optimum_is_certified(self):
        case = cases_by_id()["H03"]
        result = assess_plan(case, exhaustive_optimum(case), solve_case(case))
        self.assertTrue(result["optimality_confirmed"])
        self.assertEqual(result["recomputed"]["objective"], 0)

    def test_tied_route_need_not_match_oracle_witness(self):
        names = {p["id"]: p["name"] for p in self.case["places"]}
        plan = TripPlan("ok", (
            Stop("B", names["B"], 490, 490, 520, 40000),
            Stop("A", names["A"], 530, 530, 560, 60000)),
            570, 100000, 30, solver=SolverInfo("OPTIMAL", 5, 870, 180, 0.0, 870.0))
        self.assertTrue(assess_plan(self.case, self.optimum, plan)["optimality_confirmed"])

    def test_hand_mismatch_blocks_all_solver_comparisons(self):
        expected = json.loads(EXPECTED_PATH.read_text())
        expected["cases"][0]["objective"] = 871
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wrong.json"
            path.write_text(json.dumps(expected))
            with patch("evaluation.compare.plan_trip", side_effect=AssertionError("Must not solve")):
                result = run_comparison(CASES_PATH, path)
        self.assertFalse(result["summary"]["complete"])
        self.assertEqual(result["summary"]["hand_matches"], 11)
        self.assertEqual(result["summary"]["solver_attempts"], 0)
        self.assertEqual(result["summary"]["cases"], 12)
        self.assertTrue(all(row["assessment"] is None for row in result["cases"]))

    def test_missing_duplicate_or_empty_corpus_is_not_a_success(self):
        original = json.loads(CASES_PATH.read_text())
        for cases in ([], original["cases"][:-1], original["cases"] + [original["cases"][0]]):
            with self.subTest(count=len(cases)), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "cases.json"
                path.write_text(json.dumps({"schema_version": 1, "cases": cases}))
                with self.assertRaises(ValueError):
                    run_comparison(path, EXPECTED_PATH)

    def test_solver_errors_remain_in_denominator(self):
        with patch("evaluation.compare.plan_trip", side_effect=SolverError("Injected failure")):
            result = run_comparison(CASES_PATH, EXPECTED_PATH)
        self.assertEqual(result["summary"]["cases"], 12)
        self.assertEqual(result["summary"]["solver_attempts"], 12)
        self.assertEqual(result["summary"]["optimality_confirmed"], 0)
        self.assertFalse(result["summary"]["complete"])
        self.assertTrue(all(row["assessment"]["conclusion"] == "solver_error"
                            for row in result["cases"]))

    def test_cli_writes_actual_json_and_readable_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([sys.executable, "-m", "evaluation.compare", "--output-dir", tmp],
                                  cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads((Path(tmp) / "results.json").read_text())
            self.assertEqual(result["summary"]["optimality_confirmed"], 12)
            report = (Path(tmp) / "report.md").read_text()
            self.assertIn("H01", report)
            self.assertIn("H12", report)
            self.assertIn("870", report)

    def test_cli_hand_mismatch_exits_nonzero_and_saves_evidence(self):
        expected = json.loads(EXPECTED_PATH.read_text())
        expected["cases"][0]["objective"] = 871
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "expected.json"
            path.write_text(json.dumps(expected))
            output = Path(tmp) / "output"
            proc = subprocess.run([sys.executable, "-m", "evaluation.compare",
                                   "--expected", str(path), "--output-dir", str(output)],
                                  cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            result = json.loads((output / "results.json").read_text())
            self.assertFalse(result["summary"]["complete"])


if __name__ == "__main__":
    unittest.main()
