import json
from pathlib import Path
import unittest
from unittest.mock import patch
import tempfile
import os
import subprocess
import sys

from evaluation.cp_sat.run import outcome_metrics, run_one, Trace, main
from evaluation.cp_sat.report import summarize


CASES = Path(__file__).resolve().parents[1] / "evaluation" / "fixtures" / "hand_cases.json"


class MeasurementTests(unittest.TestCase):
    def test_failed_witnessed_case_stays_in_success_denominator(self):
        case = json.loads(CASES.read_text())['cases'][0]
        case = dict(case, split='b4', witness_route=['A', 'B'])
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory) / 'corpus.json'
            corpus.write_text(json.dumps({'cases': [case]}))
            output = Path(directory) / 'run'
            with patch('evaluation.cp_sat.run.run_one', side_effect=RuntimeError('injected failure')):
                code = main(['--corpus', str(corpus), '--output-dir', str(output)])
            self.assertEqual({path.name for path in output.iterdir()}, {'rows.json', 'inputs.json', 'manifest.json'})
            rows = json.loads((output / 'rows.json').read_text())
        self.assertEqual(code, 1)
        result = summarize(rows)[0]
        self.assertEqual(result['runs'], 1)
        self.assertEqual(result['errors'], 1)
        self.assertEqual(result['known_nonempty_runs'], 1)
        self.assertEqual(result['first_nonempty_successes'], 0)
        self.assertGreaterEqual(rows[0]['metrics']['total_seconds'], 0)
        self.assertEqual(rows[0]['time_limit_seconds'], 2)

    def test_source_bundle_replays_hint_and_oracle_from_saved_inputs(self):
        case = json.loads(CASES.read_text())["cases"][0]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            corpus = root / "corpus.json"
            corpus.write_text(json.dumps({"cases": [dict(case, split="b4-oracle")]}))
            output = root / "run"
            self.assertEqual(main(["--corpus", str(corpus), "--output-dir", str(output),
                                   "--configs", "hint", "--oracle", "--archive"]), 0)
            archived_row, = json.loads((output / "rows.json").read_text())
            trial_id = archived_row["trial_id"]
            self.assertEqual(json.loads((output / "trials" / f"{trial_id}.json").read_text()), archived_row)
            self.assertIn("Starting CP-SAT solver", (output / "trials" / f"{trial_id}.log").read_text())
            self.assertTrue((output / "environment.txt").is_file())
            replay = root / "replay"
            subprocess.run(
                [sys.executable, "-m", "evaluation.cp_sat.run", "--corpus", str(output / "inputs.json"),
                 "--output-dir", str(replay), "--configs", "hint", "--split", "b4-oracle", "--oracle"],
                cwd=output / "sources", env={**os.environ, "PYTHONPATH": ""}, check=True,
                stdout=subprocess.PIPE, text=True,
            )
            row, = json.loads((replay / "rows.json").read_text())
            self.assertTrue(row["hint"]["valid"])
            self.assertEqual(row["oracle_assessment"]["conclusion"], "optimal_match")
            self.assertEqual((row["U"], row["T"], row["Z"]), (5, 30, 875))

    def test_unknown_default_zero_is_not_a_bound_or_solution(self):
        m = outcome_metrics('UNKNOWN', None, None, None, 0, [])
        for key in ('U', 'T', 'Z', 'bound', 'gap_absolute', 'gap_relative'):
            self.assertIsNone(m[key])
        self.assertFalse(m['exact_optimal'])

    def test_bound_only_updates_are_preserved_before_and_after_solution(self):
        trace = Trace()
        trace.start()
        trace.bound(100)
        trace.solution(2, 10, 90, 100)
        trace.bound(95)
        self.assertEqual([e['kind'] for e in trace.events], ['bound', 'solution', 'bound'])
        self.assertNotIn('Z', trace.events[0])
        m = outcome_metrics('FEASIBLE', 2, 10, 90, 95, [100, 95])
        self.assertEqual(m['gap_absolute'], 5)
        self.assertAlmostEqual(m['gap_relative'], 5 / 90)
        self.assertFalse(m['exact_optimal'])

    def test_empty_feasible_is_not_proof(self):
        m = outcome_metrics('FEASIBLE', 0, 0, 0, 10, [10])
        self.assertFalse(m['exact_optimal'])
        self.assertEqual(m['gap_absolute'], 10)

    def test_unknown_can_keep_an_observed_upper_bound(self):
        m = outcome_metrics('UNKNOWN', None, None, None, 0, [200, 180])
        self.assertEqual(m['bound'], 180)
        self.assertIsNone(m['gap_absolute'])

    def test_baseline_h01_and_tiny_limit(self):
        cases = json.loads(CASES.read_text())['cases']
        case = next(c for c in cases if c['id'] == 'H01')
        row, log = run_one(case, 'baseline', 0, 2)
        self.assertEqual((row['U'], row['T'], row['Z']), (5, 30, 875))
        self.assertTrue(row['validator_valid'])
        self.assertTrue(row['exact_optimal'])
        self.assertTrue(row['first_nonempty_total_seconds'] >= row['first_nonempty_seconds'])
        self.assertIn('Starting CP-SAT solver v9.15', log)
        self.assertIn('\nStarting search at', log)
        row, _ = run_one(case, 'baseline', 0, 1e-9)
        self.assertEqual(row['status'], 'UNKNOWN')
        self.assertIsNone(row['Z'])
        self.assertIsNone(row['validator_valid'])
        self.assertIsNone(row['proof_seconds'])


if __name__ == '__main__':
    unittest.main()
