"""Một mô hình CP-SAT phân bổ POI và thứ tự ghé đồng thời cho mọi ngày."""

import math
from ortools.sat.python import cp_model

from models import InputError, SolverInfo, Stop
from multiday_models import DailyPlan, MultiDayPlan, validate_multiday_inputs
from planner import SolverError


class MultiDayPlanner:
    def __init__(self, request, places, travel_minutes):
        validate_multiday_inputs(request, places, travel_minutes)
        self.request = request
        self.places = dict(enumerate(sorted(places, key=lambda p: p.id), 1))
        self.ids = [request.origin_id] + [p.id for p in self.places.values()]
        self.travel = travel_minutes
        self.utility = {i: 1 + len(set(request.interests) & set(p.tags)) for i, p in self.places.items()}
        self.weight = 1 + sum(day.end_minutes - day.start_minutes for day in request.days)
        days = len(request.days)
        safe = (1 << 60) - 1
        bounds = [request.budget_vnd, days * sum(p.ticket_vnd for p in places),
                  days * sum(p.visit_minutes for p in places),
                  days * sum(travel_minutes[a][b] for a in self.ids for b in self.ids),
                  days * self.weight * sum(self.utility.values())]
        if max(bounds) > safe:
            raise InputError("Dữ liệu số quá lớn cho mô hình CP-SAT nhiều ngày.")

    def build_model(self):
        self.model = m = cp_model.CpModel()
        self.visit, self.arc, self.arrival, self.start, self.home, self.empty = {}, {}, {}, {}, {}, {}
        self.window = {}
        for d, day in enumerate(self.request.days):
            lo, hi = day.start_minutes, day.end_minutes
            self.home[d] = m.new_int_var(lo, hi, f"home_{d}")
            self.empty[d] = m.new_bool_var(f"empty_{d}")
            circuit = [(0, 0, self.empty[d])]
            for i, p in self.places.items():
                x = self.visit[d, i] = m.new_bool_var(f"visit_{d}_{i}")
                a = self.arrival[d, i] = m.new_int_var(lo, hi, f"arrival_{d}_{i}")
                t = self.start[d, i] = m.new_int_var(lo, hi, f"start_{d}_{i}")
                m.add(t >= a).only_enforce_if(x)
                m.add(a == lo).only_enforce_if(x.Not())
                m.add(t == lo).only_enforce_if(x.Not())
                selected_windows = []
                for k, (opening, closing) in enumerate(p.windows_on(day.date)):
                    w = self.window[d, i, k] = m.new_bool_var(f"window_{d}_{i}_{k}")
                    selected_windows.append(w)
                    m.add(t >= opening).only_enforce_if(w)
                    m.add(t + p.visit_minutes <= closing).only_enforce_if(w)
                m.add(sum(selected_windows) == x)
                circuit.append((i, i, x.Not()))
            for i in range(len(self.ids)):
                for j in range(len(self.ids)):
                    if i == j:
                        continue
                    y = self.arc[d, i, j] = m.new_bool_var(f"arc_{d}_{i}_{j}")
                    circuit.append((i, j, y))
                    travel = self.travel[self.ids[i]][self.ids[j]]
                    if i == 0:
                        m.add(self.arrival[d, j] == lo + travel).only_enforce_if(y)
                    elif j == 0:
                        m.add(self.home[d] == self.start[d, i] + self.places[i].visit_minutes + travel).only_enforce_if(y)
                    else:
                        m.add(self.arrival[d, j] == self.start[d, i] + self.places[i].visit_minutes + travel).only_enforce_if(y)
            m.add_circuit(circuit)
            count = sum(self.visit[d, i] for i in self.places)
            m.add(count == 0).only_enforce_if(self.empty[d])
            m.add(count >= 1).only_enforce_if(self.empty[d].Not())
            m.add(self.home[d] == lo).only_enforce_if(self.empty[d])
        for i in self.places:
            m.add(sum(self.visit[d, i] for d in range(len(self.request.days))) <= 1)
        m.add(sum(self.places[i].ticket_vnd * x for (d, i), x in self.visit.items()) <= self.request.budget_vnd)
        self.total_utility = sum(self.utility[i] * x for (d, i), x in self.visit.items())
        self.total_travel = sum(self.travel[self.ids[i]][self.ids[j]] * y for (d, i, j), y in self.arc.items())
        if self.request.max_travel_minutes is not None:
            # Travel cannot exceed the summed day horizons; keep huge caps CP-SAT-safe.
            horizon = sum(day.end_minutes - day.start_minutes for day in self.request.days)
            m.add(self.total_travel <= min(self.request.max_travel_minutes, horizon))
        self.objective = self.weight * self.total_utility - self.total_travel
        m.maximize(self.objective)
        return m

    def solve(self, time_limit_seconds=10.0):
        if (type(time_limit_seconds) not in (int, float) or not math.isfinite(time_limit_seconds)
                or time_limit_seconds <= 0):
            raise InputError("Giới hạn giải phải là số giây hữu hạn lớn hơn 0.")
        model = self.build_model()
        error = model.validate()
        if error:
            raise SolverError(f"Mô hình nhiều ngày không hợp lệ: {error}")
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(time_limit_seconds)
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        status = solver.solve(model)
        if status in (cp_model.INFEASIBLE, cp_model.MODEL_INVALID):
            raise SolverError(f"Solver trả {solver.status_name(status)} dù chuyến rỗng luôn được phép.")
        has_solution = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        info = SolverInfo(solver.status_name(status),
                          solver.value(self.total_utility) if has_solution else None,
                          solver.value(self.objective) if has_solution else None,
                          self.weight, solver.wall_time,
                          solver.best_objective_bound if has_solution else None)
        if not has_solution:
            return MultiDayPlan("unknown", (), 0, 0, info,
                                "Chưa tìm được nghiệm trong giới hạn; chưa kết luận bất khả thi.")
        days = []
        for d, day in enumerate(self.request.days):
            stops, travel = [], 0
            if not solver.value(self.empty[d]):
                successors = {i: j for (dd, i, j), y in self.arc.items() if dd == d and solver.value(y)}
                previous, node = 0, successors[0]
                while node != 0:
                    p = self.places[node]
                    start = solver.value(self.start[d, node])
                    stops.append(Stop(p.id, p.name, solver.value(self.arrival[d, node]),
                                      start, start + p.visit_minutes, p.ticket_vnd))
                    travel += self.travel[self.ids[previous]][p.id]
                    previous, node = node, successors[node]
                travel += self.travel[self.ids[previous]][self.ids[0]]
            days.append(DailyPlan(day.date, tuple(stops), solver.value(self.home[d]),
                                  sum(s.ticket_vnd for s in stops), travel))
        if any(day.stops for day in days):
            state, reason = "ok", None
        elif status == cp_model.OPTIMAL:
            state, reason = "no_feasible_plan", "Đã chứng minh không có chuyến tham quan không rỗng thỏa dữ liệu đầu vào."
        else:
            state, reason = "unknown", "Mới tìm được chuyến rỗng; chưa kết luận có thể ghé địa điểm nào."
        return MultiDayPlan(state, tuple(days), sum(day.total_cost_vnd for day in days),
                            sum(day.total_travel_minutes for day in days), info, reason)


def plan_multi_day(request, places, travel_minutes, *, time_limit_seconds=10.0):
    return MultiDayPlanner(request, places, travel_minutes).solve(time_limit_seconds)
