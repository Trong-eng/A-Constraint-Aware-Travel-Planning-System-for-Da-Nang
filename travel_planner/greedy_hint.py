"""Build and validate an insertion heuristic as a CP-SAT starting solution."""

from time import perf_counter

from .models import Stop, TripPlan
from .validator import validate_plan


def _hint_schedule(planner, route):
    """Tự dựng lịch sớm nhất cho heuristic, không gọi oracle."""
    request = planner.request
    previous, clock = 0, request.start_minutes
    travel = cost = utility = 0
    stops = []
    paid_groups = set()
    for node in route:
        place = planner.places[node]
        leg = planner.travel_minutes[planner.node_ids[previous]][place.id]
        arrival = clock + leg
        visit = place.earliest_visit(arrival, request.visit_minutes)
        if visit is None:
            return None
        _, start, clock = visit
        charge = place.charge_ticket(paid_groups)
        cost += charge
        travel += leg
        utility += planner.utility[node]
        if clock > request.end_minutes or cost > request.budget_vnd:
            return None
        stops.append(Stop(place.id, place.name, arrival, start, clock, charge))
        previous = node
    home = planner.travel_minutes[planner.node_ids[previous]][request.origin_id]
    travel += home
    clock += home
    if clock > request.end_minutes:
        return None
    if request.max_travel_minutes is not None and travel > request.max_travel_minutes:
        return None
    plan = TripPlan("ok" if route else "no_feasible_plan", tuple(stops), clock, cost, travel,
                    None if route else "Lịch rỗng dùng làm nghiệm gợi ý; không kết luận tối ưu.")
    return plan, utility, planner.utility_weight * utility - travel


def build_greedy_solution(planner):
    """Chèn từng điểm tốt nhất, trả tuyến, lịch, U và Z mà không dựng mô hình CP-SAT."""
    route = []
    best = _hint_schedule(planner, route)
    while True:
        chosen_route, chosen = None, best
        for node in planner.places:
            if node in route:
                continue
            for position in range(len(route) + 1):
                candidate_route = route[:position] + [node] + route[position:]
                candidate = _hint_schedule(planner, candidate_route)
                if candidate is not None and candidate[2] > chosen[2]:
                    chosen_route, chosen = candidate_route, candidate
        if chosen_route is None:
            break
        route, best = chosen_route, chosen

    return route, *best


def apply_greedy_hint(planner):
    """Thêm hint hợp lệ bằng chèn từng POI tốt nhất, không thêm ràng buộc.

    Nếu không singleton nào khả thi, heuristic dùng lịch rỗng dù một tuyến
    nhiều POI vẫn có thể khả thi trên ma trận phi metric. Solver vẫn tự tìm.
    """
    started = perf_counter()
    if not hasattr(planner, "variables"):
        raise ValueError("Call build_model() before adding a hint")
    route, plan, utility, objective = build_greedy_solution(planner)
    errors = validate_plan(planner.request, list(planner.places.values()), planner.travel_minutes, plan)
    if errors:
        raise ValueError(f"Greedy hint failed validator: {errors}")
    v = planner.variables
    planner.model.clear_hints()
    edges = set(zip([0] + route, route + [0])) if route else set()
    if not edges.issubset(v.arc):
        raise ValueError("A feasible hinted route contains an arc removed by the formulation")
    for node, var in v.visit.items():
        planner.model.add_hint(var, int(node in route))
    for edge, var in v.arc.items():
        planner.model.add_hint(var, int(edge in edges))
    by_id = {stop.place_id: stop for stop in plan.stops}
    for node, place in planner.places.items():
        stop = by_id.get(place.id)
        arrival = stop.arrival_minutes if stop else planner.request.start_minutes
        start = stop.start_minutes if stop else planner.request.start_minutes
        planner.model.add_hint(v.arrival[node], arrival)
        planner.model.add_hint(v.start[node], start)
        planner.model.add_hint(planner.end_vars[node], stop.end_minutes if stop else start)
        if node in planner.earliest_start_vars:
            planner.model.add_hint(planner.earliest_start_vars[node], max(arrival, place.open_minutes))
        if node in planner.slot_vars:
            slot = place.earliest_visit(arrival, planner.request.visit_minutes)[0] if stop else None
            for k, chosen in enumerate(planner.slot_vars[node]):
                planner.model.add_hint(chosen, int(k == slot))
    groups = {planner.places[node].ticket_group for node in route}
    for group, paid in planner.ticket_group_vars.items():
        planner.model.add_hint(paid, int(group in groups))
    planner.model.add_hint(v.return_time, plan.return_minutes)
    planner.model.add_hint(v.empty, int(not route))
    return {"route": [planner.node_ids[node] for node in route], "utility": utility,
            "travel_minutes": plan.total_travel_minutes, "objective": objective,
            "valid": True, "fallback_empty": not route, "seconds": perf_counter() - started}
