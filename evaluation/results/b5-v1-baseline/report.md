# CP-SAT lập lịch du lịch Đà Nẵng ra sao trong 10 giây?

Trong 300 ca thử nghiệm B5, CP-SAT tìm được lịch hợp lệ cho **244 ca (81%)**. Trong số đó, **177 lịch** đã được chứng minh là tốt nhất, tương đương **59%** tổng số ca. Bộ kiểm tra ghi nhận **0 lỗi** trong 244 lịch đã kiểm.

## Kết quả 8 chỉ số sau khi chạy CP-SAT

Đợt chạy `b5-v1` dùng cấu hình gốc (`baseline`), chưa dùng gợi ý Greedy hoặc dự báo mưa. Mỗi ca có tối đa 10 giây để giải.

| STT | Chỉ số | Kết quả | Cách đọc |
| ---: | --- | --- | --- |
| 1 | Feasibility Rate | **81,3%** | 244/300 ca có lịch hợp lệ ghé ít nhất một nơi. |
| 2 | Constraint Violations | **0 lỗi** | Đã kiểm 244 lịch. Còn 56 ca chưa kiểm được. |
| 3 | Objective Value | **Z trung vị = 2.439,5** | Trên 244 lịch, trung vị điểm thưởng U là 6, trung vị thời gian đi đường T là 54,5 phút. |
| 4 | Optimality Gap | **0%** | Trung vị của tỷ lệ chênh lệch giữa điểm Z và cận trên, tính trên 244 lịch có đủ số liệu. |
| 5 | Optimality Rate | **59%** | CP-SAT chứng minh được lịch tốt nhất cho 177/300 ca. |
| 6 | Solving Time | **0,1829 giây** | Thời gian giải trung vị của 300 lượt, chưa tính chuẩn bị và kiểm tra lịch. |
| 7 | P95 Latency | **10,0888 giây** | 95% trong 300 lượt xử lý xong trong khoảng thời gian này, kể cả chuẩn bị và kiểm tra lịch. |
| 8 | Scalability | **100% → 88% → 56%** | Tỷ lệ có lịch theo thứ tự Small → Medium → Large. Thời gian giải trung vị tương ứng là 0,0057 → 0,1829 → 10,003 giây. |

**Trung vị** là giá trị ở giữa khi xếp các số từ nhỏ đến lớn. Ở dòng 3, mỗi số Z, U và T được lấy trung vị riêng. Vì các ca có thời lượng chuyến đi khác nhau, chỉ dùng Z để so sánh các lịch của cùng một yêu cầu.

Xem [kết quả từng ca](trials.csv), [bảng tổng hợp theo nhóm](summary.csv) hoặc [so sánh 8 chỉ số với CP-SAT có gợi ý Greedy và Greedy chạy riêng](../b5-v1-comparison/report.md).

## CP-SAT trả về những trạng thái nào?

Mỗi **ca** là một yêu cầu du lịch. CP-SAT chọn nơi ghé và xếp lịch đi từ Ga Đà Nẵng rồi về lại ga. Mỗi nhóm có 100 ca. **Small** cho chọn trong 5–10 địa điểm, **Medium** có 11–30 và **Large** có 31–100. Ví dụ, một ca có 8 nơi để chọn nhưng khách có thể chỉ ghé 3 nơi.

| Kết quả của bộ giải | Số ca | Ý nghĩa |
| --- | ---: | --- |
| `OPTIMAL` | 177 | Đã tìm được lịch và chứng minh không có lịch nào đạt điểm cao hơn. |
| `FEASIBLE` | 67 | Đã tìm được lịch nhưng chưa biết có lịch tốt hơn hay không. |
| `UNKNOWN` | 56 | Hết 10 giây mà chưa tìm được lịch, dù trước đó mỗi ca đều đã được kiểm tra là có lời giải. |

## Hình 1. Tìm được bao nhiêu lịch? Có lịch nào vi phạm yêu cầu?

![Tỷ lệ có lịch hợp lệ ở bên trái và số lần vi phạm từng loại ở bên phải](feasibility-violations.png)

- **Bên trái**, mỗi cột đại diện cho 100 ca. Cột càng cao thì càng nhiều ca có lịch ghé ít nhất một nơi và đáp ứng mọi yêu cầu. Đọc từ trái sang phải, tỷ lệ lần lượt là **100%** (Small), **88%** (Medium) và **56%** (Large).
- **Bên phải**, chọn một hàng theo nhóm rồi đọc ngang. Mỗi ô đếm số lần vi phạm một loại yêu cầu. Ví dụ, ô ở hàng Large và cột “Ngân sách” đếm số lần tiền vé vượt mức khách cho phép.

> **Ở hàng Large**, con số 0 lỗi chỉ áp dụng cho 56 lịch đã kiểm. Còn 44 ca hết giờ mà chưa có lịch để kiểm.

## Hình 2. Lịch đạt bao nhiêu điểm thưởng và khách mất bao lâu để đi đường?

![Mỗi lịch có một điểm trên đồ thị điểm thưởng và một điểm trên đồ thị số phút đi đường](objective.png)

Mỗi bên biểu diễn **244 lịch có số liệu**. Chọn một ký hiệu, nhìn xuống trục ngang để biết số nơi có thể chọn, rồi nhìn sang trục đứng để đọc kết quả. Các ký hiệu có thể chồng lên nhau.

- **Bên trái**, ký hiệu càng cao thì tổng điểm thưởng **U** càng lớn. Mỗi nơi ghé được 1 điểm, cộng 1 điểm cho mỗi thẻ trùng sở thích. Ví dụ, ghé 3 nơi và có 2 nơi cùng khớp sở thích văn hóa thì được 5 điểm.
- **Bên phải**, ký hiệu càng thấp thì khách càng ít phải đi đường. **T** tính số phút di chuyển kể cả chặng về ga, loại trừ thời gian chờ và tham quan. Khi hai lịch của cùng một ca có cùng U, CP-SAT ưu tiên lịch có T nhỏ hơn.

**Mỗi màu và hình dạng ứng với một kịch bản.** Cùng một màu có thể bao gồm cả ba trường hợp phân bố điểm thưởng (`uniform`, `common`, `rare`). Ở chú thích hình tròn, `38/75` nghĩa là trong 75 ca lịch thoáng, có 38 ca đủ số liệu để vẽ.

| Ký hiệu | Kịch bản | Điều dễ thấy ở hình bên phải |
| --- | --- | --- |
| Tròn xanh dương | Lịch thoáng | Khách có thể dành nhiều thời gian đi đường vì đề không đặt giới hạn riêng. |
| Tam giác xanh lá | Khung giờ hẹp | Khách phải ghé đúng khung giờ, nhưng tổng số phút trên xe có thể khác nhau. |
| Vuông cam | Giới hạn tiền vé và đi đường | Các ô vuông đều ở mức 60 phút trở xuống. |
| Thoi tím | Nhiều ràng buộc kết hợp | Các hình thoi đều ở mức 90 phút trở xuống. |

> **Hình thoi tím ngoài cùng bên phải** ở cả hai đồ thị là ca `B5-large-100`. Đọc tại mốc 100 địa điểm, ta thấy lịch đạt **5 điểm thưởng** ở hình trái và cần **23 phút đi đường** ở hình phải. Có thể tra lại ca này trong [trials.csv](trials.csv).

## Hình 3. Đã tìm được lịch rồi, làm sao biết còn lịch tốt hơn?

![Khoảng cách tới cận trên của các lịch có số liệu và tỷ lệ chứng minh tối ưu trên toàn nhóm](gap-optimality.png)

**Nhìn bên phải trước.** Cột xanh lá càng cao thì càng nhiều ca đã được chứng minh tối ưu. Trong 56 lịch hợp lệ của nhóm Large ở Hình 1, CP-SAT chứng minh được 6 lịch là tốt nhất. Cột này ghi **6%** vì nhóm Large có 100 ca.

**Bên trái**, cột xanh dương càng thấp thì bộ giải càng tiến gần đến việc chứng minh tối ưu. Để so sánh hai lịch, CP-SAT tính **điểm xếp lịch Z** từ điểm thưởng và số phút đi đường. Giả sử lịch hiện tại đạt 100 điểm và bộ giải đã chứng minh rằng không lịch nào vượt quá 120 điểm. Mốc 120 gọi là **cận trên**. Chênh lệch so với 100 là 20%, gọi là **gap**.

Để vẽ một cột bên trái, ta xếp các gap trong nhóm từ nhỏ đến lớn rồi lấy giá trị ở giữa (**trung vị**). Ca chưa có lịch sẽ không có gap.

**Vì sao Medium có gap 0% mà chỉ 71% số ca được chứng minh tối ưu?** Trong 88 ca có số liệu, 71 ca có gap bằng 0. Vì hơn một nửa các giá trị bằng 0 nên giá trị ở giữa cũng bằng 0. Hình bên phải xét cả 100 ca.

## Hình 4. Khi có thêm địa điểm để chọn, bộ giải mất bao lâu?

![Thời gian giải của từng ca và hai mốc thời gian tính theo nhóm](scalability.png)

**Bên trái**, mỗi chấm là một lượt chạy. Càng sang phải, bộ giải càng có nhiều nơi để chọn. Càng lên cao, bộ giải càng mất nhiều giây. Dải chấm gần 10 giây gồm cả những ca đã có lịch nhưng chưa chứng minh được tối ưu và những ca chưa tìm được lịch.

**Bên phải**, đọc chiều cao hai cột theo đơn vị giây. Nhãn `100/100` cho biết cả 100 lượt đều đo được thời gian, kể cả các lượt hết giờ.

- **Cột xanh dương** là thời gian giải ở giữa khi xếp các lượt từ nhanh đến chậm (trung vị).
- **Cột cam** là mốc mà 95 trong 100 lượt đã xử lý xong (P95). Đồng hồ tính cả thời gian chuẩn bị dữ liệu trong bộ nhớ, dựng bài toán, lấy kết quả và kiểm tra lịch. Vì vậy, cột cam có thể vượt 10 giây.

> **Ở nhóm Medium**, một nửa số lượt mất khoảng **0,183 giây trở xuống** để giải. Nếu xếp 100 lượt theo tổng thời gian xử lý từ nhanh đến chậm, lượt thứ 95 mất **10,012 giây**. Hai cột đo hai mốc khác nhau nên không thể lấy hiệu của chúng để tính thời gian kiểm tra lịch.

**So sánh hai cột xanh ở Small và Large.** Thời gian giải trung vị ở Small là **5,7 mili giây** nên cột gần như chìm vào trục ngang. Ở Large, mốc này là **10,003 giây**. Nhóm Large chiếm **44/56 ca** hết giờ mà chưa tìm được lịch.

## Bảng tra cứu số liệu

Các bảng dưới đây chia cùng 300 ca theo ba cách. Đọc theo **mục đích** (tinh chỉnh hoặc đánh giá cuối), **quy mô** (Small, Medium, Large) hoặc **kịch bản** (bốn dòng cuối). Mỗi ca xuất hiện một lần trong mỗi cách chia.

### Số lịch hợp lệ, số ca tối ưu và số lỗi

Hai tỷ lệ đều tính trên toàn bộ số ca của dòng đó. Lịch hợp lệ phải ghé ít nhất một nơi. Để được tính là tối ưu, lịch còn phải qua kiểm tra điểm số và có bằng chứng rằng không thể đạt điểm cao hơn.

| Tập ca | Có lịch hợp lệ | Chứng minh tối ưu | Lịch đã kiểm | Lượt chưa kiểm | Lỗi ràng buộc / lịch bị ảnh hưởng | Lỗi thực thi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Toàn bộ | 244/300 (81,3%) | 177/300 (59,0%) | 244 | 56 | 0 / 0 | 0 |
| Tinh chỉnh | 193/240 (80,4%) | 141/240 (58,8%) | 193 | 47 | 0 / 0 | 0 |
| Đánh giá cuối | 51/60 (85,0%) | 36/60 (60,0%) | 51 | 9 | 0 / 0 | 0 |
| Small | 100/100 (100,0%) | 100/100 (100,0%) | 100 | 0 | 0 / 0 | 0 |
| Medium | 88/100 (88,0%) | 71/100 (71,0%) | 88 | 12 | 0 / 0 | 0 |
| Large | 56/100 (56,0%) | 6/100 (6,0%) | 56 | 44 | 0 / 0 | 0 |
| Lịch thoáng | 38/75 (50,7%) | 30/75 (40,0%) | 38 | 37 | 0 / 0 | 0 |
| Chặt về giờ ghé | 66/75 (88,0%) | 41/75 (54,7%) | 66 | 9 | 0 / 0 | 0 |
| Chặt về tiền và đi đường | 65/75 (86,7%) | 52/75 (69,3%) | 65 | 10 | 0 / 0 | 0 |
| Nhiều ràng buộc | 75/75 (100,0%) | 54/75 (72,0%) | 75 | 0 | 0 / 0 | 0 |

Có 0 lượt bị sai lệch khi đối chiếu điểm số hoặc bằng chứng tối ưu.

### Điểm thưởng, thời gian đi đường và khoảng cách tới cận trên

Mỗi ô ghi **trung vị (số lượt có dữ liệu)**. Ví dụ, `8,0 (51)` nghĩa là 51 lượt có dữ liệu và giá trị ở giữa là 8. Mỗi cột được tính riêng nên các giá trị trên cùng một dòng có thể thuộc các lịch khác nhau.

| Tập ca | Z (điểm xếp lịch) | U (điểm thưởng) | T (phút) | Gap tuyệt đối (điểm Z) | Gap tương đối (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Toàn bộ | 2.439,5 (244) | 6,0 (244) | 54,5 (244) | 0,00 (244) | 0,00 (244) |
| Tinh chỉnh | 2.140,0 (193) | 6,0 (193) | 54,0 (193) | 0,00 (193) | 0,00 (193) |
| Đánh giá cuối | 2.657,0 (51) | 7,0 (51) | 56,0 (51) | 0,00 (51) | 0,00 (51) |
| Small | 1.751,5 (100) | 5,0 (100) | 73,0 (100) | 0,00 (100) | 0,00 (100) |
| Medium | 2.728,0 (88) | 7,0 (88) | 52,5 (88) | 0,00 (88) | 0,00 (88) |
| Large | 2.621,5 (56) | 7,5 (56) | 42,0 (56) | 7.600,50 (56) | 275,13 (56) |
| Lịch thoáng | 5.755,0 (38) | 10,0 (38) | 190,5 (38) | 0,00 (38) | 0,00 (38) |
| Chặt về giờ ghé | 2.111,0 (66) | 6,0 (66) | 74,0 (66) | 0,00 (66) | 0,00 (66) |
| Chặt về tiền và đi đường | 3.194,0 (65) | 6,0 (65) | 47,0 (65) | 0,00 (65) | 0,00 (65) |
| Nhiều ràng buộc | 1.774,0 (75) | 5,0 (75) | 38,0 (75) | 0,00 (75) | 0,00 (75) |

Để đối chiếu một ca trong [trials.csv](trials.csv), dùng các công thức sau.

- **Điểm xếp lịch** `Z = H × U − T`. H là số phút từ lúc xuất phát đến hạn về ga. Công thức ưu tiên tổng điểm thưởng U, sau đó ưu tiên ít phút di chuyển T hơn. Chỉ so sánh Z cho cùng một đề bài.
- **Gap tuyệt đối** bằng `B − Z`, với B là cận trên. **Gap tương đối** bằng `100 × (B − Z) / max(1, |Z|)` và có thể vượt 100%.
- Khi chưa tìm được lịch, các ô U, T, Z và gap để trống dù đã có cận trên. Nếu bộ giải xác nhận một lịch rỗng thì U, T và Z đều bằng 0. Bảng chỉ dùng lịch qua kiểm tra và có điểm số nhất quán.

### Thời gian xử lý

Số trong ngoặc là số lượt đo được, gồm cả lượt hết giờ hoặc gặp lỗi nếu có ghi thời gian. P95 là giá trị ở vị trí `0,95 × số lượt` làm tròn lên khi xếp thời gian từ ngắn đến dài. Phép đo toàn trình bỏ qua việc đọc, ghi tệp và tra cứu tuyến đường qua OSRM.

| Tập ca | Trung vị thời gian giải (giây) | P95 toàn trình (giây) |
| --- | ---: | ---: |
| Toàn bộ | 0,1829 (300) | 10,0888 (300) |
| Tinh chỉnh | 0,1729 (240) | 10,0904 (240) |
| Đánh giá cuối | 0,2770 (60) | 10,0860 (60) |
| Small | 0,0057 (100) | 0,0221 (100) |
| Medium | 0,1829 (100) | 10,0116 (100) |
| Large | 10,0030 (100) | 10,1082 (100) |
| Lịch thoáng | 10,0007 (75) | 10,0840 (75) |
| Chặt về giờ ghé | 5,0372 (75) | 10,0904 (75) |
| Chặt về tiền và đi đường | 0,0935 (75) | 10,0860 (75) |
| Nhiều ràng buộc | 0,0784 (75) | 10,0985 (75) |

## Thông tin để chạy lại và đối chiếu

Đợt chạy dùng bộ đề `b5-v1` với cấu hình gốc `baseline`. Cả 300 ca chạy lần lượt, mỗi ca dùng một luồng giải, giới hạn 10 giây, seed của bộ giải là 0 và seed xáo thứ tự là 20261115. Có 240 ca để tinh chỉnh và 60 ca để đánh giá cuối. Khi so sánh hai phương pháp, hãy ghép đúng mã ca và seed trên cùng bộ đề. Mã SHA-256 bên dưới giúp kiểm tra các tệp có giống nhau hay không.

- Môi trường đo dùng Python 3.12.5, OR-Tools 9.15.6755, macOS-27.2.1-arm64-arm-64bit với 8 CPU logic.
- Đợt `baseline` chạy từ `2026-12-20T04:25:32.768528+00:00` đến `2026-12-20T04:47:04.544675+00:00` (UTC).
- SHA-256 của corpus là `06fde673ef8aaea0bb13c65b7fd1340c5c4e5ae4464b5d7a7fa35801190783e8`.
- SHA-256 của kết quả thô `rows.json` là `accdc8a03049c65c836925547e7e362c6971f67e7355297ca8a4fd37ddafc5d8`.
- SHA-256 của bộ giải là `da39389422e231de32bb14b5bba2ecd3416b50d797f4157b0963ffc11abf517b`.

Các số liệu đầy đủ theo tập, quy mô và kịch bản nằm trong [summary.csv](summary.csv). Quy trình chạy lại được ghi trong [hướng dẫn evaluation](../../README.md#đánh-giá-baseline-trên-300-ca).
