"""Bộ vét cạn độc lập dùng làm đáp án đối chứng cho các bài lập lịch nhỏ.

"Oracle" ở đây là chương trình tự xét mọi tuyến để tìm giá trị tối ưu. File
này chỉ dùng thư viện chuẩn Python; không gọi CP-SAT, planner, validator hoặc
các hàm đọc dữ liệu/tính điểm của chương trình chính. Cùng một đặc tả được
triển khai riêng để giảm nguy cơ hai bên cùng sai do dùng chung đoạn code.

Luồng xử lý gồm ba bước:
1. _prepare(): kiểm tra dữ liệu gốc và đưa về dạng thuận tiện để tính toán.
2. _evaluate(): tự tính lịch và giá trị mục tiêu của một thứ tự ghé cụ thể.
3. exhaustive_optimum(): xét mọi cách chọn, sắp thứ tự điểm rồi lấy tối ưu.

Phạm vi gồm một ngày, tối đa 8 địa điểm và thời gian di chuyển cố định.
Các ca của từng điểm có thứ tự và không chồng lấn. Với một thứ tự ghé,
chọn ca khả thi đầu tiên cũng cho giờ rời điểm sớm nhất, kể cả khi các
suất diễn dài ngắn khác nhau. Khách có thể chờ ở điểm kế tiếp. Tổng tiền
vé, tiện ích và thời gian di chuyển chỉ phụ thuộc vào tuyến đã chọn.

Đáp án suy luận thủ công nằm riêng trong fixtures/hand_expected.json.
compare.py đối chiếu đáp án đó với kết quả của file này trước khi dùng kết
quả vét cạn làm chuẩn cho CP-SAT; oracle không đọc đáp án có sẵn để chọn tuyến.
"""

from itertools import permutations
import re


def _minutes(value, *, closing=False):
    """Đổi giờ HH:MM trong cùng ngày thành phút từ 00:00; ví dụ 08:30 -> 510."""
    # Tự kiểm tra định dạng và miền 00:00–23:59, không dùng parser của models.py.
    if closing and value == "24:00":
        return 1440
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError(f"Invalid same-day HH:MM value: {value!r}")
    hours, minutes = value.split(":")
    return int(hours) * 60 + int(minutes)


def _integer(value, minimum=0):
    """Nhận số nguyên không nhỏ hơn ngưỡng, dùng cho tiền và số phút."""
    # Dùng type(...) is int để loại cả True/False: bool là lớp con của int
    # trong Python, nhưng không phải dữ liệu tiền/thời gian hợp lệ ở đây.
    if type(value) is not int or value < minimum:
        raise ValueError(f"Expected integer >= {minimum}, got {value!r}")
    return value


def _text(value):
    """Yêu cầu chuỗi có nội dung; giữ nguyên giá trị, không tự sửa tên hoặc ID."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected a nonempty string")
    return value


def _tags(value):
    """Đọc danh sách nhãn/sở thích thành tập hợp để không tính trùng nhãn."""
    if not isinstance(value, list):
        raise ValueError("Expected a JSON list of tags")
    return {_text(tag) for tag in value}


def _windows(raw):
    if "opening_hours" in raw or "date_overrides" in raw:
        raise ValueError("Opening schedules must be resolved for the visit date")
    if "windows" in raw:
        intervals = raw["windows"]
        if not isinstance(intervals, list) or not intervals:
            raise ValueError("Expected at least one opening interval")
    else:
        intervals = [[raw["open"], raw["close"]]]
    windows = []
    for interval in intervals:
        if not isinstance(interval, list) or len(interval) != 2:
            raise ValueError("Each interval needs a start and end time")
        start, end = _minutes(interval[0]), _minutes(interval[1], closing=True)
        if start >= end or (windows and start < windows[-1][1]):
            raise ValueError("Expected ordered, nonoverlapping opening intervals")
        windows.append((start, end))
    if ("open" in raw and _minutes(raw["open"]) != windows[0][0]
            or "close" in raw and _minutes(raw["close"], closing=True) != windows[-1][1]):
        raise ValueError("Opening and closing bounds must match the supplied windows")
    return windows


def _prepare(case):
    """Kiểm tra một bài từ JSON và chuẩn bị dữ liệu tính toán độc lập.

    case gồm request (yêu cầu), places (địa điểm), travel_minutes (ma trận).
    Giờ được đổi thành phút, tiện ích được tính từ sở thích và nhãn địa điểm.
    Dữ liệu sai hoặc ngoài phạm vi hỗ trợ phải báo lỗi; không coi đó là một
    bài hợp lệ mà chỉ tình cờ không tìm được lịch tham quan.
    """
    try:
        # 1. Đọc yêu cầu: điểm xuất phát, khung thời gian, ngân sách, sở thích.
        request = case["request"]
        if "days" in request:
            raise ValueError("The oracle supports a single day only")
        origin = _text(request["origin_id"])
        departure, deadline = _minutes(request["start"]), _minutes(request["end"])
        if departure >= deadline:
            raise ValueError("The trip must have a positive same-day horizon")
        budget = _integer(request["budget_vnd"])
        interests = _tags(request["interests"])
        common_duration = _integer(request["visit_minutes"], 1) if "visit_minutes" in request else None
        cap = request.get("max_travel_minutes")
        # None: không đặt giới hạn di chuyển riêng (vẫn phải về đúng hạn).
        # 0: có đặt giới hạn bằng 0; không được hiểu thành "không giới hạn".
        if cap is not None:
            cap = _integer(cap)

        # 2. Đọc từng địa điểm. Giới hạn 8 điểm để tránh số tuyến tăng quá lớn
        # do vét mọi hoán vị của mọi tập con; đây là công cụ cho bài nhỏ.
        raw_places = case["places"]
        if not isinstance(raw_places, list) or len(raw_places) > 8:
            raise ValueError("Exhaustive verification accepts a list of at most 8 places")
        places = {}
        group_prices = {}
        for raw in raw_places:
            place_id = _text(raw["id"])
            if place_id == origin or place_id in places:
                raise ValueError("Place IDs must be unique and distinct from the origin")
            windows = _windows(raw)
            mode = raw.get("access_mode", "continuous")
            if mode not in ("fixed_start", "continuous"):
                raise ValueError("Unknown access mode")
            last_admission = raw.get("last_admission")
            if last_admission is not None:
                last_admission = _minutes(last_admission)
                if not windows[0][0] <= last_admission <= windows[-1][1]:
                    raise ValueError("Last admission must be within opening hours")
            duration = common_duration
            if "visit_minutes" in raw:
                local_duration = _integer(raw["visit_minutes"], 1)
                if duration is None:
                    duration = local_duration
            if mode == "continuous" and duration is None:
                raise ValueError("Continuous visits need a duration")
            ticket = _integer(raw["ticket_vnd"])
            group = raw.get("ticket_group")
            if group is not None and group_prices.setdefault(_text(group), ticket) != ticket:
                raise ValueError("Inconsistent prices for a shared ticket")
            # u_i = 1 + số nhãn sở thích khớp. Điểm không khớp nhãn vẫn có
            # tiện ích 1. Phép giao hai tập hợp chỉ đếm mỗi nhãn một lần tại
            # từng điểm; cùng sở thích khớp ở nhiều điểm vẫn được cộng ở mỗi điểm.
            places[place_id] = {
                "name": _text(raw["name"]), "windows": windows, "mode": mode,
                "duration": duration, "last_admission": last_admission,
                "ticket": ticket, "ticket_group": group,
                "utility": 1 + len(interests & _tags(raw["tags"])),
            }

        # 3. Kiểm tra đủ mọi cặp có hướng giữa điểm xuất phát và các địa điểm.
        # A -> B có thể khác B -> A; không giả định ma trận đối xứng.
        matrix = case["travel_minutes"]
        if not isinstance(matrix, dict):
            raise ValueError("Travel matrix must be an object")
        nodes = [origin, *places]
        for source in nodes:
            for destination in nodes:
                value = _integer(matrix[source][destination])
                if source == destination and value != 0:
                    raise ValueError("Diagonal travel must be zero")

        # 4. Đặt W = H + 1, H là số phút từ lúc xuất phát đến hạn quay về.
        # Với lịch hợp lệ: 0 <= T <= H và U là số nguyên. Vì vậy tăng U thêm
        # 1 luôn có lợi hơn mọi mức giảm T có thể có. Tối đa Z = W*U - T
        # tương đương ưu tiên U lớn nhất, sau đó chọn T nhỏ nhất khi U bằng nhau.
        return {
            "origin": origin, "departure": departure, "deadline": deadline,
            "budget": budget, "cap": cap, "weight": deadline - departure + 1,
            "places": places, "matrix": matrix,
        }
    except (KeyError, TypeError, AttributeError) as exc:
        # Quy lỗi thiếu trường/sai cấu trúc về ValueError để bên gọi báo lỗi
        # đầu vào, thay vì tiếp tục cấp kết luận tối ưu trên dữ liệu hỏng.
        raise ValueError(f"Incomplete or malformed oracle input: {exc}") from exc


def _evaluate(problem, route):
    """Tính lại một tuyến từ dữ liệu đã chuẩn bị; không tìm tuyến tốt hơn.

    route chỉ chứa ID các điểm ghé, ví dụ ["A", "B"]. Điểm xuất phát và
    chặng quay về được tính ngầm, không ghi thêm vào route. Trả về lịch,
    tiền vé, U/T/Z và các lỗi; feasible=True chỉ xác nhận tuyến này hợp lệ.
    """
    # 1. Loại tuyến sai cấu trúc, lặp điểm hoặc chứa ID không có trong đầu vào.
    if not isinstance(route, (list, tuple)) or any(not isinstance(p, str) for p in route):
        return {"route": [], "feasible": False, "errors": ["route_type"], "stops": []}
    route = list(route)
    if len(set(route)) != len(route):
        return {"route": route, "feasible": False, "errors": ["duplicate"], "stops": []}
    if any(place_id not in problem["places"] for place_id in route):
        return {"route": route, "feasible": False, "errors": ["unknown_place"], "stops": []}

    # 2. Khởi hành tại origin. clock là giờ rời điểm trước; previous là ID
    # điểm trước. Mọi tổng được tính lại từ 0, không nhận số tổng của solver.
    clock, previous = problem["departure"], problem["origin"]
    cost = travel = utility = 0
    stops, errors = [], []
    paid_groups = set()
    for place_id in route:
        place = problem["places"][place_id]
        # Đi từ điểm trước tới điểm hiện tại theo đúng chiều của ma trận.
        leg = problem["matrix"][previous][place_id]
        arrival = clock + leg
        # Thử từng ca theo thứ tự. Nếu tất cả đều trượt, giữ lần thử cuối
        # để báo cáo lý do loại và cộng tiếp các chặng của tuyến.
        for opening, closing in place["windows"]:
            start = max(arrival, opening)
            if place["mode"] == "fixed_start":
                clock = start + (closing - opening)
                if arrival <= opening:
                    break
            else:
                clock = start + place["duration"]
                if clock <= closing:
                    break
        else:
            violation = "fixed_start" if place["mode"] == "fixed_start" else "closing"
            errors.append(f"{violation}:{place_id}")
        if place["last_admission"] is not None and start > place["last_admission"]:
            errors.append(f"last_admission:{place_id}")
        ticket = place["ticket"]
        group = place["ticket_group"]
        if group is not None:
            if group in paid_groups:
                ticket = 0
            paid_groups.add(group)
        stops.append({
            "place_id": place_id, "name": place["name"],
            "arrival_minutes": arrival, "start_minutes": start,
            "end_minutes": clock, "ticket_vnd": ticket,
        })
        # cost chỉ là tổng tiền vé theo mô hình hiện tại. travel chỉ cộng
        # số phút đi đường; thời gian chờ và tham quan chỉ làm tăng clock.
        cost += ticket
        utility += place["utility"]
        travel += leg
        previous = place_id

    # 3. Tính cả chiều về, kể cả khi nó khác chiều đi. Với route rỗng,
    # previous vẫn là origin; tổng di chuyển/chi phí đều 0 và giờ quay về
    # bằng giờ xuất phát vì đường chéo của ma trận bằng 0.
    home = problem["matrix"][previous][problem["origin"]]
    travel += home
    clock += home
    # 4. Kiểm tra các ràng buộc của toàn chuyến đi sau khi đã cộng chiều về.
    # Dùng dấu >: vừa bằng ngân sách, hạn kết thúc hoặc giới hạn vẫn hợp lệ.
    if cost > problem["budget"]:
        errors.append("budget")
    if clock > problem["deadline"]:
        errors.append("deadline")
    if problem["cap"] is not None and travel > problem["cap"]:
        errors.append("travel_limit")
    # Z được tính cả cho tuyến bị loại để lưu bằng chứng; chỉ tuyến không có
    # lỗi mới được exhaustive_optimum() xem xét làm ứng viên tối ưu.
    return {
        "route": route, "feasible": not errors, "errors": errors,
        "stops": stops, "return_minutes": clock, "cost_vnd": cost,
        "utility": utility, "travel_minutes": travel,
        "utility_weight": problem["weight"],
        "objective": problem["weight"] * utility - travel,
    }


def evaluate_route(case: dict, route: list[str] | tuple[str, ...]) -> dict:
    """Tính lại một tuyến từ JSON gốc, gồm chờ mở cửa và chặng quay về.

    compare.py dùng hàm này để kiểm tra tuyến minh chứng tính tay và tính lại
    tuyến CP-SAT trả về. Hàm không tin các số tổng hoặc objective do solver báo.
    """
    return _evaluate(_prepare(case), route)


def exhaustive_optimum(case: dict) -> dict:
    """Xét mọi cách chọn và thứ tự ghé, trả tối ưu cùng toàn bộ bằng chứng.

    Với n điểm, số tuyến là tổng n!/(n-k)! với k từ 0 đến n. Ba điểm có
    1 + 3 + 6 + 6 = 16 tuyến, gồm cả lịch rỗng. Không chỉ xét n! tuyến ghé
    đủ mọi điểm: nghiệm tốt nhất có thể chỉ ghé một phần hoặc không ghé điểm nào.

    Ví dụ H01 có hai tuyến A -> B và B -> A cùng đạt U=5, T=30, Z=875.
    Hàm giữ một tuyến minh chứng và đếm số tuyến đồng hạng; không yêu cầu
    CP-SAT phải trả đúng tuyến minh chứng đó khi đối chiếu giá trị mục tiêu.
    """
    problem = _prepare(case)
    # routes lưu cả tuyến đúng và sai; best giữ một kết quả tốt nhất đã gặp.
    routes, best = [], None
    feasible_count = optimal_count = 0
    # Cờ này giúp bên đối chiếu phân biệt "không ghé được điểm nào" với
    # "solver trả lịch rỗng dù vẫn tồn tại tuyến tham quan hợp lệ".
    has_nonempty_feasible = False

    # size = 0, 1, ..., n là số điểm chọn ghé. permutations trên các ID sinh
    # mọi thứ tự không lặp: với size=2 và A/B/C sẽ có AB, AC, BA, BC, CA, CB.
    for size in range(len(problem["places"]) + 1):
        for route in permutations(problem["places"], size):
            result = _evaluate(problem, route)
            # Lưu trước khi loại để báo cáo không bỏ mất các tuyến vi phạm.
            routes.append(result)
            if not result["feasible"]:
                continue
            feasible_count += 1
            # bool(route) chỉ True khi có điểm ghé; |= giữ True một khi đã
            # tìm thấy ít nhất một tuyến không rỗng hợp lệ.
            has_nonempty_feasible |= bool(route)
            if best is None or result["objective"] > best["objective"]:
                # Có mức mục tiêu tốt hơn: thay minh chứng, đếm lại từ 1.
                best, optimal_count = result, 1
            elif result["objective"] == best["objective"]:
                # Cùng mức tốt nhất: tăng số tuyến đồng hạng, giữ minh chứng cũ.
                optimal_count += 1

    # Với dữ liệu đã qua _prepare(), lịch rỗng luôn hợp lệ: không tốn vé,
    # không di chuyển, ở origin ngay giờ xuất phát. Vì vậy best chắc chắn
    # được gán; lịch rỗng tối ưu không đồng nghĩa toàn mô hình là vô nghiệm.
    # candidates đếm tất cả tuyến; feasible_count đếm tuyến hợp lệ (cả rỗng);
    # optimal_count đếm tuyến cùng đạt giá trị tốt nhất. routes giữ chi tiết
    # từng tuyến để kiểm tra lại vì sao nó được chấp nhận hoặc bị loại.
    return {
        **{key: best[key] for key in ("objective", "utility", "travel_minutes", "route")},
        "candidates": len(routes), "feasible_count": feasible_count,
        "optimal_count": optimal_count, "has_nonempty_feasible": has_nonempty_feasible,
        "routes": routes,
    }
