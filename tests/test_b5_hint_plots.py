"""Pairing checks for the B5 baseline versus hint comparison figures."""

import unittest

from evaluation.b5_hint_plots import _paired_scores


class HintPlotTests(unittest.TestCase):
    def test_scores_compare_only_valid_nonempty_pairs_by_size(self):
        trial = dict(seed=0, feasible=True, quality_valid=True, Z=10)
        baseline = [dict(trial, case_id=str(i), group=group)
                    for i, group in enumerate(("small", "medium", "large", "large", "large", "large"))]
        hint = [dict(t) for t in baseline]
        hint[0]["Z"] = 11
        hint[2]["Z"] = 9
        hint[3].update(feasible=False, Z=0)
        baseline[4]["quality_valid"] = False
        hint[5]["Z"] = None
        self.assertEqual(_paired_scores(baseline, hint), [[1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 1]])

    def test_no_shared_solution_has_no_wins_ties_or_losses(self):
        trial = dict(case_id="a", seed=0, group="large", feasible=False, quality_valid=False, Z=None)
        self.assertEqual(_paired_scores([trial], [trial]), [[0, 0, 0]] * 4)

    def test_rejects_different_requests_or_seeds(self):
        trial = dict(case_id="a", seed=0, group="small")
        for other in ([], [dict(trial, case_id="b")], [dict(trial, seed=1)]):
            with self.assertRaises(ValueError):
                _paired_scores([trial], other)
