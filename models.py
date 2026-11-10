"""Các kiểu dữ liệu của core. Thời gian nội bộ là số phút từ 00:00."""

from dataclasses import dataclass
import re


class InputError(ValueError):
    """Dữ liệu đầu vào thiếu hoặc không phù hợp với chuyến đi một ngày."""


def _integer(value, field, minimum=0, maximum=None):
    if type(value) is not int or value < minimum:
        raise InputError(f"{field} phải là số nguyên >= {minimum}.")
    if maximum is not None and value > maximum:
        raise InputError(f"{field} phải <= {maximum}.")
    return value


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise InputError(f"{field} phải là chuỗi không rỗng.")
    return value


def _tags(value, field):
    if not isinstance(value, (list, tuple)):
        raise InputError(f"{field} phải là danh sách chuỗi.")
    return tuple(_text(tag, field) for tag in value)


def _require_fields(data, fields):
    if not isinstance(data, dict):
        raise InputError("Dữ liệu phải là một JSON object.")
    missing = set(fields) - data.keys()
    if missing:
        raise InputError(f"Thiếu trường: {', '.join(sorted(missing))}.")


def parse_time(value: str) -> int:
    """Chuyển HH:MM trong cùng một ngày thành số phút; không nhận 24:00."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-2][0-9]:[0-5][0-9]", value):
        raise InputError("Giờ phải có định dạng HH:MM, từ 00:00 đến 23:59.")
    hours, minutes = map(int, value.split(":"))
    return _integer(hours * 60 + minutes, "Thời gian", maximum=1439)


def format_time(minutes: int) -> str:
    _integer(minutes, "Thời gian", maximum=1439)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


@dataclass(frozen=True)
class TripRequest:
    origin_id: str
    start_minutes: int
    end_minutes: int
    budget_vnd: int
    interests: tuple[str, ...]
    max_travel_minutes: int | None = None

    def __post_init__(self):
        _text(self.origin_id, "origin_id")
        _integer(self.start_minutes, "start", maximum=1439)
        _integer(self.end_minutes, "end", maximum=1439)
        if self.start_minutes >= self.end_minutes:
            raise InputError("Giờ kết thúc phải sau giờ bắt đầu trong cùng ngày.")
        _integer(self.budget_vnd, "budget_vnd")
        if self.max_travel_minutes is not None:
            _integer(self.max_travel_minutes, "max_travel_minutes")
        object.__setattr__(self, "interests", _tags(self.interests, "interests"))

    @classmethod
    def from_dict(cls, data: dict) -> "TripRequest":
        _require_fields(data, ("origin_id", "start", "end", "budget_vnd", "interests"))
        return cls(data["origin_id"], parse_time(data["start"]), parse_time(data["end"]),
                   data["budget_vnd"], _tags(data["interests"], "interests"),
                   data.get("max_travel_minutes"))


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    tags: tuple[str, ...]
    open_minutes: int
    close_minutes: int
    visit_minutes: int
    ticket_vnd: int

    def __post_init__(self):
        _text(self.id, "id")
        _text(self.name, "name")
        object.__setattr__(self, "tags", _tags(self.tags, "tags"))
        _integer(self.open_minutes, "open", maximum=1439)
        _integer(self.close_minutes, "close", maximum=1439)
        if self.open_minutes >= self.close_minutes:
            raise InputError("Giờ đóng cửa phải sau giờ mở cửa trong cùng ngày.")
        _integer(self.visit_minutes, "visit_minutes", minimum=1)
        _integer(self.ticket_vnd, "ticket_vnd")

    @classmethod
    def from_dict(cls, data: dict) -> "Place":
        _require_fields(data, ("id", "name", "tags", "open", "close",
                               "visit_minutes", "ticket_vnd"))
        return cls(data["id"], data["name"], _tags(data["tags"], "tags"),
                   parse_time(data["open"]), parse_time(data["close"]),
                   data["visit_minutes"], data["ticket_vnd"])


@dataclass(frozen=True)
class Stop:
    place_id: str
    name: str
    arrival_minutes: int
    start_minutes: int
    end_minutes: int
    ticket_vnd: int

    def to_dict(self) -> dict:
        return {
            "place_id": self.place_id, "name": self.name,
            "arrival": format_time(self.arrival_minutes),
            "start": format_time(self.start_minutes),
            "end": format_time(self.end_minutes), "ticket_vnd": self.ticket_vnd,
        }


@dataclass(frozen=True)
class SolverInfo:
    """Thông tin giải tối ưu; FEASIBLE không đồng nghĩa với OPTIMAL."""

    status: str
    total_utility: int | None
    objective_value: int | None
    utility_weight: int
    wall_time_seconds: float
    best_objective_bound: float | None = None

    def to_dict(self) -> dict:
        return {
            "name": "OR-Tools CP-SAT", "status": self.status,
            "optimal": self.status == "OPTIMAL", "total_utility": self.total_utility,
            "objective_value": self.objective_value, "utility_weight": self.utility_weight,
            "wall_time_seconds": self.wall_time_seconds,
            "best_objective_bound": self.best_objective_bound,
        }


@dataclass(frozen=True)
class TripPlan:
    status: str
    stops: tuple[Stop, ...]
    return_minutes: int
    total_cost_vnd: int
    total_travel_minutes: int
    reason: str | None = None
    solver: SolverInfo | None = None

    def to_dict(self) -> dict:
        output = {
            "status": self.status, "reason": self.reason,
            "stops": [stop.to_dict() for stop in self.stops],
            "return_time": format_time(self.return_minutes),
            "total_cost_vnd": self.total_cost_vnd,
            "total_travel_minutes": self.total_travel_minutes,
        }
        if self.solver is not None:
            output["solver"] = self.solver.to_dict()
        return output


TravelMatrix = dict[str, dict[str, int]]


def validate_inputs(request: TripRequest, places: list[Place],
                    travel_minutes: TravelMatrix) -> None:
    """Kiểm tra ID và đủ thời gian di chuyển cho mọi cặp, kể cả chiều về."""
    if not isinstance(request, TripRequest):
        raise InputError("request phải là TripRequest.")
    if not isinstance(places, (list, tuple)) or not all(isinstance(p, Place) for p in places):
        raise InputError("places phải là danh sách Place.")
    ids = [request.origin_id] + [place.id for place in places]
    if len(set(ids)) != len(ids):
        raise InputError("ID địa điểm phải duy nhất và khác origin_id.")
    if not isinstance(travel_minutes, dict):
        raise InputError("Bảng di chuyển phải là JSON object.")
    for source in ids:
        row = travel_minutes.get(source)
        if not isinstance(row, dict):
            raise InputError(f"Thiếu hàng di chuyển: {source}.")
        for destination in ids:
            if destination not in row:
                raise InputError(f"Thiếu thời gian di chuyển: {source} -> {destination}.")
            _integer(row[destination], f"Di chuyển {source} -> {destination}")
            if source == destination and row[destination] != 0:
                raise InputError("Thời gian di chuyển từ một điểm đến chính nó phải bằng 0.")
