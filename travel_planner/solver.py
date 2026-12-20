"""Mô hình chọn điểm và xếp lịch một ngày bằng OR-Tools CP-SAT.

Đọc theo thứ tự: create_variables → các add_* → set_objective → solve.
Ký hiệu và công thức để trình bày với mentor nằm trong docs/MENTOR.md.
"""

from collections.abc import Callable
from dataclasses import dataclass
import math

from ortools.sat.python import cp_model

from .models import (InputError, Place, SolverInfo, Stop, TravelMatrix, TripPlan,
                    TripRequest, validate_inputs)


class SolverError(RuntimeError):
    """Lỗi mô hình/solver, khác với việc không có địa điểm nào phù hợp."""


@dataclass
class DecisionVariables:
    visit: dict[int, cp_model.IntVar]              # x_i: chọn địa điểm i hay không
    arc: dict[tuple[int, int], cp_model.IntVar]     # y_ij: đi trực tiếp từ i sang j
    arrival: dict[int, cp_model.IntVar]            # a_i: giờ đến (phút từ 00:00)
    start: dict[int, cp_model.IntVar]              # t_i: giờ bắt đầu tham quan
    return_time: cp_model.IntVar                  # r: giờ quay lại điểm xuất phát
    empty: cp_model.IntVar                        # lịch rỗng, không chọn địa điểm


class DayTripPlanner:
    """Tách từng thành phần mô hình để dễ đối chiếu toán học với code."""

    def __init__(self, request: TripRequest, places: list[Place],
                 travel_minutes: TravelMatrix):
        validate_inputs(request, places, travel_minutes)
        self.request = request
        self.places = dict(enumerate(sorted(places, key=lambda p: p.id), start=1))
        self.visit_minutes = {
            i: (min(closes - opens for opens, closes in place.windows)
                if place.access_mode == "fixed_start" else request.duration_for(place))
            for i, place in self.places.items()
        }
        self.node_ids = [request.origin_id] + [p.id for p in self.places.values()]
        self.travel_minutes = travel_minutes
        self.horizon = request.end_minutes - request.start_minutes
        self.utility_weight = self.horizon
        self.utility = {
            i: 1 + len(set(request.interests).intersection(place.tags))
            for i, place in self.places.items()
        }
        self.check_integer_ranges()

    def check_integer_ranges(self) -> None:
        """CP-SAT dùng số nguyên 64 bit; chặn hệ số quá lớn trước khi dựng model."""
        # Chừa khoảng an toàn cho tổng hệ số và các biểu thức trung gian.
        safe_limit = (1 << 60) - 1
        max_durations = sum(
            max(closes - opens for opens, closes in p.windows) if p.access_mode == "fixed_start" else self.visit_minutes[i]
            for i, p in self.places.items()
        )
        values = [
            self.request.budget_vnd,
            sum(p.ticket_vnd for p in self.places.values()),
            max_durations,
            sum(self.travel_minutes[a][b] for a in self.node_ids for b in self.node_ids),
            self.utility_weight * sum(self.utility.values()),
        ]
        if any(value > safe_limit for value in values):
            raise InputError("Dữ liệu số quá lớn cho mô hình CP-SAT dùng số nguyên 64 bit.")

    def create_variables(self) -> DecisionVariables:
        """Bước 1: khai báo biến quyết định; node 0 là điểm xuất phát/quay về."""
        start, end = self.request.start_minutes, self.request.end_minutes
        nodes = range(len(self.node_ids))
        return DecisionVariables(
            visit={i: self.model.new_bool_var(f"visit_{p.id}") for i, p in self.places.items()},
            arc={(i, j): self.model.new_bool_var(f"arc_{i}_{j}")
                 for i in nodes for j in nodes if i != j},
            arrival={i: self.model.new_int_var(start, end, f"arrival_{p.id}")
                     for i, p in self.places.items()},
            start={i: self.model.new_int_var(start, end, f"start_{p.id}")
                   for i, p in self.places.items()},
            return_time=self.model.new_int_var(start, end, "return_time"),
            empty=self.model.new_bool_var("empty_itinerary"),
        )

    def add_route_constraints(self) -> None:
        """Bước 2a: một tuyến khép kín qua depot; mỗi điểm ghé tối đa một lần."""
        v = self.variables
        arcs = [(i, j, chosen) for (i, j), chosen in v.arc.items()]
        arcs += [(i, i, chosen.Not()) for i, chosen in v.visit.items()]
        arcs.append((0, 0, v.empty))
        self.model.add_circuit(arcs)
        # Hai chiều này ngăn một chu trình nằm riêng, không đi qua hotel.
        count = sum(v.visit.values())
        self.model.add(count == 0).only_enforce_if(v.empty)
        self.model.add(count >= 1).only_enforce_if(v.empty.Not())

    def add_time_constraints(self) -> None:
        """Bước 2b: di chuyển + chờ + tham quan + quay về trong cùng ngày."""
        v = self.variables
        departure = self.request.start_minutes
        self.end_vars = {}
        self.slot_vars = {}
        self.earliest_start_vars = {}
        for i, place in self.places.items():
            end = self.model.new_int_var(departure, self.request.end_minutes, f"end_{place.id}")
            self.end_vars[i] = end
            self.model.add(end == departure).only_enforce_if(v.visit[i].Not())
            if place.access_mode == "continuous":
                self.model.add(end == v.start[i] + self.visit_minutes[i]).only_enforce_if(v.visit[i])
            if place.access_mode == "continuous" and len(place.windows) == 1:
                earliest = self.model.new_int_var(0, 1439, f"earliest_start_{place.id}")
                self.earliest_start_vars[i] = earliest
                self.model.add_max_equality(earliest, [v.arrival[i], place.open_minutes])
                self.model.add(v.start[i] == earliest).only_enforce_if(v.visit[i])
                self.model.add(end <= place.close_minutes).only_enforce_if(v.visit[i])
            else:
                self.add_visit_slots(i, place)
            if place.last_admission_minutes is not None:
                self.model.add(v.start[i] <= place.last_admission_minutes).only_enforce_if(v.visit[i])
            self.model.add(v.arrival[i] == departure).only_enforce_if(v.visit[i].Not())
            self.model.add(v.start[i] == departure).only_enforce_if(v.visit[i].Not())

        for (i, j), chosen in v.arc.items():
            travel = self.travel_minutes[self.node_ids[i]][self.node_ids[j]]
            if i == 0:
                self.model.add(v.arrival[j] == departure + travel).only_enforce_if(chosen)
            elif j == 0:
                # Tách giờ quay về khỏi giờ xuất phát để tránh vòng thời gian bất khả thi.
                self.model.add(v.return_time == self.end_vars[i] + travel).only_enforce_if(chosen)
            else:
                self.model.add(v.arrival[j] == self.end_vars[i] + travel).only_enforce_if(chosen)
        self.model.add(v.return_time == departure).only_enforce_if(v.empty)

    def add_visit_slots(self, i: int, place: Place) -> None:
        v = self.variables
        slots = [self.model.new_bool_var(f"slot_{place.id}_{k}") for k in range(len(place.windows))]
        self.slot_vars[i] = slots
        self.model.add(sum(slots) == v.visit[i])
        # A later non-overlapping slot can only delay all subsequent stops. Use
        # it precisely when arrival is too late for every earlier usable slot.
        previous_latest = -1
        for k, (opens, closes) in enumerate(place.windows):
            chosen = slots[k]
            latest = closes - self.request.duration_for(place, k)
            if place.last_admission_minutes is not None:
                latest = min(latest, place.last_admission_minutes)
            if latest < opens:
                self.model.add(chosen == 0)
                continue
            self.model.add(v.arrival[i] > previous_latest).only_enforce_if(chosen)
            self.model.add(v.arrival[i] <= latest).only_enforce_if(chosen)
            if place.access_mode == "fixed_start":
                self.model.add(v.start[i] == opens).only_enforce_if(chosen)
                self.model.add(self.end_vars[i] == closes).only_enforce_if(chosen)
            else:
                self.model.add_max_equality(v.start[i], [v.arrival[i], opens]).only_enforce_if(chosen)
            previous_latest = latest

    def add_budget_constraint(self) -> None:
        """Bước 2c: tổng vé các điểm được chọn không vượt ngân sách."""
        charges = []
        groups = {}
        self.ticket_group_vars = {}
        for i, place in self.places.items():
            if place.ticket_group is None:
                charges.append(place.ticket_vnd * self.variables.visit[i])
            else:
                groups.setdefault(place.ticket_group, []).append(i)
        for group, members in groups.items():
            paid = self.model.new_bool_var(f"ticket_{group}")
            self.ticket_group_vars[group] = paid
            self.model.add_max_equality(paid, [self.variables.visit[i] for i in members])
            charges.append(self.places[members[0]].ticket_vnd * paid)
        self.model.add(sum(charges) <= self.request.budget_vnd)

    def add_travel_constraint(self) -> None:
        """Bước 2d: giới hạn tùy chọn cho tổng di chuyển, gồm cả chiều về."""
        self.total_travel = sum(self.travel_minutes[self.node_ids[i]][self.node_ids[j]] * arc
                                for (i, j), arc in self.variables.arc.items())
        limit = self.request.max_travel_minutes
        if limit is not None:
            # T luôn <= H; chặn RHS tại H để cả giới hạn rất lớn cũng an toàn.
            self.model.add(self.total_travel <= min(limit, self.horizon))

    def set_objective(self) -> None:
        """Bước 3: tối đa tổng điểm hữu ích, rồi tối thiểu tổng phút di chuyển.

        u_i = 1 + số sở thích khớp. W = H, với H là thời lượng chuyến đi.
        Maximize W * sum(u_i * x_i) - sum(travel_ij * y_ij).
        Mỗi lượt ghé mất ít nhất 1 phút, tuyến rỗng đi 0 phút. Do đó T <= H - 1.
        Thêm 1 điểm luôn có lợi hơn mọi mức tiết kiệm thời gian di chuyển.
        """
        self.total_utility = sum(self.utility[i] * x for i, x in self.variables.visit.items())
        self.objective = self.utility_weight * self.total_utility - self.total_travel
        self.model.maximize(self.objective)

    def build_model(self) -> cp_model.CpModel:
        """Ghép các phần mô hình; có thể gọi lại an toàn để tạo một model mới."""
        self.model = cp_model.CpModel()
        self.variables = self.create_variables()
        self.add_route_constraints()
        self.add_time_constraints()
        self.add_budget_constraint()
        self.add_travel_constraint()
        self.set_objective()
        return self.model

    def solve(self, time_limit_seconds: float = 10.0, *,
              add_hint: Callable[["DayTripPlanner"], object] | None = None) -> TripPlan:
        """Bước 4: giải và phân biệt rõ OPTIMAL, FEASIBLE, UNKNOWN."""
        if (type(time_limit_seconds) not in (int, float) or not math.isfinite(time_limit_seconds)
                or time_limit_seconds <= 0):
            raise InputError("Giới hạn giải phải là số giây hữu hạn lớn hơn 0.")
        model = self.build_model()
        if add_hint is not None:
            add_hint(self)
        model_error = model.validate()
        if model_error:
            raise SolverError(f"Mô hình CP-SAT không hợp lệ: {model_error}")
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(time_limit_seconds)
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = 0
        status = solver.solve(model)
        if status in (cp_model.MODEL_INVALID, cp_model.INFEASIBLE):
            raise SolverError(f"Solver trả {solver.status_name(status)}; cần kiểm tra mô hình vì lịch rỗng luôn được phép.")
        return self.extract_plan(solver, status)

    def extract_plan(self, solver: cp_model.CpSolver, status) -> TripPlan:
        """Bước 5: đọc tuyến và thời gian trực tiếp từ nghiệm CP-SAT."""
        has_solution = status in (cp_model.OPTIMAL, cp_model.FEASIBLE)
        info = SolverInfo(
            status=solver.status_name(status),
            total_utility=solver.value(self.total_utility) if has_solution else None,
            objective_value=solver.value(self.objective) if has_solution else None,
            utility_weight=self.utility_weight,
            wall_time_seconds=solver.wall_time,
            best_objective_bound=solver.best_objective_bound if has_solution else None,
        )
        if not has_solution:
            return TripPlan("unknown", (), self.request.start_minutes, 0, 0,
                            "Solver chưa tìm được nghiệm trong giới hạn tìm kiếm; chưa thể kết luận bất khả thi.", info)

        v = self.variables
        if solver.value(v.empty):
            proven_empty = status == cp_model.OPTIMAL
            reason = ("Đã chứng minh không có lịch tham quan không rỗng thỏa các ràng buộc."
                      if proven_empty else "Mới tìm thấy lịch rỗng; chưa kết luận có thể ghé địa điểm nào hay không.")
            return TripPlan("no_feasible_plan" if proven_empty else "unknown", (),
                            self.request.start_minutes, 0, 0, reason, info)

        successors = {i: j for (i, j), arc in v.arc.items() if solver.value(arc)}
        stops = []
        paid_groups = set()
        node = successors[0]
        while node != 0:
            place = self.places[node]
            stops.append(Stop(place.id, place.name, solver.value(v.arrival[node]),
                              solver.value(v.start[node]), solver.value(self.end_vars[node]),
                              place.charge_ticket(paid_groups)))
            node = successors[node]
        return TripPlan("ok", tuple(stops), solver.value(v.return_time),
                        sum(stop.ticket_vnd for stop in stops), solver.value(self.total_travel),
                        solver=info)


def plan_trip(request: TripRequest, places: list[Place], travel_minutes: TravelMatrix,
              *, time_limit_seconds: float = 10.0,
              add_hint: Callable[[DayTripPlanner], object] | None = None) -> TripPlan:
    """Hàm gọi core: dữ liệu vào → mô hình CP-SAT → kết quả kèm trạng thái solver."""
    return DayTripPlanner(request, places, travel_minutes).solve(time_limit_seconds, add_hint=add_hint)
