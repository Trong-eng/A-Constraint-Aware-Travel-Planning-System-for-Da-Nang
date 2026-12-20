import copy
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from evaluation.b5_comparison import _outcome, _score_changes, method_summary, pair_trials, write_comparison
from evaluation.b5_greedy import _checked_trial, run_one as run_greedy
from evaluation.b5_metrics import make_trial, summarize
from evaluation.b5_report import _check_trial, load_run
from evaluation.cp_sat.run import run_one
from tests.saved_data import ROOT
from tests.test_b5_report import hand_case


class ComparisonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        case = cls.case = hand_case()
        cls.raw, cls.log = run_one(case, "hint", 0, 10)
        cls.hint = make_trial(case, cls.raw)
        cls.hint.update(initial_route=cls.raw["hint"]["route"], hint_seconds=cls.raw["metrics"]["hint_seconds"])
        cls.baseline = make_trial(case, run_one(case, "baseline", 0, 10)[0])
        cls.greedy = _checked_trial(case, run_greedy(case))

    def test_hint_is_required_and_must_match_its_route(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            record = root / "trials"
            record.mkdir()
            trial_id = "001-H01-hint-s0"
            row = dict(self.raw, trial_id=trial_id)
            (record / f"{trial_id}.log").write_text(self.log)
            (record / f"{trial_id}.json").write_text(json.dumps(row))
            _check_trial(row, self.case, 1, root, config="hint")
            with self.assertRaises(ValueError):
                _check_trial(row, self.case, 1, root)
            for bad_hint in (None, dict(row["hint"], valid=False), dict(row["hint"], objective=0),
                             dict(row["hint"], route=["wrong"])):
                bad = dict(row, hint=bad_hint)
                (record / f"{trial_id}.json").write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, "Greedy"):
                    _check_trial(bad, self.case, 1, root, config="hint")

    def test_greedy_has_no_native_proof_statistics(self):
        self.assertEqual(self.hint["method"], "cp-sat-hint")
        self.assertEqual(self.baseline["method"], "cp-sat-baseline")
        totals = method_summary({"greedy": [self.greedy]})[0]
        self.assertEqual(totals["feasibility_rate"], 1)
        for key in ("optimality_rate", "optimal_count", "gap_percent_median"):
            self.assertIsNone(totals[key])
        pair, = pair_trials([self.baseline], [self.hint], [self.greedy])
        self.assertEqual((pair["certified_Z"], pair["hint_vs_baseline"], pair["delta_Z"]), (870, "equal", 0))

    def test_unknown_is_not_scored_as_zero_or_replaced_with_greedy(self):
        unknown = make_trial(self.case, {"status": "UNKNOWN", "seed": 0, "metrics": {"total_seconds": 10}})
        pair, = pair_trials([unknown], [self.hint], [self.greedy])
        self.assertEqual(pair["hint_vs_baseline"], "gained")
        for key in ("delta_U", "delta_T", "delta_Z"):
            self.assertIsNone(pair[key])
        missing = dict(unknown, initial_route=self.greedy["route"], hint_seconds=0.01)
        pair, = pair_trials([self.baseline], [missing], [self.greedy])
        self.assertEqual((pair["hint_vs_baseline"], pair["hint_vs_greedy"]), ("lost", "lost"))
        self.assertIsNone(pair["hint_Z"])
        self.assertEqual(_outcome(unknown, missing), "neither")

    def test_pairs_reject_different_requests_hints_or_impossible_scores(self):
        for key, value in (("case_id", "other"), ("seed", 2), ("initial_route", []), ("bound", 800)):
            bad = copy.deepcopy(self.hint)
            bad[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                pair_trials([self.baseline], [bad], [self.greedy])
        with self.assertRaises(ValueError):
            pair_trials([self.baseline] * 2, [self.hint] * 2, [self.greedy] * 2)
        with self.assertRaises(ValueError):
            pair_trials([self.baseline], [], [self.greedy])

    def test_quality_comparison_is_within_one_request(self):
        lower = dict(self.baseline, Z=800)
        self.assertEqual(_outcome(lower, self.hint), "higher")
        self.assertEqual(_outcome(self.hint, lower), "lower")
        with self.assertRaises(ValueError):
            _outcome(lower, dict(self.hint, quality_valid=False))

    def test_travel_only_breaks_ties_in_reward(self):
        changes = _score_changes([
            {"delta_Z": None}, {"delta_Z": 300, "delta_U": 1, "delta_T": 61},
            {"delta_Z": 1, "delta_U": 0, "delta_T": -1},
            {"delta_Z": -1, "delta_U": 0, "delta_T": 1},
        ])
        self.assertIn("1 ca nhờ có thêm điểm thưởng và 1 ca nhờ bớt phút", changes)
        self.assertIn("0 ca do ít điểm thưởng hơn và 1 ca do đi đường lâu hơn", changes)


ARCHIVES = [ROOT / "outputs" / f"b5-v1-{method}-full" for method in ("baseline", "hint", "greedy")]


@unittest.skipUnless(all((p / "rows.json").exists() for p in ARCHIVES), "optional B5 archives unavailable")
class FullComparisonTests(unittest.TestCase):
    def test_report_replays_900_measurements_and_preserves_the_baseline(self):
        baseline, hint, greedy = ARCHIVES
        with self.assertRaises(ValueError):
            load_run(hint)
        with self.assertRaises(ValueError):
            load_run(baseline, config="hint")
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "report"
            published = write_comparison(baseline, hint, greedy, out)
            with self.assertRaises(ValueError):
                write_comparison(baseline, hint, greedy, out)
            def read(path):
                with path.open(encoding="utf-8") as stream:
                    return list(csv.DictReader(stream))

            pairs = read(out / "paired.csv")
            results = read(out / "trials.csv")
            summaries = read(out / "summary.csv")
            self.assertEqual((len(pairs), len(results), len(summaries)), (300, 900, 30))
            self.assertEqual(len({(r["case_id"], r["method"]) for r in results}), 900)
            self.assertTrue(all(not r["optimal"] and not r["gap_percent"]
                                for r in results if r["method"] == "greedy"))
            self.assertTrue(all(bool(r["delta_Z"]) == (r["baseline_feasible"] == r["hint_feasible"] == "True")
                                for r in pairs))
            self.assertEqual([{k: v for k, v in row.items() if k != "method"}
                              for row in published if row["method"] == "baseline"], summarize(load_run(baseline)[0]))
            report = (out / "report.md").read_text(encoding="utf-8")
            self.assertTrue(all(f"| {i} | " in report for i in range(1, 9)))
            self.assertEqual(len(list(out.glob("*.png"))), 2)


if __name__ == "__main__":
    unittest.main()
