"""Schema lịch theo ngày; lịch tuần có nhiều cửa sổ và ngoại lệ ngày cụ thể."""

from dataclasses import dataclass, field
from datetime import date
import re

from models import (InputError, SolverInfo, Stop, _integer, _require_fields,
                    _tags, _text, format_time, parse_time)

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def checked_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise InputError("Ngày phải có định dạng YYYY-MM-DD.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise InputError(f"Ngày không hợp lệ: {value}.") from exc


@dataclass(frozen=True)
class TripDay:
    date: str
    start_minutes: int
    end_minutes: int

    def __post_init__(self):
        checked_date(self.date)
        _integer(self.start_minutes, "start", maximum=1439)
        _integer(self.end_minutes, "end", maximum=1439)
        if self.start_minutes >= self.end_minutes:
            raise InputError("Mỗi ngày phải có giờ kết thúc sau giờ bắt đầu, không qua đêm.")

    @classmethod
    def from_dict(cls, data):
        _require_fields(data, ("date", "start", "end"))
        return cls(data["date"], parse_time(data["start"]), parse_time(data["end"]))


@dataclass(frozen=True)
class MultiDayRequest:
    origin_id: str
    days: tuple[TripDay, ...]
    budget_vnd: int
    interests: tuple[str, ...]
    max_travel_minutes: int | None = None

    def __post_init__(self):
        _text(self.origin_id, "origin_id")
        _integer(self.budget_vnd, "budget_vnd")
        if self.max_travel_minutes is not None:
            _integer(self.max_travel_minutes, "max_travel_minutes")
        object.__setattr__(self, "interests", _tags(self.interests, "interests"))
        if (not isinstance(self.days, (tuple, list)) or not self.days
                or not all(isinstance(day, TripDay) for day in self.days)):
            raise InputError("days phải chứa ít nhất một TripDay.")
        days = tuple(self.days)
        if any(a.date >= b.date for a, b in zip(days, days[1:])):
            raise InputError("Ngày phải duy nhất và tăng theo thứ tự thời gian.")
        object.__setattr__(self, "days", days)

    @classmethod
    def from_dict(cls, data):
        _require_fields(data, ("origin_id", "days", "budget_vnd", "interests"))
        if not isinstance(data["days"], list):
            raise InputError("days phải là danh sách.")
        return cls(data["origin_id"], tuple(TripDay.from_dict(d) for d in data["days"]),
                   data["budget_vnd"], _tags(data["interests"], "interests"),
                   data.get("max_travel_minutes"))


def checked_windows(windows):
    if not isinstance(windows, (list, tuple)):
        raise InputError("Cửa sổ mở cửa phải là danh sách; [] nghĩa là đóng cửa.")
    output = []
    for pair in windows:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise InputError("Mỗi cửa sổ phải có hai mốc mở/đóng.")
        start, end = pair
        _integer(start, "open", maximum=1439)
        _integer(end, "close", maximum=1439)
        if start >= end or (output and output[-1][1] > start):
            raise InputError("Cửa sổ phải tăng, không giao nhau và không qua đêm.")
        output.append((start, end))
    return tuple(output)


def parse_windows(windows):
    if not isinstance(windows, list):
        raise InputError("Cửa sổ mở cửa JSON phải là danh sách.")
    parsed = []
    for pair in windows:
        if not isinstance(pair, list) or len(pair) != 2:
            raise InputError("Cửa sổ JSON phải là [HH:MM, HH:MM].")
        parsed.append((parse_time(pair[0]), parse_time(pair[1])))
    return checked_windows(parsed)


@dataclass(frozen=True)
class ScheduledPlace:
    id: str
    name: str
    tags: tuple[str, ...]
    visit_minutes: int
    ticket_vnd: int
    opening_hours: dict[str, tuple[tuple[int, int], ...]]
    date_overrides: dict[str, tuple[tuple[int, int], ...]] = field(default_factory=dict)

    def __post_init__(self):
        _text(self.id, "id")
        _text(self.name, "name")
        object.__setattr__(self, "tags", _tags(self.tags, "tags"))
        _integer(self.visit_minutes, "visit_minutes", minimum=1)
        _integer(self.ticket_vnd, "ticket_vnd")
        if not isinstance(self.opening_hours, dict) or set(self.opening_hours) != set(WEEKDAYS):
            raise InputError("opening_hours phải khai đủ mon…sun, dùng [] cho ngày đóng.")
        if not isinstance(self.date_overrides, dict):
            raise InputError("date_overrides phải là object.")
        hours = {key: checked_windows(value) for key, value in self.opening_hours.items()}
        overrides = {}
        for key, value in self.date_overrides.items():
            checked_date(key)
            overrides[key] = checked_windows(value)
        object.__setattr__(self, "opening_hours", hours)
        object.__setattr__(self, "date_overrides", overrides)

    def windows_on(self, day):
        parsed = checked_date(day)
        return self.date_overrides.get(day, self.opening_hours[WEEKDAYS[parsed.weekday()]])

    @classmethod
    def from_dict(cls, data):
        _require_fields(data, ("id", "name", "tags", "visit_minutes", "ticket_vnd", "opening_hours"))
        hours, overrides = data["opening_hours"], data.get("date_overrides", {})
        if not isinstance(hours, dict) or not isinstance(overrides, dict):
            raise InputError("opening_hours và date_overrides phải là object.")
        return cls(data["id"], data["name"], _tags(data["tags"], "tags"),
                   data["visit_minutes"], data["ticket_vnd"],
                   {key: parse_windows(value) for key, value in hours.items()},
                   {key: parse_windows(value) for key, value in overrides.items()})


@dataclass(frozen=True)
class DailyPlan:
    date: str
    stops: tuple[Stop, ...]
    return_minutes: int
    total_cost_vnd: int
    total_travel_minutes: int

    def to_dict(self):
        return {"date": self.date, "status": "ok" if self.stops else "empty_day",
                "stops": [stop.to_dict() for stop in self.stops],
                "return_time": format_time(self.return_minutes),
                "total_cost_vnd": self.total_cost_vnd,
                "total_travel_minutes": self.total_travel_minutes}


@dataclass(frozen=True)
class MultiDayPlan:
    status: str
    days: tuple[DailyPlan, ...]
    total_cost_vnd: int
    total_travel_minutes: int
    solver: SolverInfo
    reason: str | None = None

    def to_dict(self):
        return {"status": self.status, "days": [day.to_dict() for day in self.days],
                "total_cost_vnd": self.total_cost_vnd,
                "total_travel_minutes": self.total_travel_minutes,
                "solver": self.solver.to_dict(), "reason": self.reason}


def validate_multiday_inputs(request, places, travel_minutes):
    if not isinstance(request, MultiDayRequest):
        raise InputError("request phải là MultiDayRequest.")
    if not isinstance(places, (list, tuple)) or not all(isinstance(p, ScheduledPlace) for p in places):
        raise InputError("places phải là danh sách ScheduledPlace.")
    ids = [request.origin_id] + [p.id for p in places]
    if len(set(ids)) != len(ids):
        raise InputError("ID địa điểm phải duy nhất và khác origin_id.")
    if not isinstance(travel_minutes, dict):
        raise InputError("Bảng di chuyển phải là object.")
    for source in ids:
        if not isinstance(travel_minutes.get(source), dict):
            raise InputError(f"Thiếu hàng di chuyển {source}.")
        for dest in ids:
            if dest not in travel_minutes[source]:
                raise InputError(f"Thiếu thời gian di chuyển {source} -> {dest}.")
            value = _integer(travel_minutes[source][dest], f"travel {source} -> {dest}")
            if source == dest and value != 0:
                raise InputError("Đường chéo ma trận phải bằng 0.")
