import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from main import load_inputs
from models import SolverInfo, TripPlan
from validator import validate_plan

import benchmark
from tests.helpers import make_matrix, make_place, make_request


ROOT = Path(__file__).resolve().parents[1]


class BenchmarkTests(unittest.TestCase):
    def test_corpus_is_reproducible_and_has_fifty_distinct_known_feasible_instances(self):
        first = benchmark.generate_instances()
        self.assertEqual(first, benchmark.generate_instances())
        self.assertEqual(len(first), 50)
        self.assertEqual(len({case['id'] for case in first}), 50)
        self.assertEqual({n: sum(case['size'] == n for case in first)
                          for n in (4, 6, 8, 16, 32)}, dict.fromkeys((4, 6, 8, 16, 32), 10))
        for case in first:
            request, places, matrix = benchmark.decode_instance(case)
            witness = benchmark.plan_for_route(request, places, matrix, case['witness'])
            self.assertTrue(case['known_feasible'])
            self.assertTrue(witness.stops)
            self.assertEqual(validate_plan(request, places, matrix, witness), [])

    def test_oracle_matches_hand_checked_stage1_example(self):
        request, places, matrix = load_inputs(ROOT / 'docs/examples/stage1')
        best = benchmark.exhaustive_optimum(request, places, matrix)
        self.assertEqual((best['utility'], best['travel_minutes'], best['objective_value']),
                         (7, 60, 1627))
        self.assertEqual(best['route'], ['A', 'D', 'C'])

    def test_oracle_reports_empty_when_nonempty_route_is_impossible(self):
        case = benchmark.generate_instances(sizes=(4,), cases_per_size=1)[0]
        case['request']['end'] = '08:01'
        request, places, matrix = benchmark.decode_instance(case)
        best = benchmark.exhaustive_optimum(request, places, matrix)
        self.assertEqual((best['utility'], best['travel_minutes'], best['route']), (0, 0, []))

    def test_oracle_travel_cap_counts_return_and_excludes_waiting_and_visits(self):
        places = [make_place('a', open='09:00', visit_minutes=60)]
        matrix = make_matrix('a', minutes=10)
        for cap, expected in [(None, (2, 20, ['a'])), (20, (2, 20, ['a'])),
                              (19, (0, 0, [])), (0, (0, 0, []))]:
            with self.subTest(cap=cap):
                request = make_request(max_travel_minutes=cap)
                best = benchmark.exhaustive_optimum(request, places, matrix)
                self.assertEqual((best['utility'], best['travel_minutes'], best['route']), expected)

    def test_oracle_zero_cap_keeps_visits_reachable_without_travel(self):
        request = make_request(max_travel_minutes=0)
        places = [make_place('a', open='09:00', visit_minutes=60)]
        best = benchmark.exhaustive_optimum(request, places, make_matrix('a', minutes=0))
        self.assertEqual((best['utility'], best['travel_minutes'], best['route']), (2, 0, ['a']))

    def test_gap_is_maximization_upper_bound_and_missing_solution_stays_null(self):
        self.assertEqual(benchmark.objective_gap(80, 100), (20, 0.25))
        self.assertEqual(benchmark.objective_gap(0, 10), (10, 10))
        self.assertEqual(benchmark.objective_gap(None, 100), (None, None))
        self.assertEqual(benchmark.objective_gap(80, None), (None, None))
        with self.assertRaises(ValueError):
            benchmark.objective_gap(100, 80)

    def test_summary_does_not_drop_unknown_from_success_denominator(self):
        rows = [dict(size=4, known_feasible=True, status='ok', solver_status='OPTIMAL',
                     validation_valid=True, oracle={'utility': 2}, matches_oracle=True,
                     elapsed_seconds=0.1, solver_seconds=0.08, relative_gap=0),
                dict(size=4, known_feasible=True, status='ok', solver_status='FEASIBLE',
                     validation_valid=True, oracle={'utility': 2}, matches_oracle=False,
                     elapsed_seconds=0.2, solver_seconds=0.18, relative_gap=0.1),
                dict(size=4, known_feasible=True, status='unknown', solver_status='UNKNOWN',
                     validation_valid=None, oracle={'utility': 2}, matches_oracle=None,
                     elapsed_seconds=0.3, solver_seconds=0.28, relative_gap=None)]
        summary = benchmark.summarize(rows)['overall']
        self.assertEqual(summary['known_feasible_cases'], 3)
        self.assertEqual(summary['found_nonempty'], 2)
        self.assertEqual(summary['returned_nonempty'], 2)
        self.assertEqual(summary['valid_returned'], 2)
        self.assertEqual(summary['oracle_cases'], 3)
        self.assertEqual(summary['oracle_matches'], 1)
        self.assertEqual(summary['solver_status_counts']['UNKNOWN'], 1)

    def test_runner_saves_inputs_provenance_oracle_and_real_solution(self):
        with tempfile.TemporaryDirectory() as directory:
            result = benchmark.run_benchmark(Path(directory), sizes=(4,), cases_per_size=1,
                                             time_limit_seconds=2)
            self.assertEqual(len(result['results']), 1)
            row = result['results'][0]
            self.assertTrue(row['matches_oracle'])
            self.assertTrue(row['validation_valid'])
            self.assertEqual(row['absolute_gap'], 0)
            self.assertTrue(result['metadata']['source_sha256']['planner.py'])
            corpus = json.loads((Path(directory) / 'instances.json').read_text())
            saved = json.loads((Path(directory) / 'results.json').read_text())
            self.assertEqual(corpus['cases'][0]['id'], row['id'])
            self.assertEqual(saved, result)

    def test_runner_unknown_does_not_certify_output_or_call_validator(self):
        unknown = TripPlan('unknown', (), 480, 0, 0, 'No incumbent',
                           SolverInfo('UNKNOWN', None, None, 541, 0.001))
        with tempfile.TemporaryDirectory() as directory, patch('benchmark.plan_trip', return_value=unknown), \
                patch('benchmark.validate_plan', side_effect=AssertionError('No output to certify')):
            result = benchmark.run_benchmark(Path(directory), sizes=(4,), cases_per_size=1,
                                             time_limit_seconds=0.001)
        row = result['results'][0]
        self.assertIsNone(row['validation_valid'])
        self.assertIsNone(row['matches_oracle'])
        self.assertIsNone(row['absolute_gap'])
        self.assertIsNone(row['utility'])

    def test_bad_run_parameters_fail_before_writing_outputs(self):
        for sizes, count, limit in [((0,), 1, 1), ((4,), 0, 1), ((4,), 1, float('nan')),
                                    ((4,), 1, 0), ((4, 4), 1, 1)]:
            with self.subTest(sizes=sizes, count=count, limit=limit), tempfile.TemporaryDirectory() as directory:
                target = Path(directory) / 'out'
                with self.assertRaises(ValueError):
                    benchmark.run_benchmark(target, sizes=sizes, cases_per_size=count,
                                            time_limit_seconds=limit)
                self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
