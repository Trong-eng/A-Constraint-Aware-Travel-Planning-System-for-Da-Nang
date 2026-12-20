# Học và nghiên cứu CP-SAT qua bộ lập lịch du lịch Đà Nẵng

> **Phạm vi tài liệu.** Bài học mô tả mô hình ngày 15–16/11/2026. Bảng ở mục 1 dẫn tới các tệp tương ứng ngày nay. Tên tệp, số dòng và nhật ký trong phần giải thích bên dưới thuộc phiên bản cũ. Các thư mục `experiments/` và `verification/` của đợt đó không đi kèm kho mã này. Xem [hướng dẫn đánh giá hiện tại](../evaluation/README.md) để chạy lại các ví dụ hoặc thử bộ 300 ca.

**Công thức trong mã hiện tại là `Z = H × U − T`.** Mục 3.7 giải thích vì sao trọng số `H` đủ dùng. Các bảng kết quả và nhật ký thực nghiệm tháng 11 giữ nguyên trọng số của lần chạy gốc. Xem [đáp án tính tay hiện tại](../evaluation/README.md#dữ-liệu-và-đáp-án-tính-tay) khi chạy lại.

Tài liệu dành cho người biết Python cơ bản. Mục tiêu là tự giải thích được **code đang mô hình hóa điều gì, CP-SAT tìm và chứng minh điều gì, số đo nào đủ để đề xuất thay đổi**. Phần nền tảng và bản đồ mô hình được hoàn thành trước khi thử formulation hoặc đổi tham số. Nguồn và môi trường được đối chiếu ngày **15–16/11/2026**; các lần chạy có timestamp riêng trong manifest.

Quy ước bằng chứng trong tài liệu:

- **Code đã kiểm tra**: hành vi đọc từ mã hiện tại và API cài trong `.venv`.
- **Nguồn**: mô tả của OR-Tools/nhóm phát triển, có liên kết gần nội dung.
- **Minh họa/suy luận**: ví dụ và lập luận của nghiên cứu này; không khẳng định solver thực sự đã đi đúng các nhánh đó.
- **Quan sát**: số liệu hoặc dòng log lấy từ một lần chạy đã lưu; luôn gắn định danh bài/cấu hình.

## 1. Lộ trình đọc và bản đồ dự án

Đọc tài liệu này từ mục 2 đến mục 6 trước. Sau đó mở [hướng dẫn chạy](CP_SAT_HUONG_DAN_CHAY.md), tự chạy H01/H06, quay lại mục 7 để đọc log. Cuối cùng đọc [kết quả thực nghiệm](CP_SAT_KET_QUA_THUC_NGHIEM.md), rồi làm câu hỏi ở mục 10. Không cần đọc toàn bộ mã nguồn C++ của OR-Tools để hiểu mô hình Python.

| File | Câu hỏi mà file trả lời |
|---|---|
| [travel_planner/models.py](../travel_planner/models.py) | Đầu vào, đầu ra gồm những trường nào? Giờ, ID, ngân sách, ma trận được kiểm tra ra sao? |
| [travel_planner/solver.py](../travel_planner/solver.py) | Biến nào quyết định chọn điểm, chọn cung và thời gian? Ràng buộc nào ngăn tuyến sai? |
| [travel_planner/validator.py](../travel_planner/validator.py) | Lịch solver trả về có thực sự hợp lệ khi tính lại từ dữ liệu gốc không? |
| [evaluation/oracle.py](../evaluation/oracle.py) | Với tối đa 8 điểm, nếu thử mọi thứ tự của mọi tập con thì tối ưu thật là gì? |
| [hand_cases.json](../evaluation/fixtures/hand_cases.json) | 12 bài nhỏ H01–H12 có đầu vào cụ thể nào? |
| [hand_expected.json](../evaluation/fixtures/hand_expected.json) | Tính tay ra U/T/Z nào và chứng minh bằng lập luận gì? |
| [evaluation/compare.py](../evaluation/compare.py) | Tính tay, oracle, validator và CP-SAT có đồng ý cả mục tiêu lẫn lịch không? |
| [travel_planner/plan.py](../travel_planner/plan.py) | Cách đọc dữ liệu JSON và trình bày kết quả cho người dùng. |
| [evaluation/cp_sat/](../evaluation/cp_sat/) | Các cấu hình CP-SAT, công cụ chạy thử và tạo báo cáo. |

**Code đã kiểm tra:** nhánh `studying`; `requirements.txt` và thư viện cài đặt đều là `ortools==9.15.6755`; Python 3.12.5. Core dùng 1 worker (`num_search_workers=1`), seed 0, thời hạn mặc định 10 giây. Không có giả định ma trận đối xứng hoặc bất đẳng thức tam giác. Mỗi điểm có đúng một cửa sổ mở cửa trong cùng ngày; ngân sách hiện tại chỉ là tiền vé. Tên dự án có “adaptive” nhưng mô hình ở đây chưa mô tả nhiều ngày, thời tiết hay thời gian đi đường phụ thuộc giờ.

Kiểm tra ban đầu: 27 kiểm thử trong `verification/tests` đạt; 12/12 bài thủ công khớp tính tay–oracle–CP-SAT và qua validator, gồm 10 bài có tham quan và 2 bài chỉ có lịch rỗng. Oracle xét tổng cộng 192 tuyến. Lệnh và bằng chứng lưu riêng được ghi trong hướng dẫn/kết quả; báo cáo cũ ở `verification/results/` vẫn là bằng chứng của lần chạy cũ.

## 2. Phân biệt năm lớp thường bị nhầm

| Lớp | Vai trò | Ví dụ trong dự án |
|---|---|---|
| OR-Tools | Bộ công cụ tối ưu hóa, chứa nhiều bộ giải/API | Gói Python `ortools` được khóa phiên bản trong `requirements.txt` |
| CP-SAT | Bộ giải kết hợp ràng buộc nguyên, SAT và các kỹ thuật tối ưu | `cp_model.CpSolver()` |
| Mô hình toán | Các nghiệm nào được phép và nghiệm nào tốt hơn | `visit_A`, chu trình, ngân sách, `Maximize(W*U-T)` |
| Chiến lược tìm kiếm | Bộ giải lựa chọn giả thiết, suy diễn và phối hợp các kỹ thuật thế nào | Phân nhánh, học xung đột, restart, LP, LNS, portfolio |
| Tham số | Điều khiển thời gian và cách tìm kiếm | `max_time_in_seconds`, `linearization_level`, số worker, seed |

Thay `num_workers` không sửa ngân sách; đổi hệ số mục tiêu thì sửa bài toán. Thêm một ràng buộc suy ra đúng có thể giữ nguyên nghiệm hợp lệ nhưng thay đường đi tìm kiếm. Thêm một heuristic hint chỉ gợi ý một nghiệm khởi đầu; thêm `visit_A == 1` lại ép mọi nghiệm phải có A.

Biến quyết định của CP-SAT là số nguyên. Phút và đồng trong dự án đã nguyên nên không cần làm tròn hay nhân hệ số. LP có thể dùng số thực nội bộ để suy cận, nhưng tuyến trả về vẫn phải thỏa mô hình nguyên. [Nguồn: giới thiệu CP-SAT](https://developers.google.com/optimization/cp/cp_solver), [API Python](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html).

Mô hình không phải một thuật toán “lần lượt chọn điểm có điểm số cao nhất”. Python xây toàn bộ bài toán; solver xét các quan hệ cùng nhau. Đầu ra của `build_model()` chưa phải lịch trình.

## 3. Từ yêu cầu nghiệp vụ đến biến và code

### 3.1. Ký hiệu dùng xuyên suốt

Gọi depot/khách sạn là nút 0. POI được sắp theo ID rồi đánh số 1…n (`planner.py:33–45`). Đặt:

- `S` và `D` là phút xuất phát và hạn quay về. Với `H=D−S`, mã hiện tại dùng trọng số `W=H`. Các ví dụ tháng 11 dùng `W=H+1`.
- `x_i`: có ghé điểm i; `y_ij`: có đi trực tiếp từ i sang j trên tuyến đã chọn.
- `a_i`, `t_i`, `r`: giờ đến i, giờ bắt đầu tham quan i và giờ quay về.
- `e`: lịch rỗng. `o_i`, `c_i`, `d_i`, `p_i`: mở cửa, đóng cửa, thời lượng tham quan, tiền vé.
- `m_ij`: thời gian đường đi **theo hướng i→j**.
- `u_i=1+|sở_thích ∩ nhãn_i|`; `U=Σu_ix_i`; `T=Σm_ijy_ij`; `Z=WU-T`.

Nhãn trùng lặp không tăng tiện ích vì code giao các tập hợp. Cùng một nhãn khớp ở hai điểm vẫn được cộng một lần tại mỗi điểm. Điểm không khớp sở thích vẫn có tiện ích 1.

### 3.2. Bảng đối chiếu

Số dòng dưới đây là của core tại thời điểm nghiên cứu; tên hàm là mốc ổn định để tìm lại.

| Yêu cầu | Biến/ràng buộc | Mã nguồn tháng 11/2026 |
|---|---|---|
| Đầu vào đúng cấu trúc, cùng ngày | Giờ 0…1439; `S<D`; visit ≥1; ma trận đủ mọi cặp, không âm, đường chéo 0 | `models.py:39–106`, `validate_inputs` ở dòng 175 |
| Chọn một số điểm, không lặp | `x_i∈{0,1}`; self-loop i→i mang literal `¬x_i` | `planner.py:create_variables` dòng 62; `add_route_constraints` dòng 78 |
| Tuyến khép kín đi qua khách sạn | Một `add_circuit`; depot self-loop mang `e`; `e⇒Σx=0`, `¬e⇒Σx≥1` | `planner.py:81–88` |
| Chỉ cung được chọn mới nối thời gian | `y_0j⇒a_j=S+m_0j`; `y_ij⇒a_j=t_i+d_i+m_ij` | `planner.py:103–111` |
| Đến sớm phải chờ mở cửa | `b_i=max(a_i,o_i)`; `x_i⇒t_i=b_i` | `planner.py:95–98` |
| Tham quan xong trước khi đóng cửa | `x_i⇒t_i+d_i≤c_i` | `planner.py:99` |
| Điểm bỏ qua có thời gian quy ước | `¬x_i⇒a_i=t_i=S` | `planner.py:100–101` |
| Tính đủ chiều về và hạn quay về | `y_i0⇒r=t_i+d_i+m_i0`; `r∈[S,D]` | `planner.py:74`, `107–112` |
| Không vượt tiền vé | `Σp_ix_i≤budget` | `planner.py:add_budget_constraint` dòng 114 |
| Giới hạn riêng tổng đi đường | `T≤min(max_travel_minutes,H)` nếu được đặt | `planner.py:add_travel_constraint` dòng 119 |
| Ưu tiên tiện ích, rồi giảm di chuyển | Tối đa `Z=WU−T` | `planner.py:set_objective` dòng 128 |
| Phân biệt có nghiệm và chưa có nghiệm | Chỉ đọc biến khi `OPTIMAL` hoặc `FEASIBLE` | `planner.py:168–202` |
| Kiểm lịch độc lập | Tính lại arrival, thời lượng, tiền và chiều về | `validator.py:validate_plan` |
| Kiểm tối ưu độc lập trên bài nhỏ | Vét mọi hoán vị của mọi tập con, tính riêng U/T/Z | `verification/oracle.py:exhaustive_optimum` |

**Phạm vi của kiểm tra:** validator chấp nhận `start≥max(arrival,open)`, còn planner/oracle dùng bằng đúng `max`. Vì vậy validator một mình chưa xác nhận “lịch sớm nhất cho tuyến này”. `compare.py` còn so thời gian từng điểm với oracle để phát hiện chờ thêm. Trong dữ liệu hiện tại, chờ thêm không làm một tuyến không khả thi trở nên khả thi: xuất phát cố định, di chuyển không phụ thuộc giờ, chỉ có một cửa sổ tại mỗi điểm, và đến sớm được chờ. Điều này bảo vệ cách dùng lịch sớm nhất để đánh giá tuyến; không mở rộng suy luận ấy sang bài toán giao thông phụ thuộc thời gian.

### 3.3. Boolean, biến nguyên và miền

**Việc cần giải quyết.** Solver cần biết quyết định nào có hai lựa chọn, quyết định nào có nhiều thời điểm. Boolean là số nguyên chỉ nhận 0 hoặc 1. Miền là tập giá trị được phép ngay từ đầu, trước khi xét các ràng buộc khác.

**Ví dụ H01.** `visit_A` có miền `{0,1}`; `arrival_A` có miền `[480,660]` (08:00–11:00). Trong tuyến A,B, nó nhận 490. Khi C bị bỏ, `arrival_C=start_C=480` là quy ước, không phải du khách có mặt ở C lúc 08:00.

```python
# planner.py:create_variables; start/end ở đây là S/D của chuyến đi
visit_A = model.new_bool_var("visit_A")
arrival_A = model.new_int_var(480, 660, "arrival_A")
```

**Quan sát.** Log phần `Initial optimization model` đếm Boolean và các miền; model proto còn giữ tên biến. Presolve có thể đổi số biến nên đừng đối chiếu tên với mọi biến nội bộ sau presolve.

**Hiểu nhầm.** Biến có miền `[480,660]` không có nghĩa mọi giá trị trong miền đều còn khả thi sau khi thêm ràng buộc. Thu hẹp miền có thể hữu ích, nhưng hạ cận `arrival_C` lên 490 vô điều kiện sẽ loại quy ước 480 của trường hợp không chọn C. [Nguồn: `new_bool_var`, `new_int_var` trong API](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html#CpModel.new_int_var); đã kiểm tra docstring đúng phiên bản cài đặt.

### 3.4. `only_enforce_if`: một chiều kéo theo

**Việc cần giải quyết.** Chỉ phải hoàn thành tham quan trước đóng cửa nếu điểm đó thật sự được chọn.

```python
model.add(t_i + duration_i <= close_i).only_enforce_if(x_i)
```

Nghĩa là `x_i=1 ⇒ t_i+d_i≤c_i`. Khi `x_i=0`, dòng này không buộc hay cấm bất đẳng thức đúng; các ràng buộc khác vẫn hoạt động. Đây là half-reification (ràng buộc được kích hoạt theo một chiều), không phải `x_i=1 ⇔ bất_đẳng_thức_đúng`.

**Ví dụ.** H06 bỏ A thì không cần ghé A sau 09:00. Nhưng hai dòng ép thời gian bỏ qua về 08:00 vẫn có hiệu lực do chúng dùng `x_A.Not()`. Với danh sách literal, tất cả phải đúng thì ràng buộc mới được kích hoạt.

**Quan sát.** Log có `#enforced` ở phần loại ràng buộc; khi gán cung, propagation có thể dùng quan hệ thời gian tương ứng. Đây không phải Python `if`: Python đang khai báo quan hệ để solver quyết định về sau.

**Phạm vi.** Không suy rằng mọi loại global constraint đều hỗ trợ `.only_enforce_if`; cần kiểm API và `model.validate()`. Core dùng ràng buộc tuyến tính có enforcement và giữ phép max ở ngoài. [Nguồn: channeling constraints v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/docs/channeling.md).

### 3.5. `add_circuit`, self-loop và lịch rỗng

**Việc cần giải quyết.** Nếu chỉ giới hạn mỗi nút có một cung vào/ra, ta có thể tạo hai vòng tách rời. `add_circuit` chọn một vòng qua các nút tham gia; nút bị bỏ cần self-loop đúng.

```python
arcs = [(i, j, y_ij) for (i, j), y_ij in v.arc.items()]
arcs += [(i, i, x_i.Not()) for i, x_i in v.visit.items()]
arcs.append((0, 0, v.empty))
model.add_circuit(arcs)
model.add(sum(v.visit.values()) == 0).only_enforce_if(v.empty)
model.add(sum(v.visit.values()) >= 1).only_enforce_if(v.empty.Not())
```

**Ví dụ H01.** Tuyến A,B dùng 0→A, A→B, B→0; C→C đúng vì `visit_C=0`; 0→0 sai. Self-loop C không phải một chuyến xe đến C, không cộng phút đi đường hay tiền vé. Khi không chọn điểm nào: mọi POI tự nối, depot tự nối, `U=T=Z=0`, `r=S`.

Hai ràng buộc liên hệ `empty` với số điểm đảm bảo depot không tự nối trong khi có một vòng tham quan riêng. Không nên xóa chúng chỉ vì tên `add_circuit` nghe như đã bao trùm mọi yêu cầu nghiệp vụ.

**Quan sát.** Từ nghiệm, đọc các cung đúng để dựng `successors`; `extract_plan` bắt đầu từ 0 và đi đến khi quay lại 0. Log có `#kCircuit`. `model.validate()` kiểm cấu trúc mô hình, không thay validator nghiệp vụ.

**Hiểu nhầm.** `add_circuit` không tính thời gian, không biết ngân sách, không mặc nhiên buộc mọi POI được ghé. Self-loop chính là cơ chế cho phép bỏ điểm. [Nguồn: `add_circuit` API](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html#CpModel.add_circuit).

### 3.6. Phép max, thời gian chờ và biến quay về

**Việc cần giải quyết.** Nếu đến trước mở cửa thì chờ, nếu đến sau mở cửa thì bắt đầu ngay. Cần tính bằng `max`, thay vì để solver tự chọn một thời điểm chờ tùy ý.

```python
earliest_start = model.new_int_var(0, 1439, f"earliest_start_{place.id}")
model.add_max_equality(earliest_start, [v.arrival[i], place.open_minutes])
model.add(v.start[i] == earliest_start).only_enforce_if(v.visit[i])
```

`earliest_start` là biến phụ `b_i`; `a_i` là giờ đến thật nếu được chọn. H06 đến A lúc 530 (08:50), A mở lúc 540, nên `b_A=t_A=540`; chờ 10 phút. Tiền vé và `T` không cộng 10 phút chờ, nhưng hạn quay về vẫn chịu ảnh hưởng.

**Bẫy quan trọng.** `add_max_equality` vẫn hoạt động khi `x_i=0`. Nếu chuyến đi kết thúc 10:00 nhưng điểm bỏ qua mở 15:00, `b_i` vẫn phải nhận 900, dù `a_i=t_i=S`. Thu miền biến phụ thành `[S,D]` sẽ làm lịch rỗng bất khả thi. Miền 0…1439 trong core tránh lỗi đó.

Giờ quay về `r` tách khỏi giờ xuất phát `S`. Nếu buộc một biến thời gian tại depot vừa bằng 08:00 vừa bằng giờ cuối tuyến, chu trình có thời lượng dương sẽ mâu thuẫn. Đồ thị đi đường là vòng; thời gian trải trên một lượt đi từ xuất phát đến quay về.

**Quan sát.** Log ban đầu có `#kLinMax`; presolve có thể đổi phép max sang dạng khác. Xem thời gian từng stop trong JSON để tính chờ `start-arrival`. [Nguồn: `add_max_equality` API](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html#CpModel.add_max_equality).

### 3.7. Vì sao trọng số `W=H` đủ để ưu tiên tiện ích?

Gọi `T`, `V` và `Q` lần lượt là số phút đi đường, tham quan và chờ. Mỗi lịch khả thi thỏa `r−S = T+V+Q ≤ H`. Mỗi lượt ghé kéo dài ít nhất một phút, nên `V ≥ 1` khi có điểm ghé. Nếu lịch rỗng thì `T=0`. Cả hai trường hợp đều cho `0 ≤ T ≤ H−1`.

Với hai lịch A và B của cùng một yêu cầu, nếu A có tổng tiện ích cao hơn B thì `U_A−U_B ≥ 1` vì các điểm thưởng đều nguyên. Mã hiện tại dùng `W=H`, nên ta có

```text
Z_A − Z_B = H(U_A − U_B) − (T_A − T_B)
          ≥ H − (H − 1)
          = 1.
```

Vậy tăng một điểm tiện ích luôn thắng mọi mức tiết kiệm thời gian đi đường. Khi `U` bằng nhau, tuyến có `T` nhỏ hơn sẽ thắng. Mỗi tuyến có điểm ghé đạt ít nhất `H−(H−1)=1`, còn lịch rỗng đạt 0. Do đó, nếu bộ giải chứng minh được điểm tối ưu bằng 0 thì không có tuyến khả thi nào ghé được một điểm.

### 3.8. Theo dõi H01 từ JSON đến nghiệm

Ví dụ dưới đây dùng [đáp án tính tay hiện tại](../evaluation/fixtures/hand_expected.json). Hai tuyến cùng đạt điểm tối ưu nên bộ giải có thể chọn A,B hoặc B,A.

1. Chuyến đi 08:00–11:00 có `S=480`, `D=660` và `H=W=180`. Ngân sách là 100.000 đồng. Hai sở thích là culture và history.
2. ID sắp thành `hotel=0`, `A=1`, `B=2`, `C=3`. Tiện ích A=3, B=2, C=1. Mỗi điểm mất 30 phút. Vé A=60.000, B=C=40.000. Mỗi cung giữa hai nút khác nhau mất 10 phút.
3. Một nghiệm tối ưu: `x_A=x_B=1`, `x_C=0`, `e=0`; `y_0A=y_AB=y_B0=1`; các cung khác bằng 0; self-loop C đúng.
4. Thời gian: `a_A=t_A=490`, A xong 520; `a_B=t_B=530`, B xong 560; `r=570` (09:30). `a_C=t_C=480`; biến phụ của C cũng bằng 480 trong bài này.
5. Tổng tiền vé là 100.000 đồng. Với `U=3+2=5` và `T=10+10+10=30`, ta có `Z=180×5−30=870`.
6. Không thể ghé cả ba vì 140.000 vượt ngân sách. Trong mọi tập tối đa hai điểm, A+B có U lớn nhất. Hai thứ tự A,B và B,A đều có T=30 nên cùng tối ưu. Đáp án chuẩn lưu một tuyến minh chứng; so tối ưu bằng giá trị, không bắt buộc cùng tuyến.
7. `extract_plan` đọc cung đúng, rồi đọc arrival/start để tạo `Stop`; validator tính lại các chặng và tiền vé; oracle tính độc lập U/T/Z và thử tất cả tuyến.

H06 đổi hạn về thành 09:40 và A mở lúc 09:00. Tuyến tối ưu ghé B từ 08:10 đến 08:40, đến A lúc 08:50, chờ 10 phút, ghé A từ 09:00 đến 09:30 rồi về lúc 09:40. Đổi thứ tự sẽ về lúc 10:20. Với `H=100`, cùng `U=5` và `T=30`, mã hiện tại tính `Z=100×5−30=470`.

Nhật ký tháng 11 dùng trọng số 181 cho H01 và 101 cho H06 nên ghi 875 và 475. Chỉ so sánh trực tiếp điểm của các cấu hình trên cùng yêu cầu và cùng công thức.

## 4. Bên trong CP-SAT: các cơ chế phối hợp

Các mục dưới đây là thứ tự **học**, không phải một dây chuyền solver luôn thực thi đúng một lần. Presolve có nhiều vòng; trong tìm kiếm, phân nhánh kích hoạt propagation, xung đột tạo thông tin học, LP có thể suy thêm cận, restart đổi hướng, và nhiều worker có thể chạy các chiến lược khác nhau đồng thời. Nhóm phát triển mô tả CP-SAT-LP là kết hợp CP nguyên trên SAT, simplex và portfolio. [Nguồn: Perron, Didier, Gay, CP 2023](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2023.3).

```mermaid
flowchart LR
    M[Mô hình gốc] --> P[Presolve và biến đổi]
    P --> S[Trạng thái tìm kiếm]
    S --> B[Phân nhánh]
    B --> C[Lan truyền CP và Boolean]
    C --> L[Phân tích xung đột và học]
    L --> S
    C --> I[Nghiệm khả thi tốt nhất]
    S <--> R[LP và cập nhật cận]
    I --> N[LNS nếu được lên lịch]
    N --> I
    L --> T[Restart khi phù hợp]
    T --> S
```

Sơ đồ minh họa quan hệ, không phải trace thời gian. Một worker hoặc một bài giải xong trong presolve có thể không dùng mọi thành phần.

### 4.1. Presolve: đơn giản hóa trước và quanh tìm kiếm

**Việc cần giải quyết.** Bỏ biến/quan hệ thừa, suy miền chặt hơn, nhận diện cấu trúc để giảm bài solver phải xử lý. Mục đích là giữ khả năng tìm tối ưu và ánh xạ nghiệm về mô hình ban đầu; một số phép giảm dựa trên objective có thể chỉ giữ đại diện tối ưu chứ không giữ mọi gán biến ban đầu.

**Minh họa du lịch.** Một POI có vé lớn hơn toàn bộ ngân sách không thể được chọn, vì mọi vé không âm. Khi `x_i=0`, self-loop đúng, cung đi qua i bị loại, arrival/start bị cố định. Một suy luận ban đầu có thể kéo theo nhiều suy luận khác. Đây là ví dụ về điều có thể suy ra; cần xem log mới biết phiên bản này đã áp dụng luật nào.

**API/code.** Core không tự viết presolve; `solver.parameters.cp_model_presolve` mặc định true. `build_model` tạo mô hình gốc; solver tạo dạng đã rút gọn và phục hồi nghiệm để `extract_plan` vẫn dùng các biến gốc.

**Quan sát.** So `Initial optimization model` với `Presolved optimization model`; xem `Presolve summary`, số lần luật `... fixed`, `... removed` xuất hiện, thời gian `[PresolveToFixPoint]`, `[Probe]`. Mô hình sau presolve nhỏ hơn là bằng chứng rút gọn, chưa đủ chứng minh tổng thời gian tốt hơn.

**Hiểu nhầm/phạm vi.** Presolve không bảo đảm tìm tối ưu nhanh; preprocessing dài có thể chiếm phần lớn ngân sách thời gian trên bài rất ngắn. Không nên tắt theo cảm tính hoặc diễn giải “0 branches” thành solver không làm gì. [Nguồn: mã presolve v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/cp_model_presolve.h).

### 4.2. Propagation và probing: suy điều bắt buộc

**Việc cần giải quyết.** Sau khi biết một số lựa chọn hoặc cận thời gian, loại các giá trị không còn phù hợp mà không cần thử hết chúng. Propagation có thể xảy ra khi presolve và lặp lại sau từng quyết định tìm kiếm.

**Minh họa H06.** Giả sử chọn A rồi B. A bắt đầu sớm nhất 09:00, xong 09:30; B đến 09:40, xong 10:10; về 10:20 >09:40. Các quan hệ thời gian truyền cận tạo mâu thuẫn. Solver có thể loại kết hợp cung ấy trước khi gán toàn bộ biến. Đường truyền thực tế có thể khác ví dụ.

**Probing** thử một giả thiết tạm thời (ví dụ một literal đúng), chạy suy diễn, rồi thu được điều bắt buộc nếu giả thiết dẫn đến mâu thuẫn. Nó bỏ thêm công để rút gọn trước hoặc trong tìm kiếm, không phải lấy mẫu ngẫu nhiên các tuyến để ước lượng đáp án.

**API/code.** Các `only_enforce_if` ở `add_time_constraints`, circuit và ngân sách cung cấp quan hệ cho propagator. `cp_model_probing_level=0` tắt probing; mặc định cài đặt là 2. Không đổi nghĩa ràng buộc khi thay mức này.

**Quan sát.** `#probed`, `#fixed_bools`, `#new_bounds` trong `[Probe]`; cuối log có Boolean/integer propagations. Nhiều propagation hơn có thể do tìm nhiều hơn, không tự động tốt hơn.

**Hiểu nhầm/phạm vi.** Miền còn giá trị không có nghĩa tồn tại nghiệm hoàn chỉnh. Propagation thường chưa đủ giải bài toán; vẫn cần phân nhánh. CP-SAT lưu lý do cho các cận nguyên để nối suy diễn CP với SAT. [Nguồn: IntegerTrail/IntegerEncoder v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/integer.h), [tham số probing v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto).

### 4.3. SAT/CDCL và học xung đột

**Việc cần giải quyết.** Tránh lặp lại cùng một tổ hợp lựa chọn sai trong nhiều nhánh. SAT xử lý các mệnh đề Boolean. CDCL phân tích lý do mâu thuẫn để học một mệnh đề ngăn tổ hợp gây lỗi, rồi quay lui đến mức phù hợp.

**Minh họa H01.** Chọn A, B, C làm tổng vé 140.000 >100.000. Một mệnh đề đúng có thể diễn đạt `¬x_A ∨ ¬x_B ∨ ¬x_C`: ít nhất một điểm phải bỏ. Đây là mệnh đề suy ra từ nghiệp vụ, **không phải trích xuất clause mà lần chạy H01 thực sự đã học**. Solver có thể xử lý ràng buộc ngân sách trực tiếp, hoặc học mệnh đề mạnh/khác tùy lý do đang có.

**Liên hệ code.** `new_bool_var` tạo lựa chọn POI/cung. Các literal liên kết với các cận nguyên, chẳng hạn một phát biểu dạng `t_A≥540`, cho phép lý do từ thời gian tham gia phân tích xung đột. Người viết mô hình không phải tự mã hóa mọi phút thành một Boolean.

**Quan sát.** Cột `Conflicts`, `Branches`, số mệnh đề học trong thống kê SAT. Log tiến độ chuẩn không liệt kê hết nội dung clause. Muốn khẳng định clause cụ thể cần công cụ chuyên sâu hơn; không suy ngược nó chỉ từ số conflicts.

**Hiểu nhầm/phạm vi.** “Học” ở đây là suy mệnh đề logic trong lần giải, không phải huấn luyện mô hình AI từ lịch du lịch quá khứ. Không đồng nhất số conflict với số tuyến không hợp lệ đã duyệt. [Nguồn: SatSolver và xử lý learned clauses v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_solver.h).

### 4.4. Phân nhánh và restart

**Việc cần giải quyết.** Khi suy diễn chưa đủ, solver thử một quyết định. Khi hướng hiện tại ít hữu ích, restart có thể quay lại mức gốc để chọn hướng khác trong khi vẫn tận dụng thông tin đã học.

**Minh họa.** Một nhánh ưu tiên `visit_A=1`; nhánh khác quyết định một cung hoặc cận giờ. Solver không nhất thiết chọn POI theo thứ tự A,B,C hoặc xét mọi hoán vị giống oracle. Trên H06, đổi hướng sau khi gặp các tổ hợp trễ có thể giúp sớm tìm B,A, nhưng đây chỉ là trực giác cần đo.

**API/code.** Core không khai báo `add_decision_strategy`; dùng tìm kiếm tự động. `random_seed` ảnh hưởng những lựa chọn có dùng ngẫu nhiên, không thay dữ liệu. Mã tham số có chính sách restart; nghiên cứu này không quét chúng vì chưa có giả thuyết cụ thể từ log.

**Quan sát.** `branches`, `restarts` ở thống kê cuối; seed khác có thể làm khác đường objective theo thời gian. So nhiều lần và cùng thời hạn. Cùng seed không đảm bảo wall-time giống nhau; nhiều worker còn có ảnh hưởng lịch chạy giữa các luồng.

**Hiểu nhầm/phạm vi.** Restart không có nghĩa xóa toàn bộ hiểu biết và bắt đầu một bài mới. Số restart cao không tự nó là lỗi. [Nguồn: chính sách restart v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/restart.h), [tham số tìm kiếm v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto).

### 4.5. LP relaxation, cuts và cận

**Việc cần giải quyết.** Có một nghiệm tốt chưa cho biết còn khả năng tốt hơn bao nhiêu. LP relaxation nới một phần điều kiện nguyên và dùng các quan hệ tuyến tính để suy cận; cuts thêm các bất đẳng thức đúng để làm relaxation chặt hơn. Với bài tối đa hóa, một relaxation bao chứa mọi nghiệm thật cho cận trên.

**Minh họa H01.** Nếu chỉ xét ngân sách và cho `x_i` là phần số, có thể “chọn nửa điểm” để dùng ngân sách hiệu quả. Điều đó không phải tour có thể bán cho khách, nhưng giá trị tối ưu của bài nới có thể giới hạn điểm số mà bài nguyên đạt được. LP thật của CP-SAT chứa cấu trúc khác tùy mức linearization; ví dụ này không tuyên bố nó chính là LP nội bộ.

**API/code.** `linearization_level=0` không dùng LP relaxation ở chiến lược được cấu hình; 1/2 đưa thêm cấu trúc tuyến tính/Boolean vào relaxation. Core đang dùng mức mặc định 1. Ràng buộc ngân sách và biểu thức U/T là các cấu trúc tuyến tính tự nhiên của bài du lịch.

**Quan sát.** Xem `Lp stats`, `Lp dimension`, `Lp Cut`, `lp_iterations`, `#Bound`, và tên bộ giải con `default_lp`, `max_lp`, `no_lp` khi xuất hiện. Cận tốt hơn có thể giảm nhánh nhưng LP lớn làm mỗi bước đắt hơn; “mức 2” không đồng nghĩa luôn nhanh hơn.

**Hiểu nhầm/phạm vi.** CP-SAT dùng biến nguyên không có nghĩa hoàn toàn không dùng số thực nội bộ. Cận cuối không nhất thiết chỉ đến từ LP: suy diễn, tìm kiếm và worker khác cũng đóng góp. [Nguồn: LP propagator v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/linear_programming_constraint.h), [định nghĩa linearization_level](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto).

### 4.6. LNS và portfolio nhiều worker

**Việc cần giải quyết.** Sau khi có một lịch, LNS cố định một phần nghiệm và mở một vùng quyết định để sửa, nhằm tìm lịch tốt hơn. Portfolio phân công các worker có chiến lược khác nhau: tìm nghiệm, làm chặt cận, thử không LP hoặc LP mạnh, v.v.; có thể chia sẻ kết quả hữu ích.

**Minh họa.** Với tour 40 điểm, giữ một phần quyết định và mở một nhóm điểm/cung để tái tối ưu có thể thay cụm POI ít tiện ích bằng cụm tốt hơn. Việc chọn neighborhood thật do bộ sinh cụ thể quyết định; không khẳng định nó luôn là một đoạn liên tiếp của tuyến.

**API/code.** `num_workers` là tên ưu tiên trong v9.15. Nếu nó bằng 0 thì solver còn đọc tên cũ `num_search_workers`. Baseline core đặt tên cũ bằng 1; công cụ thí nghiệm phải chọn một cách cấu hình rõ ràng, không đặt hai giá trị mâu thuẫn. `use_lns=True` chỉ cho phép thành phần này; không chứng minh nó thực sự được lên lịch hay đóng góp.

**Quan sát.** Tìm danh sách `full problem subsolvers`, `interleaved subsolvers`, thống kê `LNS stats`, số lần gọi neighborhood và nguồn nghiệm cải thiện. Bài giải xong quá sớm có thể chưa chạy LNS. Chỉ khi log có hoạt động mới được kết luận “LNS đã chạy”; chỉ biết tên worker chưa đủ kết luận nó làm tốt hơn baseline.

**Hiểu nhầm/phạm vi.** Tăng từ 1 lên nhiều worker vừa tăng tài nguyên vừa thay portfolio; không phải cùng thuật toán được tăng tốc tuyến tính. LNS giải tối ưu một neighborhood không mặc nhiên chứng minh tối ưu toàn bài. [Nguồn: cấu trúc Neighborhood/LNS v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/cp_model_lns.h), [thiết kế portfolio của nhóm phát triển](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2023.3), [tham số worker](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto).

## 5. Có nghiệm, cải thiện nghiệm và chứng minh tối ưu

### 5.1. Incumbent, bound và gap

**Incumbent** là nghiệm khả thi tốt nhất solver đang giữ. Với tối đa hóa, đặt giá trị nó là L(t). **Best objective bound** B(t) là cận trên đã biết cho tối ưu toàn cục Z*. Khi cả hai đã có ý nghĩa:

```text
L(t) ≤ Z* ≤ B(t)
gap tuyệt đối = B(t) − L(t)
gap tương đối trong báo cáo này = (B(t) − L(t)) / max(1, |L(t)|)
```

Ví dụ minh họa với H01 theo công thức hiện tại. Nếu đang có tuyến chỉ ghé A với `U=3`, `T=20`, `Z=520` và cận `B=1000`, ta biết `520≤Z*≤1000`. Khi tìm được tuyến A,B, cận dưới tăng lên 870. Nếu `B` vẫn là 1000 thì chưa thể kết luận tối ưu. Khi cận trên giảm đến 870, hai cận gặp nhau và chứng minh hoàn tất. Đây là tình huống giả định để giải thích hai cận.

**Quan sát/API.** Callback nghiệm cho biết các nghiệm mới; `solver.best_bound_callback` bắt riêng các thay đổi cận. Callback nghiệm một mình bỏ lỡ khoảng mà B giảm trong khi L đứng yên. Thu cả hai luồng sự kiện với cùng mốc thời gian, thêm trạng thái cuối. Callback Python và ghi log có chi phí, nên dùng cùng chế độ quan sát cho các cấu hình đem so.

Trước nghiệm đầu, L chưa xác định; không lấy `objective_value` mặc định để giả có một nghiệm Z=0. Lịch rỗng là một nghiệm hợp lệ về toán, nhưng solver chưa chắc đã tìm và báo nó trước khi hết hạn. B chưa được xác nhận phù hợp cũng phải là null. Thời gian có tour đầu tiên khác thời gian có nghiệm đầu tiên nếu nghiệm đầu là rỗng.

**Hiểu nhầm/phạm vi.** Đường objective phẳng không chứng minh tối ưu. Một cấu hình tìm nhiều incumbent hơn chưa chắc có chất lượng cuối tốt hơn. Bài cực ngắn có thể chỉ có một cập nhật nghiệm và sự kiện cuối. [Nguồn: callback và response API](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html#CpSolver), [mẫu dùng callback v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/docs/solver.md).

### 5.2. Hai loại trạng thái trong dự án

| Trạng thái solver | Ý nghĩa | Cách diễn giải trạng thái `TripPlan` hiện tại |
|---|---|---|
| `OPTIMAL` | Đã dừng với chứng nhận tối ưu theo điều kiện dừng đã cấu hình | Có điểm: `ok`; rỗng: `no_feasible_plan` khi nghiên cứu tối ưu chính xác |
| `FEASIBLE` | Có nghiệm, chưa chứng minh tối ưu | Có điểm: `ok` nhưng `solver.optimal=false`; rỗng: `unknown`, chưa kết luận không có tour |
| `UNKNOWN` | Chưa có nghiệm được báo khi dừng | `unknown`; không đọc giá trị biến để bịa tuyến |
| `INFEASIBLE` | Chứng minh mô hình không có nghiệm | Core ném `SolverError`, vì lịch rỗng lẽ ra luôn hợp lệ |
| `MODEL_INVALID` | Solver phát hiện mô hình không hợp lệ | Lỗi mô hình, khác với dữ liệu không có tour phù hợp |

Nguồn trạng thái: [tài liệu CP-SAT chính thức](https://developers.google.com/optimization/cp/cp_solver). `UNKNOWN` có thể do giới hạn tài nguyên; không luôn chỉ có một nguyên nhân “hết giờ”. Công cụ của nghiên cứu cần ghi điều kiện chạy, không suy chính xác lý do dừng từ tên trạng thái đơn lẻ.

`OPTIMAL` chịu ảnh hưởng gap tolerance. API cài v9.15 có mặc định `absolute_gap_limit=0.0001`, `relative_gap_limit=0`. Với objective nguyên của dự án, khoảng nhỏ hơn 1 loại được mọi giá trị nguyên tốt hơn nên vẫn đủ chứng minh tối ưu nguyên; loạt thí nghiệm không nới hai ngưỡng. Nếu một bài khác đặt relative gap dương, phải báo gap và gọi đó là tối ưu trong tolerance, không dùng nhãn để kết luận lịch rỗng là duy nhất. [Nguồn: mô tả gap trong sat_parameters.proto v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto).

Validator kiểm tính hợp lệ của lịch, không chứng minh tối ưu. Với `UNKNOWN` không có lịch, không gọi validator rồi diễn giải lỗi status là tuyến bị sai. Với `FEASIBLE` rỗng, tách “lịch rỗng toán học hợp lệ” và “chưa chứng minh không có tour”; `compare.py` hiện trả `unresolved_empty` cho trường hợp ấy.

## 6. Formulation và tham số: giả thuyết phải có bằng chứng

### 6.1. Những cải tiến mô hình có lập luận bảo toàn

Các công thức sau là **suy luận từ bài toán**, chưa tự nó chứng minh hiệu năng tốt hơn. Xem kết quả thực nghiệm để biết biến thể nào đã đo và có ích trên nhóm nào.

Gọi δ(i,j) là đường ngắn nhất trên đồ thị **có hướng**, chỉ cộng phút đi đường, bỏ qua tham quan/cửa sổ. Vì mọi hành trình thật từ i đến j có thời gian đi đường ít nhất δ(i,j), đây là cận dưới an toàn dù ma trận gốc không thỏa bất đẳng thức tam giác. Tuyệt đối không dùng `m_0i` hoặc `m_i0` như cận dưới cho đường qua điểm khác: đường trực tiếp có thể chậm hơn đường vòng.

Đối với điểm được chọn:

```text
E_i = max(S + δ(0,i), o_i)
L_i = min(c_i − d_i, D − d_i − δ(i,0))
t_i ∈ [E_i,L_i]
a_i ≥ S + δ(0,i), a_i ≤ L_i
```

Nếu `E_i>L_i`, điểm không thể được chọn. Nếu `E_i+d_i+m_ij`, sau khi xét mở cửa j, vượt `L_j`, cung trực tiếp i→j không thể nằm trong tuyến. Cung xuất phát dùng chính xác `S+m_0j`; cung về dùng chính xác `E_i+d_i+m_i0`. Các kiểm tra này chỉ bỏ cung không thể dùng; không thay mọi chi phí bằng δ trong objective hoặc lịch thật.

Miền của điểm bỏ qua vẫn phải chứa S; biến phụ max vẫn phải chứa `max(S,o_i)` kể cả ngoài thời hạn chuyến đi. Có thể dùng ràng buộc có điều kiện hoặc miền hợp gồm `{S}` và miền selected, nhưng phải chứng minh và kiểm với oracle.

Một bất đẳng thức suy ra khác là `T+Σd_ix_i≤H`, do bỏ phần chờ không âm khỏi tổng thời gian. Nó có thể giúp propagation/LP nhìn thấy giới hạn tổng thể sớm hơn. Thêm ràng buộc đúng cũng có chi phí, phải đo tổng thời gian gồm preprocessing/build.

**Hint khả thi.** Một cách dựng lịch tham lam có thể cho một tuyến hợp lệ rồi điền `add_hint(var,value)`. Tính lại cả chờ, cửa sổ, tiền và chiều về trước khi dùng. Với ma trận phi metric, không tìm được tuyến một điểm chưa chứng minh không tồn tại tuyến nhiều điểm. Hint không phải lời giải tối ưu, không được thay oracle; solver được phép bỏ mọi quyết định gợi ý. [Nguồn: `add_hint` API](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html#CpModel.add_hint).

### 6.2. Bảng tham số đã nghiên cứu

Đối chiếu API cài đặt và [sat_parameters.proto tại tag v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto). Bảng này ghi ý nghĩa/giả thuyết; số lượt và kết quả thật nằm trong báo cáo thực nghiệm.

| Yếu tố | Giá trị nền | Giả thuyết và điều kiện khảo sát | Rủi ro khi đọc kết quả |
|---|---|---|---|
| `linearization_level` | 1 | So 0/1/2 ở **1 worker**: bỏ LP có thể rẻ hơn; LP mạnh hơn có thể cải thiện B | Nhiều worker có subsolver riêng, không quy toàn portfolio về một mức duy nhất |
| `num_workers` / tên cũ | Core đặt `num_search_workers=1` | So với nhiều worker phù hợp máy để kiểm portfolio và tài nguyên | Thay worker không phải so cùng lượng CPU; khai báo rõ |
| `random_seed` | 0 | Lặp nhiều seed để nhìn độ biến động đường tìm kiếm | Seed solver khác seed sinh dữ liệu; cả hai phải lưu |
| `max_time_in_seconds` | Core 10 giây | Cùng thời hạn cho baseline và ứng viên; pilot chọn hạn vừa sức | Đây là ngân sách solve, không bao gồm toàn bộ preprocessing/build/export |
| `cp_model_presolve` | true | Chỉ thử tắt khi log cho thấy chi phí presolve đáng khảo sát | Có thể giảm thời gian khởi động nhưng làm tìm kiếm tệ hơn |
| `cp_model_probing_level` | 2 | So 0 khi `[Probe]` chiếm nhiều thời gian hoặc muốn tách tác động | Ít suy diễn ban đầu có thể làm số nhánh tăng |
| Có/không hint | Core không hint | Có thể giảm thời gian có tour không rỗng đầu tiên | Phải tính cả chi phí tạo hint; không coi hint được solver dùng nếu chưa kiểm log |
| `absolute_gap_limit`, `relative_gap_limit` | 1e-4 và 0 | Giữ nguyên hoặc đặt chặt hơn; không là núm để làm đẹp tỷ lệ OPTIMAL | Objective nguyên của dự án khác objective thực; luôn kiểm khoảng L/B |
| `log_search_progress` và callback | Core không bật log/callback | Bật ở harness để giải thích diễn tiến; lưu cả nghiệm và cận | Quan sát có overhead; cùng chế độ giữa các cấu hình |
| `use_lns` | true trong thư viện | Đọc log để biết thực sự có LNS; không mặc nhiên đo riêng LNS | “Được phép” khác “được gọi” và khác “có đóng góp” |

Chọn cấu hình trên tập tuning đã định trước, rồi khóa lựa chọn để đánh giá trên tập held-out. Không xem held-out để liên tục chọn lại và vẫn gọi nó là giữ riêng. Bài cài sẵn tuyến chỉ bảo đảm tồn tại một nghiệm; không cho biết tối ưu.

### 6.3. Đọc một kết quả khảo sát có thật: tuning

**Quan sát:** `tuning/rows.json` có 96 lượt = 6 bài × 8 cấu hình × 2 seed (0,1), mỗi lượt 2 giây. Tất cả cấu hình chứng minh tối ưu 10/12 lượt. Hai lượt còn lại đều ở T40-loose; bảng dưới giữ nguyên cả UNKNOWN:

| Cấu hình | OPTIMAL / FEASIBLE / UNKNOWN | U của T40-loose, seed 0 / 1 | T, seed 0 / 1 | Z, seed 0 / 1 |
|---|---|---|---|---|
| baseline | 10 / 2 / 0 | 24 / 24 | 115 / 94 | 11429 / 11450 |
| lin0 | 10 / 2 / 0 | 27 / 27 | 152 / 135 | 12835 / 12852 |
| lin2 | 10 / 0 / 2 | chưa có / chưa có | — / — | — / — |
| workers4 | 10 / 2 / 0 | 27 / 27 | 81 / 81 | 12906 / 12906 |
| bounds | 10 / 0 / 2 | chưa có / chưa có | — / — | — / — |
| prune | 10 / 2 / 0 | 24 / 24 | 95 / 94 | 11449 / 11450 |
| redundant | 10 / 2 / 0 | 22 / 17 | 109 / 95 | 10473 / 8082 |
| hint | 10 / 2 / 0 | 24 / 25 | 110 / 133 | 11434 / 11892 |

Đây là những bài học cơ chế rút ra được mà không phóng đại:

- **Nghiệm tốt và cận chặt là hai trục.** Lin0 cho U=27, tốt hơn baseline U=24 trên bài khó, nhưng B lần lượt 34151/35113, yếu hơn B=14828 của baseline. Bỏ LP giúp incumbent ở những lượt này, không giúp chứng minh tối ưu. Chưa đủ để đổi mặc định.
- **Miền chặt đúng về toán vẫn có thể chạy chậm.** `bounds` đã qua kiểm đúng nhưng chưa có nghiệm sau 2 giây ở hai lượt T40-loose. Cận B=14824 vẫn được ghi; U/T/Z là null. Không điền 0 để diễn giải thành lịch rỗng.
- **Ràng buộc dư có thể đổi heuristic theo hướng bất lợi.** `redundant` có B=14374 chặt hơn baseline trên bài khó nhưng incumbent U kém hơn. Đây là hồi quy chất lượng trong hạn, dù ràng buộc vẫn bảo toàn bài toán.
- **Hint cải thiện khởi động không phải bảo đảm nghiệm cuối tốt nhất.** T40-loose có tour đầu tiên khoảng 0,081–0,084 giây với hint, so khoảng 0,116–0,118 giây baseline (đồng hồ trước solve). Cần thêm chi phí tạo hint để so đầu cuối; xem JSON chứ không chỉ con số này.
- **Workers4 là thử tài nguyên.** Cùng U=27 nhưng T=81 tốt hơn các lượt lin0 đã đo; log mục 7.3 xác nhận có nhiều chiến lược và LNS hoạt động. Không chuyển kết quả này thành “4 worker luôn nhanh gấp 4”.

Lin0 là ứng viên đơn worker từ tuning; workers4 được xem riêng về tài nguyên. Lựa chọn đã khóa trong `experiments/cp_sat/selection.json` trước khi chạy holdout: baseline, lin0, workers4; seed 11/22/33; cùng hạn 2 giây. Không thử thêm tổ hợp vì lợi ích quan sát tập trung ở một bài tuning khó, chưa đủ căn cứ cho một tổ hợp tổng quát. Quyết định cuối dựa thêm holdout trong [báo cáo kết quả](CP_SAT_KET_QUA_THUC_NGHIEM.md), không chọn lại theo chính bảng tuning rồi tuyên bố đã tổng quát hóa. Presolve/probing đã nghiên cứu ý nghĩa nhưng không quét thêm vì pilot/tuning chưa cung cấp lý do đủ rõ cho một loạt bổ sung.

### 6.4. Holdout: bằng chứng để giữ mặc định

**Quan sát:** `holdout/rows.json` có 54 lượt = 6 bài chưa dùng chọn cấu hình × 3 cấu hình đã khóa × seed 11/22/33, cùng hạn 2 giây. Cả 54 lượt qua validator, không UNKNOWN hoặc lỗi. Mỗi cấu hình có **15/18 OPTIMAL, 3/18 FEASIBLE**; các lượt chưa chứng minh đều ở H40-loose.

| Seed | Baseline U / T / Z | Lin0 U / T / Z | Workers4 U / T / Z |
|---:|---|---|---|
| 11 | 19 / 78 / 9061 | 21 / 119 / 9982 | 23 / 155 / 10908 |
| 22 | 21 / 99 / 10002 | 22 / 141 / 10441 | 24 / 138 / 11406 |
| 33 | 22 / 90 / 10492 | 22 / 121 / 10461 | 23 / 138 / 10925 |

Lin0 tốt hơn baseline ở hai seed của bài khó nhưng kém ở seed 33: cùng U=22, đi đường thêm 31 phút, nên Z giảm 31. Cận trên lin0 còn khoảng 33189–34151, trong khi baseline khoảng 11927–11928. Đây là ví dụ rõ ràng vì sao nghiệm tốt hơn ở tuning không đủ để đổi mặc định và vì sao chỉ nhìn U cũng có thể bỏ sót hồi quy mục tiêu thứ hai.

Workers4 tốt hơn baseline ở cả ba seed của bài khó này, song vẫn chưa chứng minh tối ưu và dùng thêm tài nguyên/portfolio khác. Kết quả cho phép giữ nó như một tùy chọn chất lượng nghiệm có điều kiện, không khẳng định lợi ích rộng trên mọi máy hoặc mọi phân bố đầu vào.

**Quyết định cuối:** giữ nguyên formulation và mặc định production (1 worker, seed 0, linearization mặc định 1, hạn mặc định 10 giây). Các biến thể nằm riêng trong harness để học và chạy lại. Lin0 là tùy chọn thử nghiệm có đánh đổi giữa incumbent và bound; workers4 là tùy chọn dùng thêm tài nguyên. Không tăng tỷ lệ chứng minh tối ưu ở holdout, và không có bằng chứng đủ rộng để thay mặc định. Sáu bài giữ riêng với ba seed là sáu đầu vào, không phải 18 bài độc lập; giới hạn mẫu cần được giữ trong cách phát biểu kết luận.

## 7. Đọc log thực tế của dự án

### 7.1. H01: đọc từng nhóm dòng có thật

Nguồn **quan sát thực tế**: `experiments/cp_sat/results/initial-H01.log`, baseline nguyên bản, seed 0, 1 worker, thời hạn 10 giây. Các trích đoạn dưới đây bỏ những dòng không cần thiết; không phải một log liên tục đầy đủ.

```text
Starting CP-SAT solver v9.15.6755
Parameters: random_seed: 0 max_time_in_seconds: 10 log_search_progress: true num_search_workers: 1
#Variables: 26 (#bools: 15 in objective) (23 primary variables)
  - 16 Booleans in [0,1]
  - 3 in [0,1439]
  - 7 in [480,660]
#kCircuit: 1
#kLinMax: 3 (#expressions: 6)
```

Có 3 Boolean chọn điểm, 12 Boolean cung có hướng và 1 Boolean empty = 16. Sáu biến arrival/start cộng return = 7 biến thời gian [480,660]. Ba biến phụ max ở [0,1439]. Tổng 26. Cụm `15 in objective` gồm 3 visit và 12 cung; empty không trực tiếp có hệ số mục tiêu. Đây là kiểm đếm từ mô hình thật, giúp phát hiện thiếu cung chiều về hoặc thừa biến ngoài ý định.

```text
[Probe] #probed=58 #new_bounds=6 #new_binary_clauses=54
  - rule 'lin_max: converted to equality' was applied 3 times.
  - rule 'presolve: iteration' was applied 2 times.
Presolved optimization model '': (model_fingerprint: 0x6da6553fe83402ff)
#Variables: 23 (#bools: 15 in objective) (23 primary variables)
  - 6 in [480][490,620]
```

**Quan sát:** presolve có nhiều vòng, phép max được đổi thành đẳng thức, mô hình còn 23 biến. Miền `[480][490,620]` là hợp của giá trị quy ước 480 khi bỏ điểm và khoảng 490…620; nó không phải khoảng liên tục 480…620. **Suy luận theo H01:** mọi POI mở từ 480 và arrival đã ≥480 nên max bằng arrival, giải thích vì sao biến phụ có thể được rút gọn. `[Probe]` báo đã suy thêm cận/mệnh đề; không thể biết nội dung mọi mệnh đề chỉ từ số đếm.

```text
#Bound   0.03s best:-inf  next:[-120,1086] initial_domain
Starting search at 0.03s with 1 workers.
1 full problem subsolver: [main]
#Bound   0.03s best:-inf  next:[-120,1056] main
#1       0.03s best:694   next:[695,1056] main
#Bound   0.03s best:694   next:[695,1046] main
#Bound   0.03s best:694   next:[695,875]  main
#2       0.03s best:875   next:[]         main
#Done    0.03s main
```

`best:-inf` nghĩa chưa báo incumbent; không phải tour có điểm âm vô hạn. Cận trên lần lượt 1086, 1056, 1046, 875. Nghiệm đầu có Z=694; sau đó có hai lần cận giảm **mà incumbent không đổi**. Đây là bằng chứng cụ thể cho lý do phải thu best-bound callback riêng. Nghiệm thứ hai đạt 875, không còn giá trị tốt hơn trong `next`, rồi tìm kiếm kết thúc. Thời gian hiển thị làm tròn 0,01 giây nên nhiều sự kiện cùng `0.03s` vẫn xảy ra theo thứ tự khác nhau; không lấy timestamp làm định danh duy nhất.

Từ công thức H01 và phạm vi T, có thể **suy luận** nghiệm Z=694 có U=4,T=30; log chuẩn không trực tiếp chứa U/T hoặc tuyến của nghiệm đầu. JSON callback của harness sẽ ghi chúng trực tiếp trong những lần đo tiếp theo. Dòng `Starting ... hint search` trong log đầy đủ không có nghĩa người dùng đã cung cấp hint: baseline này không gọi `add_hint`.

```text
status: OPTIMAL
objective: 875
best_bound: 875
conflicts: 0
branches: 57
restarts: 0
lp_iterations: 10
walltime: 0.03028
```

Kết luận của **lần chạy này**: tối ưu chính xác 875, 57 nhánh và 10 vòng lặp LP. Không có conflict hay restart được báo; ví dụ CDCL tại mục 4.3 là minh họa cơ chế, không phải sự kiện đã xảy ra ở H01 này. Log chỉ liệt kê `main`, không cung cấp bằng chứng LNS đã chạy. Thời gian 0,03028 giây là solver wall-time của một lượt, không phải thời gian có thể hứa hẹn cho mọi lần chạy, cũng không gồm toàn bộ dựng mô hình.

Cuối file có JSON thực tế: tuyến A,B; A 08:10–08:40, B 08:50–09:20, về 09:30; U=5,T=30,Z=875. Giá trị này khớp phần tính tay ở mục 3.8.

### 7.2. Quy trình đọc một log mới

Khi đọc log cần làm đúng thứ tự:

1. Kiểm version, tham số, fingerprint và cấu hình worker.
2. So mô hình đầu với sau presolve; xem thời gian từng khâu.
3. Phân biệt dòng nghiệm `#1`, `#2`, … với `#Bound`; `best` là incumbent, khoảng `next` là miền objective còn đang xét, không phải U/T.
4. Xem tên bộ giải con thật sự được lên lịch và thống kê hoạt động.
5. Kết luận từ status cuối, objective, best_bound, gap và điều kiện dừng; không kết luận từ sự im lặng của log.
6. So với JSON callback để đọc U/T của từng nghiệm; log objective chuẩn không tự cho biết hai tổng đó.

### 7.3. T40-loose: chỉ kết luận LNS sau khi thấy hoạt động

Nguồn **quan sát thực tế**: `experiments/cp_sat/results/tuning/trials/066-T40-loose-workers4-s0.log`, 4 worker, seed 0, hạn 2 giây. Callback log ở run này nối một số message liền nhau; trích đoạn dưới tách lại dòng tại ranh giới message để dễ đọc, giữ nguyên nội dung các dòng được trích.

```text
3 full problem subsolvers: [core, default_lp, no_lp]
1 first solution subsolver: [fj]
#1       0.10s best:11489 next:[11490,35113] rens_pump_lns (d=5.00e-01 s=6 t=0.10 p=0.00 stall=0 h=base)
#Bound   0.12s best:11489 next:[11490,14830] default_lp
#2       0.14s best:12906 next:[12907,14830] graph_cst_lns (d=5.00e-01 s=11 t=0.10 p=0.00 stall=0 h=base)
#Bound   0.17s best:12906 next:[12907,14828] default_lp
LNS stats                Improv/Calls  Closed  Difficulty  TimeLimit
       'graph_arc_lns':           0/3     67%    6.92e-01       0.10
       'graph_cst_lns':           1/3    100%    8.76e-01       0.10
           'rins/rens':           1/4     75%    8.21e-01       0.10
```

Ở đây đã có bằng chứng LNS **được gọi**, và dòng `#2` quy cập nhật incumbent 12906 cho `graph_cst_lns`; các dòng `#Bound` quy cải thiện cận cho `default_lp`. Điều quan sát phù hợp với ý tưởng portfolio có thành phần tìm nghiệm và thành phần cải thiện cận. `Closed=100%` ở một loại neighborhood không có nghĩa 100% không gian nghiệm toàn bài đã được giải. Cuối lượt vẫn `FEASIBLE`, L=12906, B=14828, gap tuyệt đối 1922; chưa chứng minh tối ưu.

Không thể từ một log này suy mức tăng U là do riêng LNS gây ra: số worker, thành phần tìm kiếm và tương tác chia sẻ đều đã thay đổi. Muốn tách quan hệ nhân quả cần một thí nghiệm ablation riêng; nghiên cứu hiện tại chỉ chứng minh thành phần có hoạt động và báo kết quả cấu hình tổng thể.

## 8. Đọc kết quả thực nghiệm mà không tự đánh lừa mình

- Trước hết là tính đúng: validator, oracle ở bài nhỏ, U/T/Z khớp với đáp án. Một biến thể nhanh hơn nhưng sai một ca không phải cải tiến.
- Tách thời gian chuẩn bị, dựng model, solve và tổng. Tiền xử lý rút ngắn solve nhưng làm tổng dài hơn vẫn là kết quả có ý nghĩa cần báo.
- Tách “có nghiệm”, “có tour không rỗng”, “chứng minh tối ưu”. Bài chỉ có lịch rỗng không có thời gian tìm tour; để null/không áp dụng, không điền 0.
- Báo cả tỷ lệ chứng minh tối ưu và phân bố thời gian. Không tính tốc độ chỉ trên ca dễ đã giải xong rồi bỏ các ca hết hạn.
- Trên cùng bài, hai cấu hình đều tối ưu chính xác phải có cùng Z; với W như trên còn phải có cùng U và T. Thứ tự tuyến có thể khác.
- Biểu đồ L/B bậc thang mô tả những gì đã quan sát, không nội suy việc solver đã biết giữa hai callback. Khoảng chưa có nghiệm không vẽ như Z=0.
- “Coverage” nếu dùng ở đây là tỷ lệ kịch bản/ca được kiểm hoặc tỷ lệ ca giải/chứng minh được; số nghiệm cải thiện không cho biết phần trăm không gian nghiệm đã thăm.
- Kết quả trên dữ liệu sinh 10/20/40 điểm là bằng chứng trong phân bố đã khai báo. Không tự chuyển thành cam kết cho dữ liệu giao thông thực tại Đà Nẵng hoặc mọi máy.
- Hàm tiện ích hiện cộng số nhãn khớp và thưởng mỗi điểm 1. Nó có phản ánh sở thích thật hay không là câu hỏi nghiệp vụ khác; không sửa công thức để tạo kết quả tối ưu hóa đẹp hơn.

## 9. Nguồn và cách kiểm phiên bản

Nguồn chính thức đã mở đọc ngày 15/11/2026:

1. [CP-SAT solver, Google Developers](https://developers.google.com/optimization/cp/cp_solver): khái niệm, miền nguyên, trạng thái.
2. [sat_parameters.proto, v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto): tên tham số, defaults, gap và worker alias.
3. [Perron, Didier, Gay — The CP-SAT-LP Solver, CP 2023](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2023.3): kiến trúc phối hợp CP/SAT/LP/portfolio; đây là bài tóm tắt tham luận, không phải tài liệu định nghĩa mọi default của 9.15.
4. [Python API](https://or-tools.github.io/docs/pdoc/ortools/sat/python/cp_model.html): circuit/max/hint/callback. Trang online có thể cập nhật; nghiên cứu đã đối chiếu `inspect.getdoc`, đường dẫn module và thuộc tính ở thư viện cài 9.15.6755.
5. [Channeling v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/docs/channeling.md), [dùng solver v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/docs/solver.md): enforcement và cách điều khiển/quan sát solver.
6. [Presolve](https://github.com/google/or-tools/blob/v9.15/ortools/sat/cp_model_presolve.h), [integer propagation](https://github.com/google/or-tools/blob/v9.15/ortools/sat/integer.h), [SAT](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_solver.h), [LP](https://github.com/google/or-tools/blob/v9.15/ortools/sat/linear_programming_constraint.h), [LNS](https://github.com/google/or-tools/blob/v9.15/ortools/sat/cp_model_lns.h): các lớp và chú thích thiết kế ở tag đúng phiên bản.

Không lấy số liệu thời gian từ tài liệu OR-Tools áp vào dự án. Không suy tên tham số từ một bài blog cũ. Các giá trị defaults nêu trên được đọc trực tiếp bằng `CpSolver().parameters`, không chỉ từ trang web.

## 10. Câu hỏi ôn tập và câu hỏi giảng viên có thể hỏi

**1. OR-Tools và CP-SAT có phải một thứ?** Không. OR-Tools là bộ công cụ; CP-SAT là một bộ giải trong đó. `planner.py` xây mô hình để CP-SAT xử lý.

**2. Vì sao chỉ nói “chọn điểm tiện ích cao nhất” chưa mô tả đủ thuật toán?** Vì tuyến cần đồng thời thỏa ngân sách, cửa sổ mở cửa, thời lượng, thứ tự di chuyển và quay về. Điểm tốt riêng lẻ có thể chặn tổ hợp tốt hơn.

**3. `only_enforce_if(x)` có làm x đúng khi bất đẳng thức đúng?** Không; chỉ có chiều x⇒ràng buộc. Muốn tương đương cần mô hình hóa chiều ngược riêng.

**4. Bỏ self-loop thì sao?** POI không tham gia vòng không có cung để biểu diễn việc bỏ; circuit có thể buộc hoặc báo không phù hợp với ý định chọn tập con.

**5. Tại sao depot cũng cần self-loop?** Để biểu diễn không đi đâu. Liên kết e với số điểm ngăn vòng POI tách khỏi depot.

**6. Tại sao biến quay về không dùng chung với giờ xuất phát?** Cùng một vòng địa lý được đi trong thời gian tiến lên; chung một biến sẽ đòi giờ đầu bằng giờ cuối dù có thời lượng dương.

**7. H06 chờ bao nhiêu phút? Có cộng vào T không?** B,A đến A 08:50, mở 09:00 nên chờ 10 phút. T vẫn 30 phút đi đường; tổng elapsed 100 phút gồm 30 đi đường, 60 tham quan, 10 chờ.

**8. Tại sao biến phụ max phải đủ rộng khi điểm không được chọn?** Vì phép max không có enforcement theo x; điểm mở sau hạn chuyến đi vẫn làm biến phụ nhận giờ mở, dù arrival/start quy ước về S.

**9. Vì sao chỉ cần trọng số H?** Mỗi lượt ghé chiếm ít nhất một phút và lịch rỗng có T=0, nên T nằm trong [0,H−1]. Nếu hai lịch chênh nhau một điểm U thì lịch có U cao hơn thắng ít nhất H−(H−1)=1 điểm Z. Khi U bằng nhau, lịch ít phút đi đường hơn thắng.

**10. Tối ưu rỗng bằng 0 cho biết gì?** Khi tối ưu chính xác và công thức hiện tại, không có tour không rỗng khả thi, vì mọi tour như vậy có Z≥1. `FEASIBLE` rỗng chưa cho kết luận đó.

**11. Validator pass có đủ bảo đảm tối ưu?** Không. Cần chứng nhận solver đúng điều kiện hoặc oracle độc lập trên bài nhỏ. Validator cũng không bắt buộc earliest start bằng đúng max; compare kiểm thêm.

**12. Oracle khác solver ở đâu và vì sao phải độc lập?** Oracle vét tuyến rồi tự tính khả thi/mục tiêu từ JSON. Nếu dùng lại hàm planner để đánh giá, một lỗi chung có thể làm hai bên cùng sai mà vẫn “khớp”.

**13. Có được bỏ POI vì đường trực tiếp đi-về quá dài?** Không với ma trận phi metric. Đường vòng qua POI khác có thể nhanh hơn; chỉ dùng cận dưới đã chứng minh như shortest paths trên đồ thị có hướng.

**14. Nhiều nghiệm cải thiện nghĩa là khám phá nhiều phần trăm không gian nghiệm hơn?** Không. Không có mẫu số hoặc phép đếm coverage không gian; số incumbent chỉ mô tả diễn tiến đã báo.

**15. Objective đứng yên 2 giây có thể dừng và gọi tối ưu?** Không. Phải xem B và điều kiện dừng; solver có thể đang chứng minh không còn nghiệm tốt hơn.

**16. CP-SAT có “học từ người dùng” không?** Conflict learning học mệnh đề logic trong lần giải, không học sở thích qua machine learning. Tiện ích do công thức Python quyết định.

**17. Tại sao linearization 2 có thể chậm hơn 0?** Cận mạnh hơn có chi phí dựng/giải LP và cuts; bài có cấu trúc phù hợp propagation có thể lợi từ không LP. Cần đo trên cùng bài.

**18. Vì sao so 1 worker và 4 worker phải báo tài nguyên?** Vì lượng CPU và thành phần portfolio thay đổi. Wall-time tốt hơn không tự đồng nghĩa hiệu quả CPU cao hơn.

**19. Seed cố định có đảm bảo tái lập từng microsecond?** Không. Nó cố định một số lựa chọn ngẫu nhiên; lịch điều phối máy, luồng và overhead vẫn ảnh hưởng wall-time, nhất là multiworker.

**20. Một hint tốt có thể làm mất nghiệm tối ưu?** `add_hint` đúng nghĩa không thêm ràng buộc ép; không loại nghiệm. Nhưng cố định biến theo hint bằng `add(x==...)` sẽ đổi bài toán.

**21. Vì sao phải giữ tập đánh giá riêng?** Chọn cấu hình bằng tuning dễ phù hợp riêng các bài đã xem. Held-out kiểm mức khái quát dưới cùng quy trình; nhiều seed đánh giá độ biến động nhưng không thay thế đa dạng bài.

**22. Nếu không có cải tiến rõ ràng, nghiên cứu thất bại không?** Không. Giữ baseline là quyết định đúng khi dữ liệu chưa đủ chứng minh lợi ích; công cụ đo, kiểm đúng và hiểu cơ chế vẫn là kết quả của nhiệm vụ.
