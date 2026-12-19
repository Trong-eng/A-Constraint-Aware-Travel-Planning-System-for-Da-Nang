"""Fetch one local day of real hourly precipitation probabilities from Open-Meteo."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from threading import Lock
from time import monotonic
from zoneinfo import ZoneInfo

import httpx

from travel_planner.models import InputError


URL = "https://api.open-meteo.com/v1/forecast"
TIMEZONE = ZoneInfo("Asia/Ho_Chi_Minh")
CACHE_SECONDS = 15 * 60


class ForecastError(RuntimeError):
    """The provider could not supply an intact forecast. Never substitute dry weather."""


@dataclass(frozen=True)
class Forecast:
    fetched_at: str
    hourly_by_id: dict[str, tuple[int, ...]]


def local_today():
    return datetime.now(TIMEZONE).date()


def date_limits(today, catalog_min):
    # Forecast API accepts 16 days including today. The last hour of D needs D+1 at 00:00.
    return max(date.fromisoformat(catalog_min), today - timedelta(days=92)), today + timedelta(days=14)


def _decode(rows, locations, day):
    if not isinstance(rows, list) or len(rows) != len(locations):
        raise ForecastError("Open-Meteo chưa trả đủ địa điểm. Vui lòng thử lại.")
    # A reading stamped 11:00 represents 10:00–11:00, not 11:00–12:00.
    # Read exactly 01:00 on the visit date through 00:00 the following day.
    midnight = datetime.combine(day, datetime.min.time())
    expected = [(midnight + timedelta(hours=h)).isoformat(timespec="minutes") for h in range(1, 25)]
    hourly_by_id = {}
    for index, ((pid, lat, lng), row) in enumerate(zip(locations, rows, strict=True)):
        # Model grid centres can differ from the requested attraction coordinates.
        # Open-Meteo omits location_id for the first row (index zero).
        if (row.get("location_id", 0) != index or row["utc_offset_seconds"] != 7 * 3600
                or row["timezone"] != TIMEZONE.key or row["hourly_units"]["precipitation_probability"] != "%"
                or abs(row["latitude"] - lat) > 0.3 or abs(row["longitude"] - lng) > 0.3):
            raise ForecastError("Dự báo sai vị trí, múi giờ hoặc đơn vị. Vui lòng thử lại.")
        times = row["hourly"]["time"]
        values = row["hourly"]["precipitation_probability"]
        if not isinstance(times, list) or not isinstance(values, list) or len(times) != len(values):
            raise ForecastError("Không đọc được dữ liệu từng giờ của Open-Meteo.")
        by_time = dict(zip(times, values, strict=True))
        hours = tuple(by_time.get(t) for t in expected)
        if len(by_time) != len(times) or any(type(v) is not int or not 0 <= v <= 100 for v in hours):
            raise ForecastError("Chưa có đủ xác suất mưa trong ngày này. Hãy đổi ngày hoặc thử lại sau.")
        hourly_by_id[pid] = hours
    return hourly_by_id


def _download(day, locations):
    params = {
        "latitude": ",".join(f"{lat:.6f}" for _, lat, _ in locations),
        "longitude": ",".join(f"{lng:.6f}" for _, _, lng in locations),
        "timezone": TIMEZONE.key, "hourly": "precipitation_probability",
        "start_date": day.isoformat(), "end_date": (day + timedelta(days=1)).isoformat(),
    }
    try:
        response = httpx.get(URL, params=params, timeout=12)
        if response.status_code == 429:
            raise ForecastError("Open-Meteo đang giới hạn lượt tra cứu. Hãy thử lại sau ít phút.")
        response.raise_for_status()
        data = _decode(response.json(), locations, day)
    except httpx.HTTPError as exc:
        raise ForecastError("Không tải được dự báo Open-Meteo. Hãy kiểm tra kết nối và thử lại.") from exc
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ForecastError("Dữ liệu dự báo không hợp lệ. Chưa thể lập lịch, vui lòng thử lại.") from exc
    return Forecast(datetime.now(TIMEZONE).isoformat(timespec="seconds"), data)


# Small in-process cache per local date and exact catalogue. Never serve expired or partial data.
_cache = {}
_lock = Lock()


def get_weather(visit_date, catalog):
    day = date.fromisoformat(visit_date)
    first, last = date_limits(local_today(), catalog["min_date"])
    if not first <= day <= last:
        raise InputError(f"Hãy chọn ngày từ {first:%d/%m/%Y} đến {last:%d/%m/%Y} để có dữ liệu thời tiết.")
    locations = tuple((p["id"], p["lat"], p["lng"]) for p in catalog["places"] if not p["origin_only"])
    key = day, locations
    with _lock:
        now = monotonic()
        for expired in [k for k, (deadline, _) in _cache.items() if deadline <= now]:
            del _cache[expired]
        if key not in _cache:
            forecast = _download(day, locations)
            _cache[key] = monotonic() + CACHE_SECONDS, forecast
        return _cache[key][1]
