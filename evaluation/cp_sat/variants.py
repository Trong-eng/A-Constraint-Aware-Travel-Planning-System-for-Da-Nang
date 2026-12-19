"""Các biến thể nghiên cứu; không thay mặc định trong travel_planner/solver.py.

Mỗi flag giữ nguyên tập tuyến khả thi, U/T/Z và lịch sớm nhất. Shortest-path
closure chỉ tạo cận dưới; không thay ma trận gốc khi tính một chặng thực tế.
"""

from time import perf_counter

from ortools.sat.python import cp_model

from travel_planner.solver import DayTripPlanner, DecisionVariables


class VariantPlanner(DayTripPlanner):
    """Bật riêng miền thời gian, loại cung, hoặc bất đẳng thức suy ra."""

    def __init__(self, request, places, travel_minutes, *, bounds=False,
                 prune=False, redundant=False):
        super().__init__(request, places, travel_minutes)
        started = perf_counter()
        self.use_bounds = bounds
        self.use_prune = prune
        self.use_redundant = redundant
        self._arrival_lower = {}
        self._start_lower = {}
        self._start_upper = {}
        self._end_lower = {}
        self._impossible = set()
        nodes = range(len(self.node_ids))
        allowed = {(i, j) for i in nodes for j in nodes if i != j}
        baseline_count = len(allowed)

        if bounds or prune:
            # Bỏ qua cửa sổ, tham quan, ngân sách: mọi đường đi thật có tổng
            # travel >= shortest path này, kể cả ma trận có hướng phi metric.
            distances = [[travel_minutes[a][b] for b in self.node_ids]
                         for a in self.node_ids]
            for k in nodes:
                for i in nodes:
                    via = distances[i][k]
                    for j in nodes:
                        distances[i][j] = min(distances[i][j], via + distances[k][j])
            for i, place in self.places.items():
                arrival = request.start_minutes + distances[0][i]
                return_by = request.end_minutes - distances[i][0]
                possible = []
                for slot, (opening, closing) in enumerate(place.windows):
                    duration = request.duration_for(place, slot)
                    earliest = max(arrival, opening)
                    # Với show, closing - duration chính là giờ bắt đầu suất.
                    latest = min(closing, return_by) - duration
                    if place.last_admission_minutes is not None:
                        latest = min(latest, place.last_admission_minutes)
                    if earliest <= latest:
                        possible.append((earliest, latest, earliest + duration))
                self._arrival_lower[i] = arrival
                if possible:
                    self._start_lower[i] = possible[0][0]
                    self._start_upper[i] = possible[-1][1]
                    self._end_lower[i] = possible[0][2]
                else:
                    # Miền khi được chọn rỗng. _time_variable vẫn cho phép
                    # giờ xuất phát ở nhánh bỏ qua điểm.
                    self._start_lower[i] = arrival
                    self._start_upper[i] = arrival - 1
                    self._impossible.add(i)

            if prune:
                allowed = {edge for edge in allowed if self._arc_can_fit(*edge)}

        self._allowed_arcs = allowed
        self.diagnostics = {
            "bounds": bool(bounds), "prune": bool(prune), "redundant": bool(redundant),
            "baseline_arc_count": baseline_count, "arc_count": len(allowed),
            "pruned_arc_count": baseline_count - len(allowed),
            "impossible_places": [self.places[i].id for i in sorted(self._impossible)],
        }
        self.preprocess_seconds = perf_counter() - started

    def _arc_can_fit(self, i, j):
        if i in self._impossible or j in self._impossible:
            return False
        leg = self.travel_minutes[self.node_ids[i]][self.node_ids[j]]
        if i == 0:
            return self.request.start_minutes + leg <= self._start_upper[j]
        earliest_arrival = self._end_lower[i] + leg
        if j == 0:
            return earliest_arrival <= self.request.end_minutes
        return earliest_arrival <= self._start_upper[j]

    def _time_variable(self, name, lower, upper):
        # Điểm không chọn vẫn phải nhận departure dù interval selected rỗng.
        departure = self.request.start_minutes
        intervals = [[departure, departure]]
        if lower <= upper:
            intervals.append([lower, upper])
        return self.model.new_int_var_from_domain(cp_model.Domain.from_intervals(intervals), name)

    def create_variables(self):
        if not (self.use_bounds or self.use_prune):
            return super().create_variables()
        departure, deadline = self.request.start_minutes, self.request.end_minutes
        visit = {i: self.model.new_bool_var(f"visit_{p.id}") for i, p in self.places.items()}
        # Không tạo BoolVar cho cung đã loại; thứ tự còn lại giữ ổn định.
        arc = {edge: self.model.new_bool_var(f"arc_{edge[0]}_{edge[1]}")
               for edge in sorted(self._allowed_arcs)}
        if self.use_bounds:
            arrival = {i: self._time_variable(f"arrival_{p.id}", self._arrival_lower[i],
                                               self._start_upper[i])
                       for i, p in self.places.items()}
            start = {i: self._time_variable(f"start_{p.id}", self._start_lower[i],
                                             self._start_upper[i])
                     for i, p in self.places.items()}
        else:
            arrival = {i: self.model.new_int_var(departure, deadline, f"arrival_{p.id}")
                       for i, p in self.places.items()}
            start = {i: self.model.new_int_var(departure, deadline, f"start_{p.id}")
                     for i, p in self.places.items()}
        return DecisionVariables(visit, arc, arrival, start,
                                 self.model.new_int_var(departure, deadline, "return_time"),
                                 self.model.new_bool_var("empty_itinerary"))

    def add_time_constraints(self):
        super().add_time_constraints()
        if not self.use_bounds:
            return
        v = self.variables
        for i, selected in v.visit.items():
            if i in self._impossible:
                self.model.add(selected == 0)
                continue
            self.model.add(v.arrival[i] >= self._arrival_lower[i]).only_enforce_if(selected)
            self.model.add(v.arrival[i] <= self._start_upper[i]).only_enforce_if(selected)
            self.model.add(v.start[i] >= self._start_lower[i]).only_enforce_if(selected)
            self.model.add(v.start[i] <= self._start_upper[i]).only_enforce_if(selected)

    def add_travel_constraint(self):
        super().add_travel_constraint()
        if self.use_redundant:
            # Điểm bỏ qua có end = start = departure. Với điểm đã chọn,
            # end - start là thời lượng thực tế của ca tham quan hoặc suất diễn.
            visits = sum(self.end_vars[i] - self.variables.start[i] for i in self.places)
            self.model.add(self.total_travel + visits <= self.horizon)
