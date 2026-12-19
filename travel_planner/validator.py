"""Kiểm chứng lịch bằng dữ liệu gốc; không gọi lại thuật toán chọn điểm."""

from .models import Place, Stop, TravelMatrix, TripPlan, TripRequest, validate_inputs


def validate_plan(request: TripRequest, places: list[Place],
                  travel_minutes: TravelMatrix, plan: TripPlan) -> list[str]:
    """Trả danh sách lỗi; [] nghĩa là lịch hợp lệ, không khẳng định tối ưu."""
    validate_inputs(request, places, travel_minutes)
    if not isinstance(plan, TripPlan) or not isinstance(plan.stops, (list, tuple)):
        return ["plan_type: Kết quả phải là TripPlan chứa danh sách điểm dừng."]
    totals = (plan.return_minutes, plan.total_cost_vnd, plan.total_travel_minutes)
    if any(type(value) is not int or value < 0 for value in totals) or plan.return_minutes > 1439:
        return ["plan_values: Giờ quay về và các tổng phải là số nguyên hợp lệ."]

    errors = []
    expected_status = "ok" if plan.stops else "no_feasible_plan"
    if plan.status != expected_status:
        errors.append("status: Trạng thái không khớp với số điểm được chọn.")
    if not plan.stops and (not isinstance(plan.reason, str) or not plan.reason.strip()):
        errors.append("reason: Lịch rỗng cần có lý do.")

    catalog = {place.id: place for place in places}
    seen = set()
    seen_ticket_groups = set()
    previous_id = request.origin_id
    previous_end = request.start_minutes
    total_cost = 0
    total_travel = 0
    for stop in plan.stops:
        if not isinstance(stop, Stop):
            return errors + ["stop_values: Điểm dừng phải là Stop."]
        times = (stop.arrival_minutes, stop.start_minutes, stop.end_minutes)
        if (any(type(value) is not int or not 0 <= value <= 1439 for value in times)
                or type(stop.ticket_vnd) is not int or stop.ticket_vnd < 0):
            return errors + ["stop_values: Giờ và tiền vé của điểm dừng không hợp lệ."]
        if not isinstance(stop.place_id, str) or stop.place_id not in catalog:
            return errors + ["unknown_place: Điểm dừng không có trong dữ liệu gốc."]

        place = catalog[stop.place_id]
        if place.id in seen:
            errors.append(f"duplicate: {place.id} được ghé nhiều lần.")
        seen.add(place.id)
        if stop.name != place.name:
            errors.append(f"name: Tên của {place.id} khác dữ liệu gốc.")
        expected_ticket = 0 if place.ticket_group in seen_ticket_groups else place.ticket_vnd
        if place.ticket_group is not None:
            seen_ticket_groups.add(place.ticket_group)
        if stop.ticket_vnd != expected_ticket:
            errors.append(f"ticket: Giá vé của {place.id} khác dữ liệu gốc.")

        # Tự tính lại từng chặng, không tin số tổng do planner trả về.
        travel = travel_minutes[previous_id][place.id]
        expected_arrival = previous_end + travel
        if stop.arrival_minutes != expected_arrival:
            errors.append(f"arrival: Giờ đến {place.id} chưa tính đúng di chuyển từ điểm trước.")
        if stop.start_minutes < max(expected_arrival, place.open_minutes):
            errors.append(f"start: Tham quan {place.id} trước khi đến hoặc trước giờ mở cửa.")
        if place.last_admission_minutes is not None and stop.start_minutes > place.last_admission_minutes:
            errors.append(f"last_admission: Bắt đầu tham quan {place.id} sau giờ ngừng nhận khách.")
        if place.access_mode == "fixed_start":
            show_end = next((closes for opens, closes in place.windows if stop.start_minutes == opens), None)
            if show_end is None:
                errors.append(f"closing: Tham quan {place.id} không đúng giờ diễn cố định.")
            elif stop.end_minutes != show_end:
                errors.append(f"duration: Thời lượng tham quan {place.id} không đúng.")
        else:
            if stop.end_minutes != stop.start_minutes + request.duration_for(place):
                errors.append(f"duration: Thời lượng tham quan {place.id} không đúng.")
            if not any(opens <= stop.start_minutes and stop.end_minutes <= closes for opens, closes in place.windows):
                errors.append(f"closing: Tham quan {place.id} nằm ngoài khung giờ mở cửa.")
        total_cost += expected_ticket
        total_travel += travel
        previous_id = place.id
        previous_end = stop.end_minutes

    return_travel = travel_minutes[previous_id][request.origin_id]
    expected_return = previous_end + return_travel
    total_travel += return_travel
    if total_cost > request.budget_vnd:
        errors.append("budget: Tổng tiền vé vượt ngân sách.")
    if request.max_travel_minutes is not None and total_travel > request.max_travel_minutes:
        errors.append("travel_limit: Tổng thời gian di chuyển vượt giới hạn yêu cầu.")
    if expected_return > request.end_minutes:
        errors.append("deadline: Không đủ thời gian quay lại điểm xuất phát.")
    if plan.return_minutes != expected_return:
        errors.append("return_time: Giờ quay về không khớp với chặng cuối.")
    if plan.total_cost_vnd != total_cost:
        errors.append("total_cost: Tổng tiền vé không khớp với dữ liệu gốc.")
    if plan.total_travel_minutes != total_travel:
        errors.append("total_travel: Tổng thời gian di chuyển chưa tính đủ các chặng.")
    return errors
