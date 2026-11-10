from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import main
from models import SolverInfo, TripPlan
from planner import SolverError
from tests.test_solver import exhaustive_best


ROOT = Path(__file__).resolve().parents[1]


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, str(ROOT / "main.py"), *args],
                              text=True, capture_output=True, cwd=cwd, timeout=10)

    def test_default_json_matches_exhaustive_optimum_for_current_data(self):
        result = self.run_cli("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        request, places, matrix = main.load_inputs(ROOT / "data")
        self.assertEqual((output["solver"]["total_utility"], -output["total_travel_minutes"]),
                         exhaustive_best(request, places, matrix))
        self.assertEqual(output["solver"]["status"], "OPTIMAL")
        self.assertEqual(output["validation"], {"valid": True, "errors": []})

    def test_json_demo_with_explicit_budget_has_expected_totals(self):
        with tempfile.TemporaryDirectory() as directory:
            target = self.copy_data(directory, budget_vnd=300000)
            result = self.run_cli("--data-dir", str(target), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(len(output["stops"]), 6)
        self.assertEqual(output["total_cost_vnd"], 250000)
        self.assertEqual(output["total_travel_minutes"], 60)
        self.assertEqual(output["validation"], {"valid": True, "errors": []})

    def test_default_data_can_be_found_from_another_working_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli("--json", cwd=directory)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "ok")

    def test_human_output_shows_route_cost_and_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            target = self.copy_data(directory, budget_vnd=300000)
            result = self.run_cli("--data-dir", str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("08:00", result.stdout)
        self.assertIn("Quay về", result.stdout)
        self.assertIn("250,000", result.stdout)
        self.assertIn("Di chuyển", result.stdout)
        self.assertIn("hợp lệ", result.stdout)
        self.assertIn("OR-Tools CP-SAT", result.stdout)
        self.assertIn("OPTIMAL", result.stdout)
        self.assertIn("12", result.stdout)

    def test_time_limit_option_runs_solver_and_rejects_invalid_limits(self):
        result = self.run_cli("--time-limit", "1", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "ok")
        for limit in ("0", "-1", "inf", "nan"):
            with self.subTest(limit=limit):
                result = self.run_cli("--time-limit", limit, "--json")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(json.loads(result.stderr)["status"], "input_error")

    def test_unknown_result_is_not_certified_as_valid_or_infeasible(self):
        info = SolverInfo("UNKNOWN", None, None, 541, 0.001)
        unknown = TripPlan("unknown", (), 480, 0, 0, "Chưa tìm được nghiệm.", info)
        output = io.StringIO()
        with patch("main.plan_trip", return_value=unknown), redirect_stdout(output):
            code = main.main(["--json"])
        self.assertEqual(code, 3)
        response = json.loads(output.getvalue())
        self.assertEqual(response["status"], "unknown")
        self.assertIsNone(response["validation"]["valid"])

    def test_human_output_does_not_claim_feasible_solution_is_optimal(self):
        request, places, matrix = main.load_inputs(ROOT / "data")
        plan = main.plan_trip(request, places, matrix)
        feasible = replace(plan, solver=replace(plan.solver, status="FEASIBLE"))
        output = io.StringIO()
        with patch("main.plan_trip", return_value=feasible), redirect_stdout(output):
            code = main.main([])
        self.assertEqual(code, 0)
        self.assertIn("FEASIBLE", output.getvalue())
        self.assertIn("chưa chứng minh tối ưu", output.getvalue())

    def test_solver_error_is_reported_distinctly_from_invalid_user_input(self):
        errors = io.StringIO()
        with patch("main.plan_trip", side_effect=SolverError("MODEL_INVALID")), redirect_stderr(errors):
            code = main.main(["--json"])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(errors.getvalue())["status"], "solver_error")

    def copy_data(self, directory, *, budget_vnd=None):
        target = Path(directory) / "data"
        shutil.copytree(ROOT / "data", target)
        if budget_vnd is not None:
            request_path = target / "request.json"
            request = json.loads(request_path.read_text())
            request["budget_vnd"] = budget_vnd
            request_path.write_text(json.dumps(request))
        return target

    def test_valid_but_impossible_request_returns_empty_plan_not_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            target = self.copy_data(directory)
            request = json.loads((target / "request.json").read_text())
            request.update(start="00:00", end="00:01")
            (target / "request.json").write_text(json.dumps(request))
            result = self.run_cli("--data-dir", str(target), "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual(output["status"], "no_feasible_plan")
        self.assertEqual(output["stops"], [])
        self.assertTrue(output["reason"])
        self.assertEqual(output["return_time"], "00:00")
        self.assertTrue(output["validation"]["valid"])

    def test_bad_data_reports_clean_error_and_nonzero_exit(self):
        cases = [
            ("request.json", b"{"),
            ("request.json", b"[]"),
            ("request.json", b"\xff"),
            ("places.json", b"{}"),
            ("travel_minutes.json", b"{}"),
        ]
        for filename, contents in cases:
            with self.subTest(filename=filename, contents=contents), tempfile.TemporaryDirectory() as directory:
                target = self.copy_data(directory)
                (target / filename).write_bytes(contents)
                result = self.run_cli("--data-dir", str(target), "--json")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertEqual(json.loads(result.stderr)["status"], "input_error")
                self.assertNotIn("Traceback", result.stderr)

    def test_missing_data_directory_reports_input_error(self):
        with tempfile.TemporaryDirectory() as directory:
            result = self.run_cli("--data-dir", str(Path(directory) / "missing"), "--json")
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stderr)["status"], "input_error")


if __name__ == "__main__":
    unittest.main()
