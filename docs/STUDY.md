# Học core lập lịch một ngày với OR-Tools

Core chọn địa điểm, thứ tự ghé và giờ tham quan bằng **OR-Tools CP-SAT**.
Đọc [MENTOR.md](MENTOR.md) để xem mô hình toán và đối chiếu từng phần với hàm Python.

## Cài và chạy

Yêu cầu Python 3.10 trở lên.
`requirements.txt` cố định `ortools==9.15.6755`. Mở terminal tại thư mục project:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python main.py
.venv/bin/python main.py --json
.venv/bin/python main.py --time-limit 10 --json
```

`--time-limit` giới hạn thời gian giải, mặc định 10 giây, phải hữu hạn và lớn hơn 0.
Một giới hạn ngắn có thể khiến
solver chưa chứng minh tối ưu hoặc chưa tìm được lịch. Để dùng dữ liệu khác:

```bash
.venv/bin/python main.py --data-dir /duong/dan/thu_muc --json
```

## Đọc code theo thứ tự

| Tệp / hàm | Điều cần hiểu |
| --- | --- |
| `data/request.json`, `places.json`, `travel_minutes.json` | Yêu cầu, địa điểm và ma trận di chuyển |
| `models.py` | Cấu trúc dữ liệu, đổi `HH:MM` thành phút, kiểm tra đầu vào |
| `planner.py` → `DayTripPlanner` | Biến quyết định, ràng buộc, mục tiêu và gọi CP-SAT |
| `planner.py` → `plan_trip(...)` | Hàm tiện dụng trả `TripPlan` cho chương trình gọi |
| `validator.py` → `validate_plan(...)` | Tính lại lịch từ dữ liệu gốc, độc lập với solver |
| `main.py` | Nối các bước, phân loại trạng thái và in kết quả |

Luồng xử lý: **JSON → kiểm tra dữ liệu → dựng mô hình → giải → trích lịch → kiểm chứng → in**.
`validate_plan(request, places, travel_minutes, plan)` trả danh sách lỗi, rỗng nếu hợp lệ.
Khi kết quả là `unknown`, CLI bỏ qua việc kiểm chứng lịch vì chưa có lịch để kết luận.

## Solver đang quyết định điều gì?

`create_variables()` trả `DecisionVariables`, lưu ở `self.variables`, gồm biến ghé điểm
`visit[i]`, đi trực tiếp giữa hai điểm
`arc[i, j]`, giờ đến `arrival[i]`, giờ bắt đầu `start[i]`, giờ về `return_time`
và cờ lịch rỗng `empty`. Các hàm tiếp theo mô tả những điều chúng phải thỏa:

1. `add_route_constraints()`: một vòng đi từ nơi xuất phát, qua các điểm được chọn,
   rồi quay về; mỗi điểm ghé tối đa một lần.
2. `add_time_constraints()`: giờ đến đúng bằng giờ rời điểm trước cộng di chuyển;
   bắt đầu ngay khi đã đến và điểm mở cửa; tham quan xong trước hoặc đúng giờ đóng;
   quay về trước hoặc đúng hạn.
3. `add_budget_constraint()`: tổng tiền vé không vượt ngân sách.
4. `set_objective()`: ưu tiên tổng tiện ích, sau đó giảm tổng phút di chuyển.
5. `solve()` gọi `build_model()` để ghép các bước, kiểm tra mô hình rồi gọi CP-SAT;
   cuối cùng gọi `extract_plan()` để đọc nghiệm thành lịch và thông tin solver.

`plan_trip(...)` tạo `DayTripPlanner` rồi gọi `solve(time_limit_seconds)`;
chương trình gọi không cần tự dựng mô hình trước.

CP-SAT tìm nghiệm trên toàn bộ mô hình đã khai báo. Nó không chốt từng điểm theo
quy tắc tham lam. Giờ và tiền đều là số nguyên; đây cũng là dạng dữ liệu CP-SAT
yêu cầu. Xem [hướng dẫn CP-SAT chính thức](https://developers.google.com/optimization/cp/cp_solver).

## Cách chấm điểm và chính sách ưu tiên

Với mỗi điểm, **tiện ích = 1 + số thẻ sở thích khớp khác nhau**. Phần 1 khuyến khích
ghé thêm địa điểm; phần còn lại thưởng cho sở thích. Thẻ khớp chính xác, phân biệt
hoa/thường; thẻ trùng không tăng điểm.

Gọi `H` là số phút từ lúc xuất phát đến hạn quay về. Bộ giải tối đa hóa giá trị sau.

```text
Z = H × tổng tiện ích − tổng phút di chuyển
```

Tổng thời gian di chuyển gồm cả chặng về. Vì mỗi lượt ghé cần ít nhất một phút,
thời gian lái xe không vượt quá `H − 1` phút. Lịch rỗng có thời gian lái xe bằng 0.
Thêm một điểm tiện ích làm phần thưởng tăng `H`, đủ bù mọi chênh lệch thời gian
lái xe. Khi hai lịch bằng điểm tiện ích, lịch di chuyển ít hơn được ưu tiên.

**Công thức này quy định cách đánh giá lịch.** Ví dụ,
4 điểm không khớp sở thích có tổng tiện ích 4, có thể thắng 1 điểm khớp 2 thẻ với
tiện ích 3 nếu đều khả thi. Không nên diễn giải mục tiêu là chỉ tối đa hóa sở thích.
Tiền vé là ràng buộc; giờ về sớm và thời gian chờ không phải mục tiêu riêng.

Nếu cả tiện ích lẫn di chuyển đều bằng nhau, mô hình chấp nhận nhiều tuyến. Solver
dùng một worker và seed cố định để hỗ trợ tái lập, nhưng không cam kết phá hòa theo ID.

## Đọc kết quả đúng cách

JSON từ `TripPlan.to_dict()` chứa `status`, `reason`, `stops` với giờ đến/bắt đầu/rời đi,
`return_time`, `total_cost_vnd`, `total_travel_minutes` và thông tin `solver` tùy chọn.
Thông tin solver gồm `name`, `status`, `optimal`, `total_utility`, `objective_value`,
`utility_weight`, `wall_time_seconds`, `best_objective_bound`. Cận trên objective
được xuất khi solver có nghiệm; `UNKNOWN` để `null`. CLI bổ sung `validation`.
Trong Python, giờ quay về là `TripPlan.return_minutes`; `solver` là `SolverInfo`.
Khi solver trả `UNKNOWN`, `total_utility` và `objective_value` là `null`.

| Trạng thái solver / kết quả | Ý nghĩa |
| --- | --- |
| `OPTIMAL`, có điểm ghé → `ok` | Đã chứng minh tối ưu cho mô hình và dữ liệu đang dùng |
| `FEASIBLE`, có điểm ghé → `ok` | Có nghiệm khả thi; chưa chứng minh tối ưu |
| `OPTIMAL`, lịch rỗng → `no_feasible_plan` | Đã chứng minh không có lịch ghé ít nhất một điểm |
| `UNKNOWN`, hoặc `FEASIBLE` nhưng rỗng → `unknown` | Chưa đủ bằng chứng để kết luận có lịch ghé điểm hay không |

Lịch rỗng có tiện ích 0; mọi lịch có điểm đều có mục tiêu dương. Vì vậy chỉ lịch
rỗng **đã chứng minh tối ưu** mới cho phép kết luận `no_feasible_plan`.
Ý nghĩa `OPTIMAL`, `FEASIBLE`, `UNKNOWN` theo
[tài liệu trạng thái CP-SAT](https://developers.google.com/optimization/cp/cp_solver#cp-sat_return_values).

`validation.valid: true` chỉ xác nhận các ràng buộc được kiểm tra lại, không chứng
minh tối ưu. Với `unknown`, trường này là `null`. Mã thoát CLI: **0** cho kết quả đã
xử lý (`ok` hoặc `no_feasible_plan`), **3** cho `unknown`, **2** cho lỗi đầu vào,
**1** cho lỗi mô hình hoặc lịch bị validator phát hiện sai. Với `--json`, lỗi đi ra
stderr; kết quả lập lịch đi ra stdout.

## Phạm vi dữ liệu và bài tập

Toàn bộ 8 điểm, giá vé, giờ mở cửa và thời gian di chuyển là **giả lập**;
xem [quy ước dữ liệu](../data/README.md). Mô hình dành cho một người, một ngày,
một khung mở cửa mỗi điểm; xuất phát và quay về cùng `origin_id`. Ngân sách chỉ gồm
vé vào cửa. Chưa có ăn uống, nghỉ ngơi, giá di chuyển, thời tiết hay giao thông theo giờ.

Giờ nằm trong `00:00`–`23:59`, cùng ngày. Ma trận phải đủ mọi cặp có hướng, kể cả
điểm xuất phát; đường chéo bằng 0, chiều đi/về có thể khác nhau. Thời gian di chuyển
và tiền là số nguyên không âm; thời lượng ghé điểm phải dương; ID duy nhất.
Chạm đúng ngân sách, giờ đóng cửa hoặc giờ kết thúc đều được chấp nhận.
`check_integer_ranges()` từ chối dữ liệu có tổng hệ số quá lớn để giữ an toàn cho
phép tính số nguyên của CP-SAT.

Thử giảm ngân sách, rút ngắn ngày hoặc thay sở thích trong `data/request.json`.
Sau mỗi lần chạy, giải thích: điểm nào bị loại bởi ràng buộc nào, tiện ích thay đổi
ra sao và solver đã chứng minh tối ưu chưa. Dùng tổng tiện ích và di chuyển để đối
chiếu; không mặc định mọi lần chạy phải có cùng thứ tự khi nhiều tuyến đồng hạng.
