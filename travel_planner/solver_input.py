"""Prepare the three native solver inputs from a date-scoped catalog."""

from data_pipeline.catalog.visit import _date, _solver_candidate, _ticket_groups, _validate_ticket, _visit_windows
from data_pipeline.routing.matrix import export_solver

from .models import InputError, Place, TravelMatrix, TripRequest, validate_inputs


METHODS = {"osrm": "osrm_minutes", "estimated": "estimated_minutes"}


def _candidate_inputs(catalog, duration):
    eligible = [row for row in catalog["places"] if row["solver_eligible"]]
    candidates = catalog["solver_candidates"]
    if [candidate["id"] for candidate in candidates] != [row["place_id"] for row in eligible]:
        raise InputError("Thứ tự hoặc mã điểm đủ điều kiện không khớp danh mục.")

    version = catalog.get("format", 1)
    if version not in (1, 2):
        raise InputError("Phiên bản danh mục không được hỗ trợ.")
    checked_on = _date(catalog["case"]["checked_on"])
    groups = _ticket_groups({row["place_id"]: row["ticket"] for row in catalog["places"]})
    places = []
    for row, candidate in zip(eligible, candidates, strict=True):
        ticket, hours = row["ticket"], row["hours"]
        _validate_ticket(ticket, checked_on)
        windows = _visit_windows(hours, checked_on)
        if ticket["status"] != "known" or not windows:
            raise InputError(f"{row['place_id']}: giá vé hoặc giờ mở cửa chưa đủ điều kiện.")
        expected = _solver_candidate(row, windows, groups.get(row["place_id"]))
        if version == 1:
            # Replay pinned catalogs whose one-window candidates closed no later than 23:59.
            if len(windows) != 1 or hours.get("access_mode") == "fixed_start" or ticket.get("included_in"):
                raise InputError(f"{row['place_id']}: điểm không phù hợp phiên bản danh mục.")
            expected.pop("ticket_group", None)
            if expected["close"] == "24:00":
                expected["close"] = "23:59"
        if candidate != expected:
            raise InputError(f"{row['place_id']}: thông tin đầu vào không khớp căn cứ trong danh mục.")
        if hours.get("access_mode") == "fixed_start":
            places.append(dict(candidate))
        else:
            places.append({**candidate, "visit_minutes": duration})
    return places


def parse_request(request_data: dict) -> TripRequest:
    """Validate a request before acquiring its travel data."""
    if not isinstance(request_data, dict):
        raise InputError("Yêu cầu phải là một JSON object.")
    duration = request_data.get("visit_minutes")
    if type(duration) is not int or duration <= 0:
        raise InputError("visit_minutes của yêu cầu phải là số nguyên dương.")
    try:
        _date(request_data.get("visit_date"))
    except ValueError as error:
        raise InputError("visit_date của yêu cầu phải là ngày theo định dạng YYYY-MM-DD.") from error
    return TripRequest.from_dict(request_data)


def prepare_solver_input(
    request_data: dict, catalog: dict, matrix: dict, method: str,
) -> tuple[dict, list[dict], TravelMatrix]:
    """Return request.json, places.json and travel_minutes.json payloads in native format."""
    if not isinstance(method, str) or method not in METHODS:
        raise InputError("Phương pháp di chuyển phải là osrm hoặc estimated.")

    request = parse_request(request_data)
    try:
        catalog_date = _date(catalog["case"]["visit_date"])
        if request_data["visit_date"] != catalog_date.isoformat():
            raise InputError("Ngày đi không khớp ngày đã xác minh trong danh mục.")
        if request.origin_id != catalog["origin_id"] or request.origin_id != matrix["origin_id"]:
            raise InputError("Điểm xuất phát không khớp danh mục hoặc ma trận di chuyển.")
        if matrix["node_ids"] != [request.origin_id, *(row["place_id"] for row in catalog["places"])]:
            raise InputError("Thứ tự địa điểm trong danh mục và ma trận di chuyển không khớp.")

        places = _candidate_inputs(catalog, request_data["visit_minutes"])
        selected_ids = [request.origin_id, *(place["id"] for place in places)]
        horizon = request.end_minutes - request.start_minutes
        travel_minutes = export_solver(matrix, horizon, selected_ids)[METHODS[method]]
        validate_inputs(request, [Place.from_dict(place) for place in places], travel_minutes)
    except InputError:
        raise
    except (KeyError, TypeError, ValueError, IndexError) as error:
        raise InputError(f"Không chuẩn bị được dữ liệu cho bộ giải. {error}") from error
    return request_data.copy(), places, travel_minutes
