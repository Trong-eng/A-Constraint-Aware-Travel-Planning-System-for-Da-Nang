# Kiến trúc Evaluation và Phân tách Vai trò Oracle (Vét cạn)

> **Mục đích tài liệu:** Ghi lại quyết định thiết kế về việc **tách bạch hoàn toàn** giữa *kiểm chứng tính đúng bằng vét cạn (`oracle`)* và *hệ thống benchmark/đánh giá 300 ca* trong [PHIEU_NHIEM_VU_B5.md](PHIEU_NHIEM_VU_B5.md#L47-L75), để các agent và lập trình viên tiếp theo hiểu đúng phạm vi của từng thành phần trước khi code hoặc chỉnh sửa `evaluation/`.

---

## 1. Quyết định cốt lõi

Hệ thống đánh giá được chia thành **hai tầng độc lập với mục tiêu khác nhau**:

| Tầng | Mục đích | Quy mô đầu vào | Dùng vét cạn (`oracle`)? | Trạng thái |
| --- | --- | --- | --- | --- |
| **Tầng 1: Kiểm chứng đúng sai & hồi quy mô hình** | Chứng minh mô hình toán học CP-SAT và các biến thể tinh chỉnh (`prune`, `bounds`, `redundant`…) không gõ sai ràng buộc hay cắt nhầm nghiệm tối ưu. | Nhỏ (3–8 địa điểm/ca) | **Có** (chỉ chạy trong test hồi quy / xác minh bài nhỏ) | Giữ nguyên làm bảo hiểm khi sửa solver |
| **Tầng 2: Benchmark 300 ca & so sánh thuật toán** | Đánh giá chất lượng lời giải, hiệu năng, độ trễ và khả năng mở rộng trên dữ liệu OSRM Đà Nẵng; làm chuẩn tinh chỉnh CP-SAT và so sánh với baseline / phương pháp khác. | 300 ca: Small (5–10), Medium (11–30), Large (31–100) | **Không** (tách bỏ hoàn toàn sự phụ thuộc vào vét cạn) | Trọng tâm phát triển tiếp theo |

---

## 2. Lý do kỹ thuật của việc tách vai trò

### 2.1. Vì sao KHÔNG dùng vét cạn trong Benchmark 300 ca?
1. **Bùng nổ tổ hợp ngay từ nhóm Small:** Số tuyến có thứ tự cho $n$ địa điểm là $\sum_{k=0}^{n} \frac{n!}{(n-k)!}$. Ngay ở cuối nhóm Small ($n = 10$), số tuyến đã lên tới **9.864.101**; ở Medium ($11\text{--}30$) và Large ($31\text{--}100$) thì vét cạn hoàn toàn bất khả thi. Hiện [evaluation/cp_sat/run.py](../evaluation/cp_sat/run.py#L257-L258) cũng đang giới hạn `--oracle` tối đa 8 điểm.
2. **Không cần vét cạn để kiểm tra hợp lệ:** [validate_plan()](../travel_planner/validator.py#L6-L84) kiểm tra độc lập toàn bộ ràng buộc (giờ mở/đóng cửa, `last_admission`, thời lượng, ngân sách vé, giới hạn di chuyển, giờ quay về) theo thời gian tuyến tính trên số điểm ghé.
3. **Không cần vét cạn để đo `Feasibility Rate`:** Chỉ cần bộ sinh ca xác minh trước khả năng có lịch không rỗng (ví dụ qua một tuyến minh chứng `witness_route` hợp lệ qua `validate_plan()`, hoặc phân tách rõ ca có lịch không rỗng vs. ca cố ý vô nghiệm).
4. **Không cần vét cạn để đo `Optimality Gap`:** Trên quy mô 5–100 điểm, độ chênh tối ưu được đo qua cận trên `best_objective_bound` của CP-SAT ($B - L$ hoặc $(B - L)/\max(1, |L|)$), hoặc so trực tiếp với nghiệm tốt nhất / cận trên của CP-SAT khi đánh giá các thuật toán ngoài CP-SAT.

### 2.2. Vì sao KHÔNG xóa `oracle.py` khỏi repository?
1. **`validator.py` không bắt được lỗi mất nghiệm tối ưu:** `validate_plan()` chỉ xác nhận *lịch trả về có hợp lệ không*. Nếu bạn sửa `DayTripPlanner` hoặc thêm luật cắt tỉa (`prune`, `bounds`, ràng buộc phụ) làm vô tình loại mất tuyến tối ưu, CP-SAT vẫn trả về trạng thái `OPTIMAL` trên không gian bị thu hẹp sai và `validator.py` vẫn báo hợp lệ. Chỉ có bộ đối chiếu vét cạn độc lập mới phát hiện ra sai lệch này.
2. **Độc lập hoàn toàn với OR-Tools:** [evaluation/oracle.py](../evaluation/oracle.py) chỉ dùng thư viện chuẩn Python (`itertools`, `re`), không nhập code từ `travel_planner/` hay OR-Tools, nên tránh được lỗi "tự code tự chấm" (cùng sai chung một cách hiểu).
3. **Bảo vệ bộ test hiện có:** Các bài kiểm thử `tests/test_oracle.py`, `tests/test_compare.py`, `tests/test_variants.py`, `tests/test_benchmark.py`, `tests/test_run.py`, `tests/test_report.py`, `tests/test_request_duration.py` đang sử dụng `oracle` và bộ 12 bài tính tay (`H01–H12`) làm test hồi quy.
4. **Bằng chứng học thuật/phản biện:** Giúp chứng minh với mentor/giảng viên rằng bộ lập lịch gốc và các tinh chỉnh đều khớp đáp án tính tay và vét cạn trên tập nhỏ trước khi đem chạy quy mô lớn.

---

## 3. Phân định vai trò các file hiện có trong repo

> **Lưu ý cho agent về cấu trúc đường dẫn:** Phần *"Công việc đã hoàn thành"* trong [PHIEU_NHIEM_VU_B5.md](PHIEU_NHIEM_VU_B5.md#L5-L38) còn ghi một số link cũ (`../b4/...`, `../planner.py`, `../data/b4/...`) từ giai đoạn trước khi tổ chức lại thư mục. Cấu trúc hiện hành của dự án là `travel_planner/`, `data_pipeline/`, `data/`, `evaluation/`, `tests/` (xem [README.md](../README.md#L15-L25)).

### 3.1. Nhóm giữ lại cho Tầng 1 (Kiểm chứng đúng sai & unit test)
- [evaluation/oracle.py](../evaluation/oracle.py): `evaluate_route()` và `exhaustive_optimum()` (chỉ dùng cho bài nhỏ $\le 8$ điểm).
- [evaluation/compare.py](../evaluation/compare.py): đối chiếu 12 bài tính tay trong [hand_cases.json](../evaluation/fixtures/hand_cases.json) và [hand_expected.json](../evaluation/fixtures/hand_expected.json) với `oracle` và CP-SAT.
- Bộ unit test hồi quy trong `tests/`.
- Lưu ý về mã cũ: [evaluation/cases.py](../evaluation/cases.py) và [evaluation/benchmark_report.py](../evaluation/benchmark_report.py) hiện được thiết kế cho bộ 4 ca B4 kèm tập con 7 điểm `oracle-corpus.json` (và `benchmark_report.py` đang yêu cầu phải có cả hai thư mục `full/` và `oracle/`). **Không dùng lại ràng buộc bắt buộc `oracle/` này cho pipeline 300 ca.**

### 3.2. Nhóm phục vụ Tầng 2 (Benchmark 300 ca & Evaluation theo Phiếu B5)
- **Dữ liệu Đà Nẵng thực tế (OSRM):**
  - Danh mục 104 địa điểm: [places.json](../data/enriched/exports/2026-12-05/places.json)
  - Ma trận thời gian di chuyển OSRM 105×105 (gồm Ga Đà Nẵng): [travel_minutes.json](../data/enriched/exports/2026-12-05/travel_minutes.json)
  - Yêu cầu mẫu (lọc được 84/104 điểm đủ điều kiện ngày 05/12/2026): [request-example.json](../data/request-example.json)
- **Lõi lập lịch & kiểm tra hợp lệ:**
  - [travel_planner/solver.py](../travel_planner/solver.py) (`DayTripPlanner`, trả về `TripPlan`)
  - [travel_planner/validator.py](../travel_planner/validator.py) (`validate_plan`)
  - [travel_planner/models.py](../travel_planner/models.py) (`TripRequest`, `Place`, `TripPlan`, `SolverInfo`)
- **Nền runner & báo cáo CP-SAT:**
  - [evaluation/cp_sat/run.py](../evaluation/cp_sat/run.py): chạy benchmark theo corpus, đã ghi `solve_seconds`, `total_seconds`, `U`, `T`, `Z`, `bound`, `gap_absolute`, `gap_relative`, `exact_optimal`, `validation_errors`, `events` (nếu không truyền `--oracle`, runner chạy bình thường với mọi $n$).
  - [evaluation/cp_sat/variants.py](../evaluation/cp_sat/variants.py): các biến thể nghiên cứu (`bounds`, `prune`, `redundant`).
  - [evaluation/cp_sat/report.py](../evaluation/cp_sat/report.py): hiện mới tổng hợp `median [min, max]` và vẽ biểu đồ hội tụ theo từng ca; cần mở rộng để tính đủ 8 metrics và vẽ biểu đồ tổng hợp cho 300 ca.

---

## 4. Đặc tả mục tiêu cho Pipeline Benchmark 300 ca (Không vét cạn)

Khi triển khai tiếp phần *"Công việc dự kiến"* của [PHIEU_NHIEM_VU_B5.md](PHIEU_NHIEM_VU_B5.md#L47-L75), mọi thành phần mới phải tuân theo các quy ước sau:

### 4.1. Bộ 300 ca kiểm thử trên ma trận OSRM
- **Phân chia quy mô:**
  - `Small`: 5–10 địa điểm/ca (100 ca)
  - `Medium`: 11–30 địa điểm/ca (100 ca)
  - `Large`: 31–100 địa điểm/ca (100 ca)
- **Tạo độ khó đa dạng trong từng nhóm** qua 4 trục:
  1. Độ rộng khung giờ tham quan (`time window`: `open`, `close`, `last_admission`).
  2. Giới hạn thời gian chuyến đi (`start`, `end`, `visit_minutes`).
  3. Số lượng & độ chặt ràng buộc (`budget_vnd`, `max_travel_minutes`, tỷ lệ điểm có vé / `last_admission`).
  4. Cách phân bố điểm thưởng (`interests` so với `tags` của từng địa điểm).
- **Nhãn khả thi:** Mỗi ca nên lưu metadata về độ khó/nhóm kích thước và `witness_route` (nếu biết chắc có lịch không rỗng hợp lệ) để tính `Feasibility Rate` không cần vét cạn.

### 4.2. Bộ 3 nhóm / 8 Metrics chuẩn hóa

| Nhóm | Metric | Cách tính trong pipeline không vét cạn |
| --- | --- | --- |
| **Correctness Evaluation** | **Feasibility Rate** | Tỷ lệ lượt trả về lịch có ít nhất 1 điểm ghé hợp lệ (`nonempty == True` và `validate_plan(...) == []`) trên các ca có thể lập lịch (`known_nonempty_feasible == True`). |
| **Correctness Evaluation** | **Constraint Violations** | Tổng số lượt hoặc tổng số lỗi vi phạm từ `validate_plan(...)` (phân loại theo loại ràng buộc: giờ mở/đóng, `last_admission`, thời lượng, ngân sách, giới hạn di chuyển, giờ quay về). Quan trọng khi so sánh với heuristic/thuật toán ngoài CP-SAT. |
| **Solution Quality Evaluation** | **Objective Value** | $Z = (H + 1)U - T$. **Lưu ý thống kê:** vì trọng số $W = H + 1$ phụ thuộc độ dài chuyến đi $H$ của từng ca, **không lấy trung bình cộng thô của $Z$ qua các ca khác $H$**; hãy so sánh theo cặp (win/tie/loss trên từng ca) hoặc báo cáo tách $U, T$ và tỷ lệ gap. |
| **Solution Quality Evaluation** | **Optimality Gap** | Với CP-SAT: dùng $B - L$ (`gap_absolute`) và $(B - L)/\max(1, |L|)$ (`gap_relative`), trong đó $B$ là `best_objective_bound`. Khi so sánh với phương pháp ngoài CP-SAT, đối chiếu nghiệm $Z$ của phương pháp đó với nghiệm tốt nhất hoặc cận trên $B$ từ CP-SAT trên cùng ca. |
| **Solution Quality Evaluation** | **Optimality Rate** | Tỷ lệ lượt chạy mà bộ giải chứng minh được tối ưu (`status == "OPTIMAL"`, `exact_optimal == True`, không lỗi validator/metadata). |
| **Performance Evaluation** | **Solving Time** | Thời gian thuần của bước giải (`solve_seconds`), tách khỏi chuẩn bị dữ liệu và hậu kiểm. |
| **Performance Evaluation** | **P95 Latency** | Phân vị thứ 95 của tổng thời gian xử lý end-to-end (`total_seconds`: chuẩn bị dữ liệu + dựng mô hình + giải + trích xuất + kiểm tra `validate_plan`). |
| **Performance Evaluation** | **Scalability** | Sự biến thiên của `Solving Time`, `P95 Latency`, `Feasibility Rate`, `Optimality Rate` và `Optimality Gap` khi quy mô tăng từ `Small (5–10)` → `Medium (11–30)` → `Large (31–100)` (hoặc theo $n$). |

### 4.3. Biểu đồ & Mở rộng cho nhiều phương pháp
- Bên cạnh biểu đồ đường hội tụ từng ca trong `report.py`, bộ báo cáo 300 ca cần xuất biểu đồ tổng hợp theo nhóm quy mô (`Small / Medium / Large`), theo mức độ khó và theo từng cấu hình/thuật toán.
- Mọi phương pháp so sánh sau này (tinh chỉnh CP-SAT, Greedy, Local Search / Metaheuristic…) nên xuất chung chuẩn `TripPlan` để đi qua cùng một `validate_plan()` và cùng bộ tính 8 metrics + vẽ biểu đồ.

---

## 5. Quy tắc bàn giao cho Agent tiếp theo

1. **Không** xóa `evaluation/oracle.py`, `evaluation/compare.py`, `evaluation/fixtures/` hay các test đang dùng `oracle` trong `tests/`.
2. **Không** đưa `--oracle` hoặc yêu cầu vét cạn vào bộ sinh 300 ca, runner benchmark 300 ca, hay script tính 8 metrics & vẽ biểu đồ tổng hợp của Phiếu B5.
3. Trước khi thay đổi bất kỳ công thức ràng buộc hay hàm mục tiêu nào trong `travel_planner/solver.py` hoặc `evaluation/cp_sat/variants.py`, luôn chạy `.venv/bin/python -B -m unittest discover` để xác nhận Tầng 1 (`oracle` + `hand_cases`) vẫn qua 100%.
4. Giữ nguyên `TripPlan` và `validate_plan()` làm giao diện kiểm tra hợp lệ dùng chung cho cả CP-SAT lẫn các thuật toán baseline sẽ bổ sung sau này.
