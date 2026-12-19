# Greedy giúp CP-SAT lập lịch tốt hơn đến đâu?

Trên cùng 300 yêu cầu, số ca có lịch hợp lệ **tăng 60 ca** khi thêm gợi ý Greedy, từ **80%** thành **100%**. Riêng nhóm Large, CP-SAT gốc tìm được 51/100 lịch, còn bản có gợi ý tìm được 100/100. Trong 300 ca, hai cách chứng minh được tối ưu lần lượt ở 177 và 178 ca.

## Kết quả 8 chỉ số

Hai cột CP-SAT dùng cùng bộ giải. Ở cột có gợi ý, Greedy xếp một lịch trước rồi CP-SAT tìm cách cải thiện. Cột Greedy riêng dừng ngay sau khi xếp lịch và kiểm tra kết quả.

| STT | Chỉ số | CP-SAT gốc | CP-SAT + Greedy Hint | Greedy riêng |
| ---: | --- | ---: | ---: | ---: |
| 1 | Feasibility Rate · Có lịch | 240/300 (80%) | 300/300 (100%) | 300/300 (100%) |
| 2 | Constraint Violations · Số lỗi | 0 lỗi / 240 lịch | 0 lỗi / 300 lịch | 0 lỗi / 300 lịch |
| 3 | Objective Value · Trung vị Z | 2.448 (240 lịch) | 2.851,5 (300 lịch) | 2.800,5 (300 lịch) |
| 4 | Optimality Gap · Trung vị | 0% (240 lịch) | 0% (300 lịch) | — |
| 5 | Optimality Rate · Đã chứng minh tối ưu | 177/300 (59%) | 178/300 (59,33%) | — |
| 6 | Solving Time · Trung vị | 0,2042 s | 0,2055 s | 0,0013 s |
| 7 | P95 Latency · Toàn trình | 10,0891 s | 10,1577 s | 0,0593 s |
| 8 | Scalability · Tỷ lệ có lịch khi tăng quy mô | 100% → 89% → 51% | 100% → 100% → 100% | 100% → 100% → 100% |

- **Dòng 1 và 5** tính trên cả 300 yêu cầu. Lịch hợp lệ phải ghé ít nhất một nơi. Dòng 2 chỉ đếm lỗi trên lịch đã kiểm. Ca chưa có lời giải vẫn được tính vào thời gian chạy.
- **Dòng 3 và 4** chỉ dùng các ca có số đo. Mỗi phương pháp có thể tìm được lịch cho những yêu cầu khác nhau, nên chỉ so điểm Z khi ghép đúng cùng một ca. Gap trung vị bằng 0% cho biết ít nhất một nửa số lịch được đo có gap bằng 0.
- **Dấu —** ở cột Greedy có nghĩa là thuật toán này không tính cận trên và không tự chứng minh tối ưu.
- **Dòng 6 và 7** đo bằng giây. Trung vị là mốc ở giữa khi xếp từ nhanh đến chậm. P95 là thời gian của lượt thứ 285 trong 300 lượt nếu xếp theo tổng thời gian xử lý.
- **Dòng 8** đọc từ Small (5–10 điểm) qua Medium (11–30) đến Large (31–100). Mỗi nhóm có 100 yêu cầu.

## Những ca nào thay đổi khi thêm gợi ý?

Trong 60 ca CP-SAT gốc trả về `UNKNOWN`, có **60 ca tìm được lịch** khi thêm gợi ý. Số ca chỉ CP-SAT gốc tìm được lịch là 0. Có 2 ca mới chứng minh được tối ưu và 1 ca trước đây đã chứng minh được nhưng lần này chưa chứng minh được.

![Số lịch hợp lệ và số lịch tối ưu trong mỗi nhóm](coverage-optimality.png)

Nhìn bên trái để biết khách có nhận được lịch hay không. Bên phải cho biết có bao nhiêu ca đã chắc chắn không còn lịch nào tốt hơn. Mỗi cặp cột cùng nhóm dùng đúng 100 yêu cầu như nhau.

> **Cùng điểm, khác mức chắc chắn.** Ở ca `B5-large-015`, hai cách đều đạt 15 điểm thưởng và cần 48 phút đi đường. CP-SAT gốc hết 10 giây khi vẫn chưa loại trừ khả năng có lịch tốt hơn. Khi có gợi ý Greedy, CP-SAT chứng minh được điểm này là tối ưu sau 9,47 giây.

## Chất lượng lịch và thời gian chờ

Trong 240 ca cả hai cùng có lịch, CP-SAT + Greedy Hint đạt điểm Z **cao hơn ở 30 ca**, bằng ở 201 ca và thấp hơn ở 9 ca. Ca chỉ một bên có lịch được tính riêng ở trên. Hai lịch cùng Z có thể khác tuyến.

- **Điểm tăng** ở 10 ca nhờ có thêm điểm thưởng và 20 ca nhờ bớt phút đi đường khi điểm thưởng bằng nhau.
- **Điểm giảm** ở 2 ca do ít điểm thưởng hơn và 7 ca do đi đường lâu hơn khi điểm thưởng bằng nhau.

Để so sánh trên **cùng tập yêu cầu**, bảng sau chỉ lấy các ca mà cả hai cách đều trả được lịch. Mỗi cột ghi trung vị riêng. Hai dòng cuối tách riêng các ca Large trong tập này.

| Phạm vi | Phương pháp | Z | U | T (phút) | Gap (%) |
| --- | --- | ---: | ---: | ---: | ---: |
| Cả ba nhóm (240 ca) | CP-SAT gốc | 2.448 | 6 | 54 | 0 |
| Cả ba nhóm (240 ca) | CP-SAT + Greedy Hint | 2.468 | 6 | 52,5 | 0 |
| Large (51 ca) | CP-SAT gốc | 2.852 | 8 | 42 | 237,06 |
| Large (51 ca) | CP-SAT + Greedy Hint | 2.852 | 8 | 35 | 226,14 |

![Điểm trên từng cặp lịch và thời gian toàn trình P95](quality-latency.png)

Bảng bên trái đếm số lần điểm Z thay đổi khi thêm gợi ý. Cột bên phải đo thời gian của toàn bộ lượt trong từng nhóm, gồm cả những lượt chưa có lịch.

**Thời gian tạo và gắn lịch gợi ý** có trung vị 3,62 mili giây. Đồng hồ 10 giây của CP-SAT chỉ bắt đầu sau bước này. P95 toàn trình tính cả chuẩn bị, dựng mô hình, gợi ý nếu có, giải, đọc và kiểm tra kết quả. Vì thế P95 có thể lớn hơn 10 giây.

Điểm thưởng U càng cao càng tốt. Nếu U bằng nhau thì ưu tiên lịch có T phút di chuyển ít hơn. Với H là số phút của chuyến đi, điểm xếp lịch được tính bằng `Z = (H + 1) × U − T`. Gap tương đối được tính bằng `100 × (cận trên − Z) / max(1, |Z|)` và có thể vượt 100%.

Mỗi dòng dưới đây lấy ca có nhiều điểm ứng viên nhất trong từng tình huống. Bạn có thể tìm lại mã ca trong [bảng đối chiếu](paired.csv).

| Tình huống | Mã ca | Số điểm ứng viên | CP-SAT gốc | CP-SAT + Greedy Hint |
| --- | --- | ---: | --- | --- |
| Có thêm lịch | `B5-large-099` | 99 | UNKNOWN | U = 18, T = 60 phút |
| Điểm tăng | `B5-large-100` | 100 | U = 4, T = 71 phút | U = 5, T = 39 phút |
| Điểm giảm | `B5-large-063` | 74 | U = 19, T = 53 phút | U = 17, T = 45 phút |

## Nếu chỉ dùng Greedy thì sao?

Lịch Greedy chạy riêng trùng thứ tự địa điểm với lịch dùng làm gợi ý ở cả 300 ca. Trong 300 ca cả hai cùng có lịch, CP-SAT + Greedy Hint đạt điểm Z **cao hơn ở 149 ca**, bằng ở 151 ca và thấp hơn ở 0 ca.

Trong **179 ca** mà ít nhất một lượt CP-SAT đã chứng minh tối ưu, Greedy chạy riêng đạt cùng điểm tối ưu ở **94 ca**. Đây là kết quả đối chiếu sau khi chạy. Bản thân Greedy không cung cấp bằng chứng tối ưu.

## Chi tiết theo số địa điểm

U, T, gap và thời gian giải đều là trung vị riêng của từng cột. P95 tính trên toàn bộ lượt trong nhóm. Thời gian giải của Greedy chỉ tính bước chọn và chèn địa điểm. Hai hàng CP-SAT chỉ tính bước tìm kiếm của bộ giải.

| Nhóm | Phương pháp | Có lịch | Tối ưu | U | T (phút) | Gap | Giải (s) | P95 (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Small | CP-SAT gốc | 100/100 | 100/100 | 5 | 73 | 0% | 0,0061 | 0,019 |
| Small | CP-SAT + Greedy Hint | 100/100 | 100/100 | 5 | 73 | 0% | 0,0056 | 0,02 |
| Small | Greedy riêng | 100/100 | — | 5 | 70 | — | 0,0002 | 0,001 |
| Medium | CP-SAT gốc | 89/100 | 71/100 | 7 | 53 | 0% | 0,2042 | 10,0108 |
| Medium | CP-SAT + Greedy Hint | 100/100 | 70/100 | 7 | 56 | 0% | 0,2055 | 10,027 |
| Medium | Greedy riêng | 100/100 | — | 7 | 60 | — | 0,0014 | 0,0132 |
| Large | CP-SAT gốc | 51/100 | 6/100 | 8 | 42 | 237,06% | 10,0024 | 10,1075 |
| Large | CP-SAT + Greedy Hint | 100/100 | 8/100 | 11 | 39,5 | 202,6% | 10,0029 | 10,2254 |
| Large | Greedy riêng | 100/100 | — | 11 | 51 | — | 0,0104 | 0,1074 |

## Kiểm tra trên 60 ca dành cho đánh giá cuối

Trên 60 ca này, CP-SAT gốc có **48 lịch hợp lệ**, CP-SAT + Greedy Hint có **60**. Số ca chứng minh được tối ưu lần lượt là 36 và 35.

Trong 48 ca cả hai cùng có lịch, CP-SAT + Greedy Hint đạt điểm Z **cao hơn ở 6 ca**, bằng ở 40 ca và thấp hơn ở 2 ca.

| Nhóm | Phương pháp | Có lịch | Tối ưu | U | T (phút) | Gap | Giải (s) | P95 (s) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Tinh chỉnh | CP-SAT gốc | 192/240 | 141/240 | 6 | 53 | 0% | 0,1733 | 10,0887 |
| Tinh chỉnh | CP-SAT + Greedy Hint | 240/240 | 143/240 | 7 | 54,5 | 0% | 0,1651 | 10,1577 |
| Tinh chỉnh | Greedy riêng | 240/240 | — | 7 | 60 | — | 0,0013 | 0,0593 |
| Đánh giá cuối | CP-SAT gốc | 48/60 | 36/60 | 6,5 | 55 | 0% | 0,2861 | 10,0914 |
| Đánh giá cuối | CP-SAT + Greedy Hint | 60/60 | 35/60 | 7 | 57,5 | 0% | 0,2348 | 10,1565 |
| Đánh giá cuối | Greedy riêng | 60/60 | — | 7 | 61 | — | 0,0012 | 0,0499 |

## Điều kiện đo và dữ liệu đối chiếu

Cả ba phương pháp dùng bộ `b5-v1`, xuất phát và quay về Ga Đà Nẵng, cùng thứ tự ca và ma trận OSRM. Hai lượt CP-SAT dùng cùng mã nguồn, một luồng, seed 0 và tối đa 10 giây giải mỗi ca. Đợt đo giữ nguyên đầu vào B5 nên không gọi dự báo mưa hoặc đo thời gian tải bản đồ trên giao diện.

Mỗi phương pháp chạy một lần trên mỗi yêu cầu. Hai đợt CP-SAT diễn ra vào 2026-12-11 và 2026-12-16 với Python 3.12.5 và OR-Tools 9.15.6755. Chênh lệch nhỏ về thời gian có thể do tải máy. Kết quả theo giới hạn thời gian cũng có thể thay đổi khi chạy lại.

- [300 ca ghép theo mã yêu cầu](paired.csv) có điểm, trạng thái và thời gian của từng phương pháp.
- [900 lượt chạy](trials.csv) có cả danh sách địa điểm theo thứ tự ghé.
- [Bảng tổng hợp](summary.csv) chia theo quy mô, kịch bản, tập tinh chỉnh và tập đánh giá cuối.
- [Thông tin từng đợt chạy và SHA-256](runs.json) · [Cách chạy lại](../../README.md#so-sánh-greedy-và-cp-sat-trên-300-ca).
