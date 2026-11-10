"""Benchmark CP-SAT tái lập; vét cạn độc lập cho các trường hợp tối đa 6 điểm."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from itertools import permutations
import json
import math
from pathlib import Path
import platform
import random
import statistics
import sys
from time import perf_counter

import ortools

from models import Place, Stop, TripPlan, TripRequest, format_time, validate_inputs
from planner import plan_trip
from validator import validate_plan


ROOT = Path(__file__).resolve().parent
DEFAULT_SIZES = (4, 6, 8, 16, 32)
GENERATOR_SEED = 20261105
PROFILES = (
    ('wide_windows', 540, 180000, False),
    ('tight_budget', 360, 40000, False),
    ('tight_horizon', 150, 150000, False),
    ('narrow_windows', 360, 120000, True),
    ('mixed_limits', 240, 60000, True),
)


def _validate_dimensions(sizes, cases_per_size):
    if (not sizes or any(type(n) is not int or not 1 <= n <= 64 for n in sizes)
            or len(set(sizes)) != len(sizes)):
        raise ValueError('Quy mô phải là các số nguyên khác nhau từ 1 đến 64.')
    if type(cases_per_size) is not int or cases_per_size < 1:
        raise ValueError('Số trường hợp mỗi quy mô phải là số nguyên dương.')


def generate_instances(sizes=DEFAULT_SIZES, cases_per_size=10):
    """Giữ p00 miễn phí, ghé 20 phút, đi/về 5 phút để có chứng nhận khả thi."""
    _validate_dimensions(sizes, cases_per_size)
    cases = []
    for n in sizes:
        for index in range(cases_per_size):
            seed = GENERATOR_SEED + n * 1000 + index
            rng = random.Random(seed)
            scenario, horizon, budget, narrow = PROFILES[index % len(PROFILES)]
            ids = ['hotel'] + [f'p{i:02d}' for i in range(n)]
            places = []
            for i, place_id in enumerate(ids[1:]):
                opening = 480 + (rng.randrange(0, horizon // 2 + 1) if narrow else 0)
                closing = min(480 + horizon, opening + rng.randrange(60, 181)) if narrow else 480 + horizon
                place = dict(id=place_id, name=f'Điểm giả lập {i}',
                             tags=rng.sample(['history', 'culture', 'nature', 'food', 'art'],
                                             rng.randrange(4)),
                             open=format_time(opening), close=format_time(closing),
                             visit_minutes=rng.randrange(15, 61),
                             ticket_vnd=rng.choice([0, 10000, 20000, 30000, 40000, 60000]))
                if i == 0:
                    place.update(open='08:00', close=format_time(480 + horizon),
                                 visit_minutes=20, ticket_vnd=0, tags=['history'])
                places.append(place)
            matrix = {a: {b: 0 if a == b else rng.randrange(3, 36) for b in ids} for a in ids}
            matrix['hotel']['p00'] = matrix['p00']['hotel'] = 5
            request = dict(origin_id='hotel', start='08:00', end=format_time(480 + horizon),
                           budget_vnd=budget, interests=['history', 'culture'])
            cases.append(dict(id=f'n{n:02d}_{index:02d}', size=n, seed=seed, scenario=scenario,
                              known_feasible=True, witness=['p00'], request=request,
                              places=places, travel_minutes=matrix))
    return cases


def decode_instance(case):
    request = TripRequest.from_dict(case['request'])
    places = [Place.from_dict(item) for item in case['places']]
    matrix = case['travel_minutes']
    validate_inputs(request, places, matrix)
    return request, places, matrix


def plan_for_route(request, places, matrix, route):
    """Tính lịch sớm nhất của một thứ tự cho sẵn; không chọn địa điểm."""
    catalog = {place.id: place for place in places}
    clock, previous = request.start_minutes, request.origin_id
    stops = []
    cost = travel = 0
    for place_id in route:
        place = catalog[place_id]
        leg = matrix[previous][place_id]
        arrival = clock + leg
        start = max(arrival, place.open_minutes)
        clock = start + place.visit_minutes
        stops.append(Stop(place.id, place.name, arrival, start, clock, place.ticket_vnd))
        cost += place.ticket_vnd
        travel += leg
        previous = place_id
    home = matrix[previous][request.origin_id]
    return TripPlan('ok' if stops else 'no_feasible_plan', tuple(stops), clock + home,
                    cost, travel + home, None if stops else 'Tuyến rỗng để kiểm tra.')


def exhaustive_optimum(request, places, matrix):
    """Không gọi solver/validator: liệt kê tập con có thứ tự và tự kiểm ràng buộc."""
    if len(places) > 8:
        raise ValueError('Oracle vét cạn chỉ dành cho tối đa 8 địa điểm.')
    best = (0, 0)
    best_route = []
    for count in range(1, len(places) + 1):
        for route in permutations(places, count):
            clock, previous = request.start_minutes, request.origin_id
            cost = travel = utility = 0
            for place in route:
                leg = matrix[previous][place.id]
                clock = max(clock + leg, place.open_minutes) + place.visit_minutes
                cost += place.ticket_vnd
                travel += leg
                utility += 1 + len(set(request.interests) & set(place.tags))
                if clock > place.close_minutes or cost > request.budget_vnd:
                    break
                previous = place.id
            else:
                home = matrix[previous][request.origin_id]
                score = (utility, -(travel + home))
                within_travel_cap = (request.max_travel_minutes is None
                                     or travel + home <= request.max_travel_minutes)
                if clock + home <= request.end_minutes and within_travel_cap and score > best:
                    best, best_route = score, [p.id for p in route]
    return dict(utility=best[0], travel_minutes=-best[1], route=best_route,
                objective_value=(request.end_minutes - request.start_minutes + 1) * best[0] + best[1])


def objective_gap(objective, upper_bound):
    if objective is None or upper_bound is None:
        return None, None
    if not math.isfinite(objective) or not math.isfinite(upper_bound):
        raise ValueError('Objective và cận phải hữu hạn.')
    gap = upper_bound - objective
    if gap < -1e-6:
        raise ValueError('Cận trên nhỏ hơn nghiệm incumbent.')
    gap = max(0.0, gap)
    return gap, gap / max(1, abs(objective))


def summarize(rows):
    def group(items):
        returned = [r for r in items if r['status'] == 'ok']
        known = [r for r in items if r['known_feasible']]
        oracle = [r for r in items if r['oracle'] is not None]
        gaps = [r['relative_gap'] for r in items if r['relative_gap'] is not None]
        return dict(cases=len(items), known_feasible_cases=len(known),
                    found_nonempty=sum(r['status'] == 'ok' and r['validation_valid'] is True for r in known),
                    returned_nonempty=len(returned),
                    valid_returned=sum(r['validation_valid'] is True for r in returned),
                    solver_status_counts=dict(Counter(r['solver_status'] for r in items)),
                    oracle_cases=len(oracle), oracle_matches=sum(r['matches_oracle'] is True for r in oracle),
                    oracle_mismatches=sum(r['matches_oracle'] is False for r in oracle),
                    median_elapsed_seconds=statistics.median(r['elapsed_seconds'] for r in items),
                    max_elapsed_seconds=max(r['elapsed_seconds'] for r in items),
                    median_solver_seconds=statistics.median(r['solver_seconds'] for r in items),
                    gap_cases=len(gaps), mean_relative_gap=statistics.mean(gaps) if gaps else None,
                    max_relative_gap=max(gaps) if gaps else None)
    if not rows:
        return dict(overall=None, by_size=[])
    return dict(overall=group(rows), by_size=[dict(size=n, **group([r for r in rows if r['size'] == n]))
                                            for n in sorted({r['size'] for r in rows})])


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def run_benchmark(output_dir, *, time_limit_seconds=10.0, sizes=DEFAULT_SIZES, cases_per_size=10):
    _validate_dimensions(sizes, cases_per_size)
    if (type(time_limit_seconds) not in (int, float) or not math.isfinite(time_limit_seconds)
            or time_limit_seconds <= 0):
        raise ValueError('Giới hạn giải phải hữu hạn và dương.')
    cases = generate_instances(sizes, cases_per_size)
    corpus = dict(schema_version=1, generator_seed=GENERATOR_SEED, cases=cases)
    corpus_bytes = json.dumps(corpus, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    _write_json(output_dir / 'instances.json', corpus)
    metadata = dict(schema_version=1, started_at_utc=datetime.now(timezone.utc).isoformat(),
                    python=sys.version.split()[0], ortools=ortools.__version__, platform=platform.platform(),
                    machine=platform.machine(), time_limit_seconds=float(time_limit_seconds),
                    num_search_workers=1, solver_seed=0, generator_seed=GENERATOR_SEED,
                    oracle_max_size=6, repetitions_per_instance=1,
                    corpus_sha256=hashlib.sha256(corpus_bytes).hexdigest(),
                    source_sha256={name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                                   for name in ['benchmark.py', 'planner.py', 'models.py', 'validator.py']})
    result = dict(metadata=metadata, results=[])
    for case in cases:
        request, places, matrix = decode_instance(case)
        oracle = None
        if case['size'] <= 6:
            started = perf_counter()
            oracle = exhaustive_optimum(request, places, matrix)
            oracle['elapsed_seconds'] = perf_counter() - started
        started = perf_counter()
        plan = plan_trip(request, places, matrix, time_limit_seconds=time_limit_seconds)
        elapsed = perf_counter() - started
        info = plan.solver
        determined = plan.status != 'unknown'
        errors = validate_plan(request, places, matrix, plan) if determined else []
        valid = not errors if determined else None
        matches = ((info.total_utility, plan.total_travel_minutes) ==
                   (oracle['utility'], oracle['travel_minutes'])) if oracle is not None and determined else None
        gap, relative_gap = objective_gap(info.objective_value, info.best_objective_bound)
        row = dict(id=case['id'], size=case['size'], seed=case['seed'], scenario=case['scenario'],
                   known_feasible=case['known_feasible'], status=plan.status, solver_status=info.status,
                   validation_valid=valid, validation_errors=errors, utility=info.total_utility,
                   travel_minutes=plan.total_travel_minutes if determined else None,
                   objective_value=info.objective_value, best_objective_bound=info.best_objective_bound,
                   absolute_gap=gap, relative_gap=relative_gap, elapsed_seconds=elapsed,
                   solver_seconds=info.wall_time_seconds, oracle=oracle, matches_oracle=matches,
                   plan=plan.to_dict())
        result['results'].append(row)
        _write_json(output_dir / 'results.json', result)
        print(f"{case['id']} {info.status} U={info.total_utility} T={row['travel_minutes']} "
              f"elapsed={elapsed:.3f}s oracle={matches}", flush=True)
    metadata['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
    _write_json(output_dir / 'results.json', result)
    _write_json(output_dir / 'summary.json', dict(metadata=metadata, **summarize(result['results'])))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT / 'docs/experiments/benchmark')
    parser.add_argument('--time-limit', type=float, default=10.0)
    parser.add_argument('--sizes', type=int, nargs='+', default=DEFAULT_SIZES)
    parser.add_argument('--cases-per-size', type=int, default=10)
    args = parser.parse_args(argv)
    try:
        result = run_benchmark(args.output_dir, time_limit_seconds=args.time_limit,
                               sizes=tuple(args.sizes), cases_per_size=args.cases_per_size)
    except ValueError as exc:
        parser.error(str(exc))
    failures = [r for r in result['results'] if r['validation_valid'] is False
                or r['matches_oracle'] is False
                or (r['known_feasible'] and r['status'] == 'no_feasible_plan')]
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
