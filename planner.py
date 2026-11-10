"""Mô hình chọn điểm và xếp lịch một ngày bằng OR-Tools CP-SAT.

Đọc theo thứ tự: create_variables → các add_* → set_objective → solve.
Ký hiệu và công thức để trình bày với mentor nằm trong docs/MENTOR.md.
"""

from dataclasses import dataclass
import math

from ortools.sat.python import cp_model

from models import (InputError, Place, SolverInfo, Stop, TravelMatrix, TripPlan,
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
        self.node_ids = [request.origin_id] + [p.id for p in self.places.values()]
        self.travel_minutes = travel_minutes
        self.horizon = request.end_minutes - request.start_minutes
        self.utility_weight = self.horizon + 1
        self.utility = {
            i: 1 + len(set(request.interests).intersection(place.tags))
            for i, place in self.places.items()
        }
        self.check_integer_ranges()

    def check_integer_ranges(self) -> None:
        """CP-SAT dùng số nguyên 64 bit; chặn hệ số quá lớn trước khi dựng model."""
        # Chừa khoảng an toàn cho tổng hệ số và các biểu thức trung gian.
        safe_limit = (1 << 60) - 1
        values = [
            self.request.budget_vnd,
            sum(p.ticket_vnd for p in self.places.values()),
            sum(p.visit_minutes for p in self.places.values()),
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
        for i, place in self.places.items():
            # Biến phụ tính max ngay cả khi i không được chọn, nên miền phải đủ rộng.
            earliest_start = self.model.new_int_var(0, 1439, f"earliest_start_{place.id}")
            self.model.add_max_equality(earliest_start, [v.arrival[i], place.open_minutes])
            self.model.add(v.start[i] == earliest_start).only_enforce_if(v.visit[i])
            self.model.add(v.start[i] + place.visit_minutes <= place.close_minutes).only_enforce_if(v.visit[i])
            self.model.add(v.arrival[i] == departure).only_enforce_if(v.visit[i].Not())
            self.model.add(v.start[i] == departure).only_enforce_if(v.visit[i].Not())

        for (i, j), chosen in v.arc.items():
            travel = self.travel_minutes[self.node_ids[i]][self.node_ids[j]]
            if i == 0:
                self.model.add(v.arrival[j] == departure + travel).only_enforce_if(chosen)
            elif j == 0:
                # Tách giờ quay về khỏi giờ xuất phát để tránh vòng thời gian bất khả thi.
                self.model.add(v.return_time == v.start[i] + self.places[i].visit_minutes + travel).only_enforce_if(chosen)
            else:
                self.model.add(v.arrival[j] == v.start[i] + self.places[i].visit_minutes + travel).only_enforce_if(chosen)
        self.model.add(v.return_time == departure).only_enforce_if(v.empty)

    def add_budget_constraint(self) -> None:
        """Bước 2c: tổng vé các điểm được chọn không vượt ngân sách."""
        cost = sum(p.ticket_vnd * self.variables.visit[i] for i, p in self.places.items())
        self.model.add(cost <= self.request.budget_vnd)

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

        u_i = 1 + số sở thích khớp. W = H + 1, với H là thời lượng chuyến đi.
        Maximize W * sum(u_i * x_i) - sum(travel_ij * y_ij).
        Mọi tuyến hợp lệ có travel <= H nên 1 điểm luôn quan trọng hơn tiết kiệm thời gian.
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

    def solve(self, time_limit_seconds: float = 10.0) -> TripPlan:
        """Bước 4: giải và phân biệt rõ OPTIMAL, FEASIBLE, UNKNOWN."""
        if (type(time_limit_seconds) not in (int, float) or not math.isfinite(time_limit_seconds)
                or time_limit_seconds <= 0):
            raise InputError("Giới hạn giải phải là số giây hữu hạn lớn hơn 0.")
        model = self.build_model()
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
        node = successors[0]
        while node != 0:
            place = self.places[node]
            start = solver.value(v.start[node])
            stops.append(Stop(place.id, place.name, solver.value(v.arrival[node]),
                              start, start + place.visit_minutes, place.ticket_vnd))
            node = successors[node]
        return TripPlan("ok", tuple(stops), solver.value(v.return_time),
                        sum(stop.ticket_vnd for stop in stops), solver.value(self.total_travel),
                        solver=info)


def plan_trip(request: TripRequest, places: list[Place], travel_minutes: TravelMatrix,
              *, time_limit_seconds: float = 10.0) -> TripPlan:
    """Hàm gọi core: dữ liệu vào → mô hình CP-SAT → kết quả kèm trạng thái solver."""
    return DayTripPlanner(request, places, travel_minutes).solve(time_limit_seconds)
