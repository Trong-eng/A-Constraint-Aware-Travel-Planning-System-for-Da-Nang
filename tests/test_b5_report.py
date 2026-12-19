import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.b5_metrics import make_trial, summarize
from evaluation.b5_report import _check_trial, _metric_overview, load_run
from evaluation.cp_sat.run import main as run_benchmark, run_one
from tests.saved_data import ROOT


FIXTURE = ROOT / "evaluation" / "fixtures" / "hand_cases.json"
SMOKE = ROOT / "outputs" / "b5-v1-baseline-smoke"


def hand_case():
    original = json.loads(FIXTURE.read_bytes())["cases"][0]
    return {
        **original, "group": "small", "split": "tuning", "n": len(original["places"]),
        "profile": "relaxed", "reward_mode": "common", "method": "osrm", "witness_route": ["A"],
    }


def all_summary(trials):
    return next(row for row in summarize(trials) if row["dimension"] == "all")


class B5MetricTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = hand_case()
        cls.valid, _ = run_one(cls.case, "baseline", 0, 1)
        if (cls.valid["status"], cls.valid["Z"]) != ("OPTIMAL", 875):
            raise AssertionError("Independent hand fixture H01 must give a proved Z of 875")

    def test_proof_and_relative_gap_match_hand_calculation(self):
        optimal = make_trial(self.case, self.valid)
        self.assertEqual((optimal["U"], optimal["T"], optimal["Z"]), (5, 30, 875))
        self.assertTrue(optimal["optimal"])
        self.assertEqual((optimal["gap_absolute"], optimal["gap_percent"]), (0, 0))

        row = copy.deepcopy(self.valid)
        row.update(status="FEASIBLE", exact_optimal=False, bound=1050, gap_absolute=175, gap_relative=0.2)
        row["plan"]["solver"].update(status="FEASIBLE", optimal=False, best_objective_bound=1050)
        feasible = make_trial(self.case, row)
        self.assertTrue(feasible["feasible"])
        self.assertFalse(feasible["optimal"])
        self.assertEqual((feasible["gap_absolute"], feasible["gap_percent"]), (175, 20))

    def test_unknown_observed_bound_and_failed_run_stay_in_the_denominators(self):
        unknown_row = {
            "case_id": self.case["id"], "config": "baseline", "seed": 0, "status": "UNKNOWN",
            "nonempty": False, "has_solution": False, "known_nonempty_feasible": True,
            "bound": 1050, "events": [{"kind": "bound", "bound": 1050, "time_seconds": 0.01}],
            "metrics": {"solve_seconds": 0.8, "total_seconds": 0.9},
        }
        unknown = make_trial(self.case, unknown_row)
        self.assertEqual(unknown["bound"], 1050)
        self.assertFalse(unknown["checked"])
        self.assertFalse(unknown["feasible"])
        self.assertFalse(unknown["optimal"])
        for field in ("U", "T", "Z", "gap_percent", "gap_absolute"):
            self.assertIsNone(unknown[field], field)
        failure = make_trial(self.case, {
            "case_id": self.case["id"], "config": "baseline", "seed": 0, "status": "ERROR",
            "error": "injected failure before solve", "known_nonempty_feasible": True, "metrics": {},
        })
        for field in ("solve_seconds", "total_seconds", "Z", "bound", "gap_absolute"):
            self.assertIsNone(failure[field], field)

        good = make_trial(self.case, self.valid)
        totals = all_summary([good, unknown, failure])
        self.assertEqual((totals["runs"], totals["known_count"], totals["feasible_count"]), (3, 3, 1))
        self.assertEqual(totals["feasibility_rate"], 1 / 3)
        self.assertEqual(totals["optimality_rate"], 1 / 3)
        self.assertEqual(totals["z_median"], 875)
        self.assertEqual((totals["gap_count"], totals["solve_count"], totals["latency_count"]), (1, 2, 2))
        self.assertEqual((totals["error_count"], totals["unchecked_count"]), (1, 2))

    def test_feasible_empty_route_keeps_the_measured_zero_without_counting_as_a_visit(self):
        row = copy.deepcopy(self.valid)
        row.update(status="FEASIBLE", nonempty=False, U=0, T=0, Z=0, bound=1050, exact_optimal=False,
                   trip_status="unknown", validation_scope="empty_route_only_status_normalized",
                   gap_absolute=1050, gap_relative=1050)
        row["plan"].update(stops=[], status="unknown", reason="No visits found before timeout",
                           return_time="08:00", total_cost_vnd=0, total_travel_minutes=0)
        row["plan"]["solver"].update(status="FEASIBLE", optimal=False, total_utility=0,
                                     objective_value=0, best_objective_bound=1050)
        trial = make_trial(self.case, row)
        self.assertTrue(trial["checked"])
        self.assertFalse(trial["feasible"])
        self.assertFalse(trial["optimal"])
        self.assertTrue(trial["quality_valid"])
        self.assertEqual((trial["U"], trial["T"], trial["Z"]), (0, 0, 0))
        self.assertEqual(trial["gap_absolute"], 1050)
        self.assertEqual(trial["gap_percent"], 105000)

    def test_violations_count_every_occurrence_and_metadata_has_separate_effect(self):
        row = {**self.valid, "validator_valid": False, "validation_errors": [
            "closing: late at A", "closing: late at B", "budget: ticket total exceeds budget",
        ]}
        bad = make_trial(self.case, row)
        self.assertTrue(bad["checked"])
        self.assertFalse(bad["feasible"])
        self.assertFalse(bad["quality_valid"])
        self.assertFalse(bad["optimal"])
        self.assertIsNone(bad["Z"])
        self.assertEqual(bad["violation_count"], 3)

        inconsistent = make_trial(self.case, {**self.valid, "metadata_errors": ["U/T/Z inconsistent"]})
        self.assertTrue(inconsistent["feasible"])
        self.assertFalse(inconsistent["optimal"])
        self.assertFalse(inconsistent["quality_valid"])
        self.assertIsNone(inconsistent["gap_percent"])
        totals = all_summary([bad, inconsistent])
        self.assertEqual((totals["violations"], totals["affected_count"], totals["quality_count"]), (3, 1, 0))
        self.assertIsNone(totals["z_median"])
        self.assertEqual(totals["violation_counts"]["closing"], 2)
        self.assertEqual(totals["violation_affected"]["closing"], 1)
        self.assertEqual(totals["violation_counts"]["budget"], 1)

    def test_tampered_score_is_detected_even_if_runner_lists_no_metadata_errors(self):
        # U=6, T=30, Z=1056 are internally consistent, but the returned route only earns U=5.
        row = {**self.valid, "U": 6, "Z": 1056, "bound": 1056, "metadata_errors": []}
        trial = make_trial(self.case, row)
        self.assertTrue(trial["feasible"])
        self.assertTrue(trial["metadata_errors"])
        self.assertFalse(trial["quality_valid"])
        self.assertIsNone(trial["gap_percent"])
        self.assertIsNone(trial["Z"])

    def test_p95_uses_nearest_rank_and_excludes_only_missing_latency(self):
        valid = make_trial(self.case, self.valid)
        trials = [{**valid, "solve_seconds": 0.5, "total_seconds": seconds} for seconds in range(1, 21)]
        trials.append({**valid, "solve_seconds": None, "total_seconds": None})
        totals = all_summary(trials)
        self.assertEqual((totals["runs"], totals["solve_count"], totals["latency_count"]), (21, 20, 20))
        self.assertEqual(totals["p95_total_seconds"], 19)
        self.assertEqual(totals["solve_median_seconds"], 0.5)

    def test_report_overview_shows_all_eight_measures_from_the_run(self):
        valid = make_trial(self.case, self.valid)
        trials = [{**valid, "group": group, "solve_seconds": seconds, "total_seconds": seconds + 0.1}
                  for group, seconds in (("small", 0.01), ("medium", 0.25), ("large", 10))]
        trials.append(make_trial({**self.case, "group": "large"}, {
            "status": "UNKNOWN", "seed": 0, "metrics": {"solve_seconds": 10, "total_seconds": 10.2},
        }))
        rows = {row["value"]: row for row in summarize(trials)}
        lines = [line for line in _metric_overview(rows) if line.startswith("| ") and line[2].isdigit()]
        self.assertEqual(len(lines), 8)
        for line, name, result in zip(lines, (
            "Feasibility Rate", "Constraint Violations", "Objective Value", "Optimality Gap",
            "Optimality Rate", "Solving Time", "P95 Latency", "Scalability",
        ), ("75%", "0 lỗi", "875", "0%", "75%", "5,125 giây", "10,2 giây", "100% → 100% → 50%")):
            self.assertIn(name, line)
            self.assertIn(result, line.split("|")[3])
        self.assertIn("0,01 → 0,25 → 10 giây", lines[-1])


class B5ProtocolTests(unittest.TestCase):
    def test_valid_archived_hand_fixture_is_rejected_as_official_b5_run(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "corpus.json"
            corpus.write_text(json.dumps({"cases": [hand_case()]}), encoding="utf-8")
            run = root / "run"
            self.assertEqual(run_benchmark(["--corpus", str(corpus), "--output-dir", str(run),
                                           "--time-limit", "10", "--archive"]), 0)
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                load_run(run)

    def test_per_trial_archive_must_match_rows_and_preserve_the_single_worker_protocol(self):
        case = hand_case()
        row, log = run_one(case, "baseline", 0, 10)
        row["trial_id"] = "001-H01-baseline-s0"
        with TemporaryDirectory() as directory:
            run_dir = Path(directory)
            trials = run_dir / "trials"
            trials.mkdir()
            record = trials / f"{row['trial_id']}.json"
            (trials / f"{row['trial_id']}.log").write_text(log, encoding="utf-8")
            record.write_text(json.dumps(row), encoding="utf-8")
            _check_trial(row, case, 1, run_dir)

            edited = {**row, "Z": row["Z"] + 1}
            with self.assertRaisesRegex(ValueError, "rows.json"):
                _check_trial(edited, case, 1, run_dir)
            two_workers = {**row, "parameters": row["parameters"].replace(
                "num_search_workers: 1", "num_search_workers: 2")}
            self.assertNotEqual(two_workers["parameters"], row["parameters"])
            record.write_text(json.dumps(two_workers), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "baseline"):
                _check_trial(two_workers, case, 1, run_dir)

    @unittest.skipUnless((SMOKE / "rows.json").is_file(), "optional B5 smoke archive unavailable")
    def test_smoke_rows_convert_individually_but_do_not_qualify_as_full_run(self):
        rows = json.loads((SMOKE / "rows.json").read_bytes())
        if len(rows) != 12:
            self.skipTest("optional smoke archive is incomplete")
        cases = {case["id"]: case for case in json.loads((SMOKE / "inputs.json").read_bytes())["cases"]}
        trials = [make_trial(cases[row["case_id"]], row) for row in rows]
        self.assertEqual(len({(t["group"], t["profile"]) for t in trials}), 12)
        counts = all_summary(trials)
        self.assertEqual((counts["runs"], counts["known_count"]), (12, 12))
        raw_hash = hashlib.sha256((SMOKE / "rows.json").read_bytes()).hexdigest()
        if raw_hash == "44a85aea2b81f29a2f0943a228012cd3d7a76d0dc66aa8226f7e433977e96e66":
            self.assertEqual((counts["feasible_count"], counts["optimal_count"], counts["unknown_count"]),
                             (11, 7, 1))
            self.assertEqual((counts["checked_count"], counts["gap_count"], counts["violations"]), (11, 11, 0))
            unresolved, = [trial for trial in trials if trial["status"] == "UNKNOWN"]
            self.assertEqual((unresolved["case_id"], unresolved["bound"]), ("B5-large-049", 30193))
            self.assertIsNone(unresolved["Z"])
            self.assertIsNone(unresolved["gap_absolute"])
            self.assertIsNone(unresolved["gap_percent"])
        with self.assertRaises(ValueError):
            load_run(SMOKE)


if __name__ == "__main__":
    unittest.main()
