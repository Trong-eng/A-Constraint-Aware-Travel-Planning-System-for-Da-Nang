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


def _parse_closing(value: str) -> int:
    return 1440 if value == "24:00" else parse_time(value)


def format_time(minutes: int) -> str:
    _integer(minutes, "Thời gian", maximum=1439)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


ACCESS_MODES = ("continuous", "fixed_start")
ENVIRONMENTS = ("indoor", "outdoor", "mixed")


@dataclass(frozen=True)
class TripRequest:
    origin_id: str
    start_minutes: int
    end_minutes: int
    budget_vnd: int
    interests: tuple[str, ...]
    max_travel_minutes: int | None = None
    visit_minutes: int | None = None

    def __post_init__(self):
        _text(self.origin_id, "origin_id")
        _integer(self.start_minutes, "start", maximum=1439)
        _integer(self.end_minutes, "end", maximum=1439)
        if self.start_minutes >= self.end_minutes:
            raise InputError("Giờ kết thúc phải sau giờ bắt đầu trong cùng ngày.")
        _integer(self.budget_vnd, "budget_vnd")
        if self.max_travel_minutes is not None:
            _integer(self.max_travel_minutes, "max_travel_minutes")
        if self.visit_minutes is not None:
            _integer(self.visit_minutes, "visit_minutes", minimum=1)
        object.__setattr__(self, "interests", _tags(self.interests, "interests"))

    def duration_for(self, place: "Place", slot_index: int = 0) -> int:
        return place.slot_duration(slot_index, self.visit_minutes)

    @classmethod
    def from_dict(cls, data: dict) -> "TripRequest":
        _require_fields(data, ("origin_id", "start", "end", "budget_vnd", "interests"))
        visit_minutes = _integer(data["visit_minutes"], "visit_minutes", minimum=1) if "visit_minutes" in data else None
        return cls(data["origin_id"], parse_time(data["start"]), parse_time(data["end"]),
                   data["budget_vnd"], _tags(data["interests"], "interests"),
                   data.get("max_travel_minutes"), visit_minutes)


@dataclass(frozen=True)
class Place:
    id: str
    name: str
    tags: tuple[str, ...]
    open_minutes: int
    close_minutes: int
    visit_minutes: int
    ticket_vnd: int
    last_admission_minutes: int | None = None
    windows: tuple[tuple[int, int], ...] = ()
    access_mode: str = "continuous"
    ticket_group: str | None = None
    # Older evaluation snapshots have no classification and do not request weather.
    environment: str | None = None

    def __post_init__(self):
        _text(self.id, "id")
        _text(self.name, "name")
        object.__setattr__(self, "tags", _tags(self.tags, "tags"))
        if self.access_mode not in ACCESS_MODES:
            raise InputError("Kiểu khung giờ phải là continuous hoặc fixed_start.")
        if self.environment is not None and self.environment not in ENVIRONMENTS:
            raise InputError("environment phải là indoor, outdoor hoặc mixed.")
        if not self.windows:
            _integer(self.open_minutes, "open", maximum=1439)
            _integer(self.close_minutes, "close", maximum=1440)
            if self.open_minutes >= self.close_minutes:
                raise InputError("Giờ đóng cửa phải sau giờ mở cửa trong cùng ngày.")
            normalized = ((self.open_minutes, self.close_minutes),)
        else:
            if not isinstance(self.windows, (list, tuple)):
                raise InputError("Danh sách khung giờ không hợp lệ.")
            normalized_list = []
            previous_end = -1
            for interval in self.windows:
                if not isinstance(interval, (list, tuple)) or len(interval) != 2:
                    raise InputError("Mỗi khung giờ cần cặp [open, close].")
                opens, closes = interval
                _integer(opens, "open", maximum=1439)
                _integer(closes, "close", maximum=1440)
                if opens >= closes:
                    raise InputError("Giờ đóng cửa phải sau giờ mở cửa trong cùng ngày.")
                if opens < previous_end:
                    raise InputError("Các khung giờ phải có thứ tự và không chồng lấn.")
                normalized_list.append((opens, closes))
                previous_end = closes
            normalized = tuple(normalized_list)
            object.__setattr__(self, "open_minutes", normalized[0][0])
            object.__setattr__(self, "close_minutes", normalized[-1][1])
        object.__setattr__(self, "windows", normalized)
        _integer(self.visit_minutes, "visit_minutes", minimum=1)
        _integer(self.ticket_vnd, "ticket_vnd")
        if self.last_admission_minutes is not None:
            _integer(self.last_admission_minutes, "last_admission",
                     minimum=self.open_minutes, maximum=self.close_minutes)
        if self.ticket_group is not None:
            _text(self.ticket_group, "ticket_group")

    def charge_ticket(self, paid_groups: set[str]) -> int:
        """Record a shared ticket at the first stop using it."""
        if self.ticket_group is not None:
            if self.ticket_group in paid_groups:
                return 0
            paid_groups.add(self.ticket_group)
        return self.ticket_vnd

    def slot_duration(self, slot_index: int = 0, request_visit_minutes: int | None = None) -> int:
        if self.access_mode == "fixed_start":
            opens, closes = self.windows[slot_index]
            return closes - opens
        return self.visit_minutes if request_visit_minutes is None else request_visit_minutes

    def earliest_visit(self, arrival_minutes: int,
                       request_visit_minutes: int | None = None) -> tuple[int, int, int] | None:
        """Trả (chỉ số khung, giờ bắt đầu, giờ kết thúc) sớm nhất hợp lệ từ giờ đến."""
        if self.access_mode == "fixed_start":
            for index, (opens, closes) in enumerate(self.windows):
                if arrival_minutes > opens:
                    continue
                if self.last_admission_minutes is not None and opens > self.last_admission_minutes:
                    continue
                return index, opens, closes
            return None
        duration = self.slot_duration(0, request_visit_minutes)
        for index, (opens, closes) in enumerate(self.windows):
            start = max(arrival_minutes, opens)
            if self.last_admission_minutes is not None and start > self.last_admission_minutes:
                continue
            if start + duration <= closes:
                return index, start, start + duration
        return None

    @classmethod
    def from_dict(cls, data: dict, *, default_visit_minutes: int | None = None) -> "Place":
        if not isinstance(data, dict):
            raise InputError("Dữ liệu phải là một JSON object.")
        access_mode = data.get("access_mode", "continuous")
        if access_mode not in ACCESS_MODES:
            raise InputError("Kiểu khung giờ phải là continuous hoặc fixed_start.")
        has_windows = "windows" in data
        required = ("id", "name", "tags", "ticket_vnd") + (("windows",) if has_windows else ("open", "close"))
        if default_visit_minutes is None and access_mode != "fixed_start":
            required += ("visit_minutes",)
        _require_fields(data, required)
        if has_windows:
            raw_windows = data["windows"]
            if not isinstance(raw_windows, list) or not raw_windows:
                raise InputError("windows phải là danh sách không rỗng các cặp [open, close].")
            parsed_windows = []
            for interval in raw_windows:
                if not isinstance(interval, list) or len(interval) != 2:
                    raise InputError("Mỗi khung giờ cần cặp [open, close].")
                parsed_windows.append((parse_time(interval[0]), _parse_closing(interval[1])))
            windows = tuple(parsed_windows)
            open_minutes, close_minutes = windows[0][0], windows[-1][1]
            if "open" in data and parse_time(data["open"]) != open_minutes:
                raise InputError("open phải khớp giờ mở của khung đầu tiên trong windows.")
            if "close" in data and _parse_closing(data["close"]) != close_minutes:
                raise InputError("close phải khớp giờ đóng của khung cuối cùng trong windows.")
        else:
            open_minutes, close_minutes = parse_time(data["open"]), _parse_closing(data["close"])
            windows = ((open_minutes, close_minutes),)
        last_admission = data.get("last_admission")
        default_duration = (windows[0][1] - windows[0][0]) if access_mode == "fixed_start" else default_visit_minutes
        visit_minutes = data["visit_minutes"] if "visit_minutes" in data else default_duration
        return cls(data["id"], data["name"], _tags(data["tags"], "tags"),
                   open_minutes, close_minutes, visit_minutes, data["ticket_vnd"],
                   parse_time(last_admission) if last_admission is not None else None,
                   windows=windows, access_mode=access_mode, ticket_group=data.get("ticket_group"),
                   environment=data.get("environment"))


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
    group_prices = {}
    for place in places:
        if place.ticket_group is not None:
            previous_price = group_prices.setdefault(place.ticket_group, place.ticket_vnd)
            if place.ticket_vnd != previous_price:
                raise InputError(f"Nhóm vé {place.ticket_group} có giá vé không nhất quán.")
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
