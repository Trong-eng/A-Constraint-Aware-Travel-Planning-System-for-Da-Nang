"""Check aggregation and plotting of incomplete solves."""

import unittest

from evaluation.cp_sat.report import event_series, summarize


class ReportTests(unittest.TestCase):
    def test_bound_only_events_preserved_without_zero_incumbent(self):
        row = {'metrics': {'solve_seconds': .5}, 'events': [
            {'kind': 'bound', 'time_seconds': .1, 'bound': 100},
            {'kind': 'solution', 'time_seconds': .2, 'Z': 50, 'bound': 90, 'U': 1, 'T': 5},
            {'kind': 'bound', 'time_seconds': .3, 'bound': 70},
            {'kind': 'final', 'time_seconds': .5, 'Z': 50, 'bound': 70, 'U': 1, 'T': 5},
        ]}
        x, y = event_series(row, 'Z')
        self.assertEqual(x, [.2, .5])
        self.assertEqual(y, [50, 50])
        x, y = event_series(row, 'bound')
        self.assertEqual(x, [.1, .2, .3, .5])
        self.assertEqual(y, [100, 90, 70, 70])
        x, y = event_series(row, 'gap_absolute')
        self.assertEqual(x, [.2, .3, .5])
        self.assertEqual(y, [40, 20, 20])

    def test_summary_counts_failures_and_excludes_empty_only_from_first_visit(self):
        rows = [
            {'config': 'baseline', 'status': 'OPTIMAL', 'exact_optimal': True,
             'validator_valid': True, 'nonempty': True, 'known_nonempty_feasible': True,
             'first_nonempty_seconds': .2, 'first_nonempty_total_seconds': .3,
             'gap_absolute': 0, 'metrics': {'total_seconds': 1}},
            {'config': 'baseline', 'status': 'UNKNOWN', 'exact_optimal': False,
             'validator_valid': None, 'nonempty': False, 'known_nonempty_feasible': True,
             'first_nonempty_seconds': None, 'gap_absolute': None,
             'metrics': {'total_seconds': 3}},
            {'config': 'baseline', 'status': 'OPTIMAL', 'exact_optimal': True,
             'validator_valid': True, 'nonempty': False, 'known_nonempty_feasible': False,
             'first_nonempty_seconds': None, 'gap_absolute': 0,
             'metrics': {'total_seconds': 2}},
            {'config': 'baseline', 'status': 'ERROR', 'error': 'boom',
             'known_nonempty_feasible': True, 'metrics': {'total_seconds': 4}},
        ]
        summary = summarize(rows)[0]
        self.assertEqual(summary['runs'], 4)
        self.assertEqual(summary['unknown'], 1)
        self.assertEqual(summary['errors'], 1)
        self.assertEqual(summary['exact_optimal'], 2)
        self.assertEqual(summary['first_nonempty_successes'], 1)
        self.assertEqual(summary['known_nonempty_runs'], 3)
        self.assertEqual(summary['total_seconds_median'], 2.5)
        self.assertEqual(summary['gap_observations'], 2)
        self.assertNotIn('Z_mean', summary)

    def test_stale_worker_events_do_not_replace_better_incumbent_or_bound(self):
        row = {'metrics': {'solve_seconds': .6}, 'events': [
            {'kind': 'solution', 'time_seconds': .1, 'Z': 50, 'bound': 100, 'U': 1, 'T': 5},
            {'kind': 'solution', 'time_seconds': .2, 'Z': 70, 'bound': 90, 'U': 2, 'T': 10},
            {'kind': 'bound', 'time_seconds': .3, 'bound': 80},
            {'kind': 'solution', 'time_seconds': .4, 'Z': 60, 'bound': 95, 'U': 1, 'T': 2},
            {'kind': 'final', 'time_seconds': .6, 'Z': 70, 'bound': 80, 'U': 2, 'T': 10},
        ]}
        self.assertEqual(event_series(row, 'Z')[1], [50, 70, 70, 70])
        self.assertEqual(event_series(row, 'bound')[1], [100, 90, 80, 80, 80])
        self.assertEqual(event_series(row, 'U')[1], [1, 2, 2, 2])
        self.assertEqual(event_series(row, 'T')[1], [5, 10, 10, 10])
        self.assertEqual(event_series(row, 'gap_absolute')[1], [50, 20, 10, 10, 10])

    def test_summary_surfaces_validation_metadata_and_oracle_failures(self):
        rows = [
            {'config': 'baseline', 'status': 'OPTIMAL', 'validation_errors': ['duration']},
            {'config': 'baseline', 'status': 'OPTIMAL', 'metadata_errors': ['U mismatch']},
            {'config': 'baseline', 'status': 'OPTIMAL',
             'oracle_assessment': {'conclusion': 'optimality_mismatch'}},
            {'config': 'baseline', 'status': 'FEASIBLE',
             'oracle_assessment': {'conclusion': 'suboptimal_feasible'}},
        ]
        self.assertEqual(summarize(rows)[0]['errors'], 3)


if __name__ == '__main__':
    unittest.main()
