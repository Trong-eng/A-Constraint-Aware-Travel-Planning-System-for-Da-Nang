# Mô hình OR-Tools để trình bày với mentor

**Bài toán:** chọn một tập địa điểm và thứ tự tham quan trong một ngày, xuất phát
và quay về cùng nơi, thỏa giờ mở cửa, thời lượng ghé, thời gian di chuyển và ngân
sách vé. Ưu tiên tổng tiện ích cao nhất, rồi tổng di chuyển ngắn nhất.

Core dùng **OR-Tools CP-SAT** với biến Boolean và nguyên. Lớp `DayTripPlanner`
trong `planner.py` tách rõ khai báo biến, từng nhóm ràng buộc, mục tiêu, giải và
trích nghiệm. [STUDY.md](STUDY.md) chứa lệnh cài/chạy và hướng dẫn đọc kết quả.

## Tập và tham số

| Ký hiệu | Ý nghĩa / dữ liệu |
| --- | --- |
| `P = {1,…,n}`, `V = {0} ∪ P` | Địa điểm; `0` là nơi xuất phát. Điểm được đánh số theo ID đã sắp xếp |
| `A = {(i,j) ∈ V² : i ≠ j}` | Các cung có hướng giữa hai điểm khác nhau |
| `S`, `E`, `H = E − S` | Giờ bắt đầu, hạn quay về, độ dài chuyến đi; đơn vị phút từ 00:00 |
| `o_i`, `c_i`, `d_i` | Giờ mở, giờ đóng và số phút tham quan tại điểm `i` |
| `τ_ij` | Số phút đi trực tiếp từ `i` sang `j`; ma trận đầy đủ, có thể bất đối xứng |
| `p_i`, `B` | Giá vé một người tại `i` và ngân sách vé, đơn vị VND |
| `u_i = 1 + \|tags_i ∩ interests\|` | Tiện ích; giao của hai **tập** thẻ khớp chính xác |

Giờ, thời lượng, tiền và tiện ích đều là số nguyên; `d_i > 0`, `τ_ij ≥ 0`, `p_i ≥ 0`.
Dữ liệu thuộc cùng một ngày, mỗi điểm có một khung mở cửa.

## Biến quyết định và nơi khai báo

| Ký hiệu | Biến Python trong `create_variables()` | Ý nghĩa |
| --- | --- | --- |
| `x_i ∈ {0,1}` | `visit[i]` | Ghé điểm `i` hay không |
| `y_ij ∈ {0,1}`, `(i,j) ∈ A` | `arc[i, j]` | Đi trực tiếp từ `i` sang `j` hay không |
| `a_i ∈ ℤ ∩ [S,E]` | `arrival[i]` | Giờ đến điểm `i` |
| `t_i ∈ ℤ ∩ [S,E]` | `start[i]` | Giờ bắt đầu tham quan |
| `r ∈ ℤ ∩ [S,E]` | `return_time` | Giờ quay về nơi xuất phát |
| `e ∈ {0,1}` | `empty` | Có phải lịch không ghé điểm nào không |

Các trường trên thuộc `DecisionVariables`, lưu tại `self.variables`. Điểm không
được chọn có `a_i = t_i = S` và không xuất hiện trong lịch. Giờ rời điểm được tính
bằng `t_i + d_i`; không cần biến quyết định riêng.

## Các ràng buộc

### 1. Một tuyến liên tục — `add_route_constraints()`

`add_circuit()` nhận các cung `y_ij` cùng self-loop `(i,i,¬x_i)` tại mỗi địa điểm và
self-loop `(0,0,e)` tại nơi xuất phát. Self-loop biểu thị điểm không tham gia tuyến.
Ràng buộc bổ sung:

```text
e = 1  ⇔  Σ(i∈P) x_i = 0
```

Khi có điểm được chọn, depot phải thuộc một vòng duy nhất đi qua tất cả các điểm đó
rồi quay về; mỗi điểm trên vòng có một cung vào và một cung ra. `add_circuit()` loại
những vòng con tách rời. Khi lịch rỗng, mọi nút dùng self-loop.
Đây là mô hình với API CP-SAT, không dùng `RoutingModel`. Xem
[API CpModel: add_circuit, add_max_equality, maximize](https://or-tools.github.io/docs/python/classortools_1_1sat_1_1python_1_1cp__model_1_1CpModel.html).

### 2. Thời gian chính xác — `add_time_constraints()`

Các quan hệ dưới đây chỉ có hiệu lực khi cung hoặc điểm tương ứng được chọn:

```text
y_0j = 1  ⇒  a_j = S + τ_0j                        (rời nơi xuất phát)
y_ij = 1  ⇒  a_j = t_i + d_i + τ_ij     i,j ∈ P   (đi giữa hai điểm)
x_i  = 1  ⇒  t_i = max(a_i, o_i)                  (chờ mở cửa nếu cần)
x_i  = 1  ⇒  t_i + d_i ≤ c_i                      (ghé trọn trong giờ mở)
y_i0 = 1  ⇒  r = t_i + d_i + τ_i0                 (đường quay về)
S ≤ r ≤ E
e = 1     ⇒  r = S
```

Trong code, các đẳng thức/bất đẳng thức có điều kiện dùng `only_enforce_if()`;
phép `max` dùng biến phụ `earliest_start` trong `[0,1439]` và `add_max_equality()`,
sau đó nối với `start[i]` khi ghé.
Các đẳng thức buộc lịch rời điểm trước ngay khi tham quan xong và chỉ chờ nếu điểm
tiếp theo chưa mở. Mô hình chưa có nghỉ tự chọn hay thời gian đệm.

### 3. Ngân sách — `add_budget_constraint()`

```text
Σ(i∈P) p_i × x_i ≤ B
```

Chỉ cộng tiền vé. Chi phí di chuyển, ăn uống và lưu trú chưa có trong mô hình.

## Hàm mục tiêu — `set_objective()`

Gọi `U = Σ(i∈P) u_i × x_i` là tổng tiện ích và `T = Σ((i,j)∈A) τ_ij × y_ij`
là số phút di chuyển, kể cả chặng về. Trọng số của `U` là `H = E − S`.

```text
maximize Z = H × U − T
```

Mỗi lượt ghé cần ít nhất một phút, nên lịch có điểm ghé còn nhiều nhất
`H − 1` phút để đi đường. Lịch rỗng có `T = 0`. Vì vậy mọi lịch khả thi
đều thỏa `0 ≤ T ≤ H − 1`. Với cùng yêu cầu, nếu `U_A > U_B` thì
`U_A − U_B ≥ 1` vì tiện ích là số nguyên.

```text
Z_A − Z_B = H(U_A − U_B) − (T_A − T_B)
          ≥ H − (H − 1) = 1 > 0
```

Một điểm tiện ích tăng thêm luôn có giá trị lớn hơn mọi mức tiết kiệm
thời gian di chuyển. Khi `U` bằng nhau, tối đa `Z` tương đương tối thiểu
`T`. Tiền vé và hạn quay về là các ràng buộc.

`u_i` gồm cả thưởng ghé điểm lẫn thưởng sở thích. Ví dụ, 4 điểm không khớp thẻ
được 4 tiện ích, cao hơn 1 điểm khớp 2 thẻ được 3. Cần thống nhất ý nghĩa của
chính sách tính tiện ích này trước khi đánh giá chất lượng lịch.

## Từ mô hình đến kết quả

```text
plan_trip(...)
  → DayTripPlanner(...)             kiểm tra đầu vào và tổng hệ số nguyên
  → solve(time_limit_seconds=10.0)
      → build_model()
          → create_variables()
          → add_route_constraints()
          → add_time_constraints()
          → add_budget_constraint()
          → set_objective()
      → model.validate()
      → CpSolver.solve(model)      1 worker, random_seed = 0
      → extract_plan(solver, status)
          → TripPlan               kèm SolverInfo
```

CP-SAT sử dụng các kỹ thuật tìm kiếm và suy luận ràng buộc để tìm nghiệm và chứng
minh cận tối ưu. Code khai báo bài toán cho solver; không tự chọn điểm từng bước.
Giới hạn thời gian có thể kết thúc quá trình trước khi có bằng chứng tối ưu.
Theo [tài liệu CP-SAT](https://developers.google.com/optimization/cp/cp_solver),
`OPTIMAL` và `FEASIBLE` khác nhau ở việc đã chứng minh tối ưu hay chưa.

| Kết quả | Kết luận được phép đưa ra |
| --- | --- |
| Có điểm ghé, `OPTIMAL` | `ok`; tối ưu trong mô hình và dữ liệu đã khai báo |
| Có điểm ghé, `FEASIBLE` | `ok`; chưa chứng minh tối ưu |
| Lịch rỗng, `OPTIMAL` | `no_feasible_plan`; không có tuyến ghé ít nhất một điểm |
| `UNKNOWN`, hoặc lịch rỗng với `FEASIBLE` | `unknown`; chưa thể kết luận không có tuyến |

Lịch rỗng có `Z = 0`; bất kỳ lịch có điểm ghé nào cũng có `U ≥ 1` và `Z ≥ 1`.
Đó là lý do lịch rỗng tối ưu chứng minh không tồn tại lịch có điểm ghé. Bản thân
mô hình cho phép lịch rỗng, nên `no_feasible_plan` không có nghĩa CP-SAT trả
`INFEASIBLE` cho toàn bộ mô hình.
Nếu solver trả `INFEASIBLE` hoặc `MODEL_INVALID`, code báo `SolverError` để kiểm tra
mô hình thay vì diễn giải thành không có địa điểm phù hợp.

`validator.py` kiểm tra lại giờ, tuyến và tiền từ dữ liệu gốc, độc lập với solver;
nó không chứng nhận tối ưu. CLI chỉ kiểm chứng kết quả đã xác định và đặt
`validation.valid = null` cho `unknown`. Một worker và seed cố định hỗ trợ tái lập;
khi nhiều tuyến có cùng `U` và `T`, không có cam kết thứ tự theo ID.

JSON solver còn có `best_objective_bound` là cận trên objective khi có nghiệm.

## Giới hạn để nói rõ khi demo

Dữ liệu hiện tại hoàn toàn giả lập, chỉ có 8 địa điểm. Chương trình giải một chuyến
đi một người trong ngày với ma trận di chuyển cố định; chưa có dữ liệu trực tiếp,
thời tiết, nghỉ ăn, nhiều ngày hay cơ chế tự thích nghi khi chuyến đi thay đổi.
Chứng nhận `OPTIMAL` chỉ đúng với mô hình và dữ liệu này, không chứng minh đó là
lịch du lịch tốt nhất trong thực tế.
