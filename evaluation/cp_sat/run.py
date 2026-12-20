"""Benchmark CP-SAT configurations on a supplied trip-planning corpus."""

import argparse
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import random
import subprocess
import sys
from threading import Lock
from time import perf_counter

import ortools
from ortools.sat.python import cp_model

from travel_planner.models import Place, TripRequest
from travel_planner.solver import DayTripPlanner
from travel_planner.validator import validate_plan


ROOT = Path(__file__).resolve().parents[2]
CONFIGS = {
    'baseline': {},
    'lin0': {'linearization_level': 0},
    'lin2': {'linearization_level': 2},
    'workers4': {'workers': 4},
    'bounds': {'bounds': True},
    'prune': {'prune': True},
    'redundant': {'redundant': True},
    'hint': {'hint': True},
}


def outcome_metrics(status, utility, travel, objective, response_bound, observed_bounds):
    """UNKNOWN's proto default best_bound=0 is not evidence of a real bound."""
    has_solution = status in ('OPTIMAL', 'FEASIBLE')
    bound = response_bound if has_solution else min(observed_bounds, default=None)
    if bound is not None and not math.isfinite(bound):
        bound = None
    if not has_solution:
        utility = travel = objective = None
    gap = None if bound is None or objective is None else bound - objective
    return {'U': utility, 'T': travel, 'Z': objective, 'bound': bound,
            'gap_absolute': gap,
            'gap_relative': None if gap is None else gap / max(1, abs(objective)),
            # Objective integral: upper bound < L+1 excludes a better integer.
            'exact_optimal': status == 'OPTIMAL' and gap is not None and -1e-6 <= gap < 1}


class Trace:
    """One monotonic clock and lock for solution and bound-only callbacks."""

    def __init__(self):
        self.events = []
        self.lock = Lock()
        self.started = None

    def start(self):
        self.started = perf_counter()

    def append(self, kind, **values):
        with self.lock:
            self.events.append({'kind': kind, 'time_seconds': perf_counter() - self.started,
                                **values})

    def bound(self, value):
        if math.isfinite(value):
            self.append('bound', bound=value)

    def solution(self, utility, travel, objective, bound):
        self.append('solution', U=utility, T=travel, Z=objective, bound=bound)


class SolutionTrace(cp_model.CpSolverSolutionCallback):
    def __init__(self, planner, trace):
        super().__init__()
        self.planner = planner
        self.trace = trace

    def on_solution_callback(self):
        p = self.planner
        self.trace.solution(self.value(p.total_utility), self.value(p.total_travel),
                            self.value(p.objective), self.best_objective_bound)


def run_one(case, config, seed, time_limit, *, optimum=None):
    if config not in CONFIGS:
        raise ValueError(f'Unknown config: {config}')
    if not math.isfinite(time_limit) or time_limit <= 0:
        raise ValueError('time_limit must be finite and positive')
    settings = CONFIGS[config]
    start = perf_counter()
    request = TripRequest.from_dict(case['request'])
    places = [Place.from_dict(p, default_visit_minutes=request.visit_minutes) for p in case['places']]
    flags = {key: settings[key] for key in ('bounds', 'prune', 'redundant') if key in settings}
    if flags:
        from .variants import VariantPlanner
        planner = VariantPlanner(request, places, case['travel_minutes'], **flags)
    else:
        planner = DayTripPlanner(request, places, case['travel_minutes'])
    init_seconds = perf_counter() - start
    build_start = perf_counter()
    model = planner.build_model()
    model_error = model.validate()
    if model_error:
        raise ValueError(model_error)
    build_seconds = perf_counter() - build_start
    hint_info = None
    hint_start = perf_counter()
    if settings.get('hint'):
        from travel_planner.greedy_hint import apply_greedy_hint
        hint_info = apply_greedy_hint(planner)
    hint_seconds = perf_counter() - hint_start if settings.get('hint') else 0.0
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.random_seed = seed
    if settings.get('workers', 1) == 1:
        # Exactly the original alias, with num_workers left at its fallback 0.
        solver.parameters.num_search_workers = 1
    else:
        solver.parameters.num_workers = settings['workers']
    solver.parameters.linearization_level = settings.get('linearization_level', 1)
    solver.parameters.relative_gap_limit = 0.0
    solver.parameters.absolute_gap_limit = 0.0001  # v9.15 original; exact for integer Z.
    solver.parameters.log_search_progress = True
    solver.parameters.log_to_stdout = False
    logs = []
    solver.log_callback = logs.append
    trace = Trace()
    solver.best_bound_callback = trace.bound
    before_solve = perf_counter() - start
    trace.start()
    status_code = solver.solve(model, SolutionTrace(planner, trace))
    solve_seconds = perf_counter() - trace.started
    status = solver.status_name(status_code)
    has_solution = status in ('OPTIMAL', 'FEASIBLE')
    plan = planner.extract_plan(solver, status_code)
    measurement = outcome_metrics(
        status, plan.solver.total_utility, plan.total_travel_minutes if has_solution else None,
        plan.solver.objective_value, solver.best_objective_bound,
        [e['bound'] for e in trace.events if e['kind'] == 'bound'])
    trace.append('final', U=measurement['U'], T=measurement['T'], Z=measurement['Z'],
                 bound=measurement['bound'])
    validator_valid = None
    validation_errors = []
    validation_scope = None
    if has_solution:
        candidate = plan
        validation_scope = 'original_plan'
        if not plan.stops and status == 'FEASIBLE':
            # Only certify the empty route's geometry, not nonexistence of a tour.
            candidate = replace(plan, status='no_feasible_plan')
            validation_scope = 'empty_route_only_status_normalized'
        validation_errors = validate_plan(request, places, case['travel_minutes'], candidate)
        validator_valid = not validation_errors
    # Recompute U/T/Z from returned route and original data without trusting totals.
    metadata_errors = []
    if has_solution:
        lookup = {p.id: p for p in places}
        route = [s.place_id for s in plan.stops]
        utility = sum(1 + len(set(request.interests) & set(lookup[i].tags)) for i in route)
        nodes = [request.origin_id, *route, request.origin_id]
        travel = sum(case['travel_minutes'][a][b] for a, b in zip(nodes, nodes[1:]))
        horizon = request.end_minutes - request.start_minutes
        if (utility, travel, horizon * utility - travel) != (
                measurement['U'], measurement['T'], measurement['Z']):
            metadata_errors.append('U/T/Z inconsistent with returned route')
    if measurement['gap_absolute'] is not None and measurement['gap_absolute'] < -1e-6:
        metadata_errors.append('Upper bound is below incumbent')
    if status == 'OPTIMAL' and not measurement['exact_optimal']:
        metadata_errors.append('OPTIMAL without an exact integer objective certificate')
    total_seconds = perf_counter() - start
    first_nonempty = next((e['time_seconds'] for e in trace.events
                           if e['kind'] == 'solution' and e['U'] > 0), None)
    known_nonempty = optimum['has_nonempty_feasible'] if optimum else (
        bool(case['witness_route']) if 'witness_route' in case else None)
    row = {
        'case_id': case['id'], 'split': case.get('split', 'hand'),
        'group': case.get('group', 'hand'), 'n': len(places),
        'config': config, 'seed': seed, 'time_limit_seconds': time_limit,
        'status': status, 'trip_status': plan.status, 'has_solution': has_solution,
        'nonempty': bool(plan.stops), 'known_nonempty_feasible': known_nonempty,
        'validator_valid': validator_valid, 'validation_scope': validation_scope,
        'validation_errors': validation_errors, 'metadata_errors': metadata_errors,
        **measurement,
        'first_nonempty_seconds': first_nonempty,
        'first_solution_seconds': next((e['time_seconds'] for e in trace.events
                                        if e['kind'] == 'solution'), None),
        'first_nonempty_total_seconds': None if first_nonempty is None else before_solve + first_nonempty,
        'proof_seconds': solve_seconds if measurement['exact_optimal'] else None,
        'proof_total_seconds': before_solve + solve_seconds if measurement['exact_optimal'] else None,
        'unproven_at_limit': status in ('UNKNOWN', 'FEASIBLE'),
        'error': None if status not in ('MODEL_INVALID', 'INFEASIBLE') else
                 f'{status}: empty itinerary must be feasible',
        'metrics': {'init_seconds': init_seconds,
                    'preprocess_seconds': getattr(planner, 'preprocess_seconds', 0.0),
                    'build_seconds': build_seconds, 'hint_seconds': hint_seconds,
                    'setup_seconds': before_solve-init_seconds-build_seconds-hint_seconds,
                    'solve_seconds': solve_seconds,
                    'extract_validate_seconds': total_seconds - before_solve - solve_seconds,
                    'total_seconds': total_seconds},
        'events': trace.events, 'plan': plan.to_dict(), 'hint': hint_info,
        'diagnostics': getattr(planner, 'diagnostics', {}),
        'parameters': str(solver.parameters),
        'solver_statistics': {'wall_time': solver.wall_time,
                              'deterministic_time': solver.response_proto.deterministic_time,
                              'branches': solver.num_branches, 'conflicts': solver.num_conflicts},
    }
    if optimum is not None:
        from evaluation.compare import assess_plan
        row['oracle'] = {k: optimum[k] for k in ('utility', 'travel_minutes', 'objective',
                                               'has_nonempty_feasible', 'candidates')}
        row['oracle_assessment'] = assess_plan(case, optimum, plan)
    return row, '\n'.join(chunk.rstrip('\n') for chunk in logs) + '\n'


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--corpus', type=Path, required=True, help='JSON file containing the cases to evaluate')
    parser.add_argument('--split', default='all', help='Run only cases in this split (default: all)')
    parser.add_argument('--case', help='Comma-separated case IDs; overrides split')
    parser.add_argument('--configs', default='baseline', help='Comma separated or all')
    parser.add_argument('--seeds', default='0', help='Comma separated integer solver seeds')
    parser.add_argument('--time-limit', type=float, default=2.0)
    parser.add_argument('--output-dir', type=Path, required=True, help='New directory for trial results')
    parser.add_argument('--archive', action='store_true',
                        help='Also save the source bundle, installed package versions, and per-trial files')
    parser.add_argument('--oracle', action='store_true', help='Independent exhaustive verification; n<=8')
    parser.add_argument('--order-seed', type=int, default=20261115)
    args = parser.parse_args(argv)
    if not math.isfinite(args.time_limit) or args.time_limit <= 0:
        parser.error('--time-limit must be finite and positive')
    configs = list(CONFIGS) if args.configs == 'all' else args.configs.split(',')
    if any(c not in CONFIGS for c in configs) or len(set(configs)) != len(configs):
        parser.error('Invalid/duplicate config')
    try:
        seeds = [int(s) for s in args.seeds.split(',')]
    except ValueError:
        parser.error('Invalid seeds')
    if any(s < 0 or s > 2147483647 for s in seeds) or len(seeds) != len(set(seeds)):
        parser.error('Seeds must be distinct integers from 0 to 2147483647')
    raw = args.corpus.read_bytes()
    corpus = json.loads(raw)
    chosen = set(args.case.split(',')) if args.case else None
    cases = [c for c in corpus['cases'] if (c['id'] in chosen if chosen is not None else
             args.split == 'all' or c.get('split') == args.split)]
    if not cases or (chosen is not None and {c['id'] for c in cases} != chosen):
        parser.error('No matching cases or unknown requested case ID')
    if args.oracle and any(len(c['places']) > 8 for c in cases):
        parser.error('Oracle supports at most 8 places')
    output = args.output_dir
    output.mkdir(parents=True, exist_ok=False)
    if args.archive:
        (output/'trials').mkdir()
        (output/'environment.txt').write_text(subprocess.check_output(
            [sys.executable, '-m', 'pip', 'freeze'], text=True))
    jobs = [(c, config, seed) for c in cases for config in configs for seed in seeds]
    random.Random(args.order_seed).shuffle(jobs)
    sources = [ROOT / name for name in (
        'requirements.txt', 'travel_planner/__init__.py', 'travel_planner/solver.py',
        'travel_planner/models.py', 'travel_planner/validator.py', 'travel_planner/greedy_hint.py',
        'evaluation/__init__.py', 'evaluation/oracle.py', 'evaluation/compare.py',
        'evaluation/cp_sat/__init__.py', 'evaluation/cp_sat/run.py',
        'evaluation/cp_sat/report.py', 'evaluation/cp_sat/variants.py',
        'evaluation/cp_sat/requirements.txt',
    )]
    hashes = {}
    for source in sources:
        relative = source.relative_to(ROOT)
        content = source.read_bytes()
        hashes[str(relative)] = hashlib.sha256(content).hexdigest()
        if args.archive:
            destination = output/'sources'/relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
    manifest = {'schema_version': 1, 'run_id': output.name,
                'started_at_utc': datetime.now(timezone.utc).isoformat(),
                'command': [sys.executable, '-m', 'evaluation.cp_sat.run', *(argv or sys.argv[1:])],
                'python': platform.python_version(), 'ortools': ortools.__version__,
                'platform': platform.platform(), 'logical_cpus': os.cpu_count(),
                'cpu_model': platform.processor() or 'unavailable',
                'source_sha256': hashes, 'corpus_sha256': hashlib.sha256(raw).hexdigest(),
                'configs': {c: CONFIGS[c] for c in configs}, 'time_limit_seconds': args.time_limit,
                'order_seed': args.order_seed,
                'run_order': [[c['id'], config, seed] for c, config, seed in jobs],
                'measurement': 'All trials sequential. Logging/callbacks enabled equally. total_seconds includes Python input/init/preprocess/build/hint/solve/extraction/validation; excludes process startup, corpus I/O, artifact I/O and independent oracle. preprocess is a subset of init. proof time is solve completion, not precise internal proof moment.'}
    (output/'inputs.json').write_bytes(raw)
    write_json(output/'manifest.json', manifest)
    optima = {}
    oracle_start = perf_counter()
    if args.oracle:
        from evaluation.oracle import exhaustive_optimum
        optima = {c['id']: exhaustive_optimum(c) for c in cases}
    manifest['oracle_seconds'] = perf_counter() - oracle_start if args.oracle else 0.0
    rows = []
    failed = False
    for number, (case, config, seed) in enumerate(jobs, 1):
        trial_id = f'{number:03d}-{case["id"]}-{config}-s{seed}'
        trial_started = perf_counter()
        try:
            row, log = run_one(case, config, seed, args.time_limit, optimum=optima.get(case['id']))
        except Exception as exc:
            row = {'case_id': case['id'], 'config': config, 'seed': seed,
                   'split': case.get('split', 'hand'), 'group': case.get('group', 'hand'),
                   'n': len(case['places']), 'status': 'ERROR', 'exact_optimal': False,
                   'time_limit_seconds': args.time_limit,
                   'known_nonempty_feasible': optima[case['id']]['has_nonempty_feasible']
                       if case['id'] in optima else (bool(case['witness_route'])
                                                   if 'witness_route' in case else None),
                   'error': f'{type(exc).__name__}: {exc}',
                   'metrics': {'total_seconds': perf_counter() - trial_started}, 'events': []}
            log = row['error'] + '\n'
        row['trial_id'] = trial_id
        bad = bool(row.get('error') or row.get('validation_errors') or row.get('metadata_errors'))
        assessment = row.get('oracle_assessment', {})
        if assessment and assessment['conclusion'] not in (
                'optimal_match', 'no_solution', 'unresolved_empty', 'suboptimal_feasible'):
            bad = True
        failed |= bad
        rows.append(row)
        if args.archive:
            write_json(output/'trials'/f'{trial_id}.json', row)
            (output/'trials'/f'{trial_id}.log').write_text(log)
        write_json(output/'rows.json', rows)
        print(f'{number}/{len(jobs)} {trial_id}: {row["status"]} '
              f'U/T/Z={row.get("U")}/{row.get("T")}/{row.get("Z")} B={row.get("bound")}'
              + (f' ERROR={row.get("error")}' if bad else ''), flush=True)
    manifest.update(finished_at_utc=datetime.now(timezone.utc).isoformat(),
                    trials=len(rows), correctness_errors=failed)
    write_json(output/'manifest.json', manifest)
    print(f'Results: {output}', flush=True)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
