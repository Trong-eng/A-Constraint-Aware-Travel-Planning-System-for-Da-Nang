"""Apply the hourly rain limit to opening hours before greedy search and CP-SAT."""

from dataclasses import replace

from .models import InputError, Place, TripPlan


RAIN_THRESHOLD = 50


def _check_hourly(hourly: tuple[int, ...]) -> None:
    if (not isinstance(hourly, (tuple, list)) or len(hourly) != 24
            or any(type(value) is not int or not 0 <= value <= 100 for value in hourly)):
        raise InputError("Cần đủ 24 xác suất mưa theo giờ, mỗi giá trị là số nguyên từ 0 đến 100.")


def peak_probability(hourly: tuple[int, ...], start: int, end: int) -> int:
    """Peak over [start, end). Entry h covers the local hour beginning at h:00."""
    _check_hourly(hourly)
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= 1440:
        raise InputError("Khoảng thời gian tham quan không hợp lệ.")
    return max(hourly[start // 60:(end + 59) // 60])


def weather_windows(place: Place, hourly: tuple[int, ...], visit_minutes: int) -> tuple[tuple[int, int], ...]:
    """Intersect each original interval with dry hours, keeping shows indivisible."""
    if place.environment is None:
        raise InputError(f"Thiếu phân loại trong nhà hay ngoài trời cho {place.name}.")
    if place.environment == "indoor":
        return place.windows
    _check_hourly(hourly)
    if type(visit_minutes) is not int or visit_minutes < 1:
        raise InputError("Thời lượng tham quan phải là số phút dương.")

    windows = []
    cutoff = place.last_admission_minutes
    for opens, closes in place.windows:
        if cutoff is not None and opens > cutoff:
            break
        if place.access_mode == "fixed_start":
            if peak_probability(hourly, opens, closes) <= RAIN_THRESHOLD:
                windows.append((opens, closes))
            continue

        # Split only on wet hours. Adjacent safe hours can fit a single long visit.
        start = opens
        for hour in range(opens // 60, (closes + 59) // 60):
            if hourly[hour] > RAIN_THRESHOLD:
                end = hour * 60
                if start + visit_minutes <= end and (cutoff is None or start <= cutoff):
                    windows.append((start, end))
                start = end + 60
        if start + visit_minutes <= closes and (cutoff is None or start <= cutoff):
            windows.append((start, closes))
    return tuple(windows)


def apply_weather(place: Place, hourly: tuple[int, ...], visit_minutes: int) -> Place | None:
    """Return an adjusted copy. Empty windows on Place itself would restore its default hours."""
    windows = weather_windows(place, hourly, visit_minutes)
    if not windows:
        return None
    if windows == place.windows:
        return place
    cutoff = place.last_admission_minutes
    if cutoff is not None:
        cutoff = min(cutoff, windows[-1][1])
    return replace(place, windows=windows, last_admission_minutes=cutoff)


def validate_weather(places: list[Place], hourly_by_id: dict[str, tuple[int, ...]], plan: TripPlan) -> list[str]:
    """Check actual stop times directly against the forecast, independent of filtered windows."""
    by_id = {p.id: p for p in places}
    errors = []
    for stop in plan.stops:
        place = by_id.get(stop.place_id)
        if place is None or place.environment is None:
            errors.append(f"weather: Thiếu phân loại địa điểm {stop.place_id}.")
            continue
        if place.environment == "indoor":
            continue
        try:
            peak = peak_probability(hourly_by_id.get(place.id, ()), stop.start_minutes, stop.end_minutes)
        except InputError as exc:
            errors.append(f"weather: {place.name}. {exc}")
            continue
        if peak > RAIN_THRESHOLD:
            errors.append(f"weather: {place.name} có giờ tham quan với xác suất mưa {peak}% vượt {RAIN_THRESHOLD}%.")
    return errors
