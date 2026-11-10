"""Vét cạn độc lập, không gọi hàm tính utility/thời gian của planner."""

from itertools import permutations, product


def exhaustive(request, places, matrix):
    by_day = []
    for day in request.days:
        candidates = []
        for size in range(len(places) + 1):
            for route in permutations(places, size):
                now, previous, travel, cost, score = day.start_minutes, request.origin_id, 0, 0, 0
                for p in route:
                    leg = matrix[previous][p.id]
                    arrival = now + leg
                    possible = [max(arrival, a) for a, b in p.windows_on(day.date)
                                if max(arrival, a) + p.visit_minutes <= b]
                    if not possible:
                        break
                    now = min(possible) + p.visit_minutes
                    previous = p.id
                    travel += leg
                    cost += p.ticket_vnd
                    score += 1 + len(set(request.interests) & set(p.tags))
                else:
                    home = matrix[previous][request.origin_id]
                    if now + home <= day.end_minutes and cost <= request.budget_vnd:
                        candidates.append((frozenset(p.id for p in route), cost, score, travel + home))
        by_day.append(candidates)
    best = (0, 0)
    for days in product(*by_day):
        if sum(len(d[0]) for d in days) != len(set().union(*(d[0] for d in days))):
            continue
        if sum(d[1] for d in days) > request.budget_vnd:
            continue
        travel = sum(d[3] for d in days)
        if request.max_travel_minutes is not None and travel > request.max_travel_minutes:
            continue
        pair = (sum(d[2] for d in days), -travel)
        best = max(best, pair)
    return best[0], -best[1]
