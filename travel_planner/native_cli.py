"""Lập lịch từ bộ ba tệp JSON đã xuất cho bộ giải."""

import argparse
import json
from pathlib import Path
import sys

from .greedy_hint import apply_greedy_hint
from .models import InputError, Place, TripPlan, TripRequest, format_time, validate_inputs
from .solver import SolverError, plan_trip
from .validator import validate_plan


def load_inputs(data_dir: Path):
    def read_json(filename):
        path = data_dir / filename
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise InputError(f"Không đọc được {path}: {exc}") from exc

    request = TripRequest.from_dict(read_json("request.json"))
    raw_places = read_json("places.json")
    if not isinstance(raw_places, list):
        raise InputError("places.json phải là danh sách địa điểm.")
    places = [Place.from_dict(data, default_visit_minutes=request.visit_minutes) for data in raw_places]
    travel_minutes = read_json("travel_minutes.json")
    validate_inputs(request, places, travel_minutes)
    return request, places, travel_minutes


def print_schedule(request: TripRequest, plan: TripPlan) -> None:
    print("LỊCH TRÌNH MỘT NGÀY")
    if plan.solver is not None:
        proof = "đã chứng minh tối ưu trong mô hình" if plan.solver.status == "OPTIMAL" else "chưa chứng minh tối ưu"
        print(f"Phương pháp: OR-Tools CP-SAT | {plan.solver.status} — {proof}")
        print(f"Tổng điểm hữu ích: {plan.solver.total_utility} | Giá trị mục tiêu: {plan.solver.objective_value}")
    print(f"Khung giờ: {format_time(request.start_minutes)}–{format_time(request.end_minutes)}")
    previous_name = request.origin_id
    previous_end = request.start_minutes
    for stop in plan.stops:
        print(f"{format_time(previous_end)}–{format_time(stop.arrival_minutes)} | "
              f"Di chuyển: {previous_name} → {stop.name}")
        if stop.start_minutes > stop.arrival_minutes:
            print(f"{format_time(stop.arrival_minutes)}–{format_time(stop.start_minutes)} | Chờ đến giờ bắt đầu")
        print(f"{format_time(stop.start_minutes)}–{format_time(stop.end_minutes)} | "
              f"Tham quan {stop.name} — vé {stop.ticket_vnd:,} đ")
        previous_name = stop.name
        previous_end = stop.end_minutes
    if plan.stops:
        print(f"{format_time(previous_end)}–{format_time(plan.return_minutes)} | "
              f"Di chuyển: {previous_name} → {request.origin_id}")
    else:
        print(plan.reason)
    print(f"Tổng tiền vé: {plan.total_cost_vnd:,} / {request.budget_vnd:,} đ")
    print(f"Tổng di chuyển: {plan.total_travel_minutes} phút (gồm đường về)")
    print(f"Quay về: {format_time(plan.return_minutes)}")
    print("Kiểm tra: hợp lệ.")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Lập lịch tham quan một ngày từ dữ liệu JSON.",
        epilog="Dùng dữ liệu Đà Nẵng đã thu thập: python -m travel_planner --snapshot latest "
               "--request data/request-example.json",
    )
    parser.add_argument("--data-dir", type=Path, required=True,
                        help="Thư mục chứa request.json, places.json, travel_minutes.json")
    parser.add_argument("--json", action="store_true", help="In kết quả ở dạng JSON")
    parser.add_argument("--time-limit", type=float, default=10.0,
                        help="Giới hạn thời gian giải CP-SAT theo giây (mặc định: 10)")
    args = parser.parse_args(argv)

    try:
        request, places, travel_minutes = load_inputs(args.data_dir)
        plan = plan_trip(request, places, travel_minutes, time_limit_seconds=args.time_limit,
                         add_hint=apply_greedy_hint)
    except InputError as exc:
        message = {"status": "input_error", "error": str(exc)}
        print(json.dumps(message, ensure_ascii=False) if args.json else f"Lỗi đầu vào: {exc}",
              file=sys.stderr)
        return 2
    except SolverError as exc:
        message = {"status": "solver_error", "error": str(exc)}
        print(json.dumps(message, ensure_ascii=False) if args.json else f"Lỗi solver: {exc}",
              file=sys.stderr)
        return 1

    if plan.status == "unknown":
        # Chưa có lịch tham quan được xác định: không cấp chứng nhận hợp lệ/bất khả thi.
        if args.json:
            output = plan.to_dict()
            output["validation"] = {"valid": None, "errors": []}
            print(json.dumps(output, ensure_ascii=False, indent=2))
        else:
            print(f"OR-Tools CP-SAT: {plan.solver.status}")
            print(plan.reason)
        return 3

    errors = validate_plan(request, places, travel_minutes, plan)
    if errors:
        message = {"status": "validation_error", "errors": errors}
        print(json.dumps(message, ensure_ascii=False) if args.json else "\n".join(errors),
              file=sys.stderr)
        return 1

    if args.json:
        output = plan.to_dict()
        output["validation"] = {"valid": True, "errors": []}
        print(json.dumps(output, ensure_ascii=False, indent=2))
    else:
        print_schedule(request, plan)
    return 0


if __name__ == "__main__":
    sys.exit(main())
