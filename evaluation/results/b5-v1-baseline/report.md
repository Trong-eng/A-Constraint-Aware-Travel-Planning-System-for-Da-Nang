# CP-SAT lập lịch du lịch Đà Nẵng ra sao trong 10 giây?

Trong 300 ca thử nghiệm B5, CP-SAT tìm được lịch hợp lệ cho **240 ca (80%)**. Trong số đó, **177 lịch** đã được chứng minh là tốt nhất, tương đương **59%** tổng số ca. Bộ kiểm tra ghi nhận **0 lỗi** trong 240 lịch đã kiểm.

## Kết quả 8 chỉ số sau khi chạy CP-SAT

Đợt chạy `b5-v1` dùng cấu hình gốc (`baseline`), chưa dùng gợi ý Greedy hoặc dự báo mưa. Mỗi ca có tối đa 10 giây để giải.

| STT | Chỉ số | Kết quả | Cách đọc |
| ---: | --- | --- | --- |
| 1 | Feasibility Rate | **80%** | 240/300 ca có lịch hợp lệ ghé ít nhất một nơi. |
| 2 | Constraint Violations | **0 lỗi** | Đã kiểm 240 lịch. Còn 60 ca chưa kiểm được. |
| 3 | Objective Value | **Z trung vị = 2.448** | Trên 240 lịch, trung vị điểm thưởng U là 6, trung vị thời gian đi đường T là 54 phút. |
| 4 | Optimality Gap | **0%** | Trung vị của tỷ lệ chênh lệch giữa điểm Z và cận trên, tính trên 240 lịch có đủ số liệu. |
| 5 | Optimality Rate | **59%** | CP-SAT chứng minh được lịch tốt nhất cho 177/300 ca. |
| 6 | Solving Time | **0,2042 giây** | Thời gian giải trung vị của 300 lượt, chưa tính chuẩn bị và kiểm tra lịch. |
| 7 | P95 Latency | **10,0891 giây** | 95% trong 300 lượt xử lý xong trong khoảng thời gian này, kể cả chuẩn bị và kiểm tra lịch. |
| 8 | Scalability | **100% → 89% → 51%** | Tỷ lệ có lịch theo thứ tự Small → Medium → Large. Thời gian giải trung vị tương ứng là 0,0061 → 0,2042 → 10,0024 giây. |

**Trung vị** là giá trị ở giữa khi xếp các số từ nhỏ đến lớn. Ở dòng 3, mỗi số Z, U và T được lấy trung vị riêng. Vì các ca có thời lượng chuyến đi khác nhau, chỉ dùng Z để so sánh các lịch của cùng một yêu cầu.

Xem [kết quả từng ca](trials.csv), [bảng tổng hợp theo nhóm](summary.csv) hoặc [so sánh 8 chỉ số với CP-SAT có gợi ý Greedy và Greedy chạy riêng](../b5-v1-comparison/report.md).

## CP-SAT trả về những trạng thái nào?

Mỗi **ca** là một yêu cầu du lịch. CP-SAT chọn nơi ghé và xếp lịch đi từ Ga Đà Nẵng rồi về lại ga. Mỗi nhóm có 100 ca. **Small** cho chọn trong 5–10 địa điểm, **Medium** có 11–30 và **Large** có 31–100. Ví dụ, một ca có 8 nơi để chọn nhưng khách có thể chỉ ghé 3 nơi.

| Kết quả của bộ giải | Số ca | Ý nghĩa |
| --- | ---: | --- |
| `OPTIMAL` | 177 | Đã tìm được lịch và chứng minh không có lịch nào đạt điểm cao hơn. |
| `FEASIBLE` | 63 | Đã tìm được lịch nhưng chưa biết có lịch tốt hơn hay không. |
| `UNKNOWN` | 60 | Hết 10 giây mà chưa tìm được lịch, dù trước đó mỗi ca đều đã được kiểm tra là có lời giải. |

## Hình 1. Tìm được bao nhiêu lịch? Có lịch nào vi phạm yêu cầu?

![Tỷ lệ có lịch hợp lệ ở bên trái và số lần vi phạm từng loại ở bên phải](feasibility-violations.png)

- **Bên trái**, mỗi cột đại diện cho 100 ca. Cột càng cao thì càng nhiều ca có lịch ghé ít nhất một nơi và đáp ứng mọi yêu cầu. Đọc từ trái sang phải, tỷ lệ lần lượt là **100%** (Small), **89%** (Medium) và **51%** (Large).
- **Bên phải**, chọn một hàng theo nhóm rồi đọc ngang. Mỗi ô đếm số lần vi phạm một loại yêu cầu. Ví dụ, ô ở hàng Large và cột “Ngân sách” đếm số lần tiền vé vượt mức khách cho phép.

> **Ở hàng Large**, con số 0 lỗi chỉ áp dụng cho 51 lịch đã kiểm. Còn 49 ca hết giờ mà chưa có lịch để kiểm.

## Hình 2. Lịch đạt bao nhiêu điểm thưởng và khách mất bao lâu để đi đường?

![Mỗi lịch có một điểm trên đồ thị điểm thưởng và một điểm trên đồ thị số phút đi đường](objective.png)

Mỗi bên biểu diễn **240 lịch có số liệu**. Chọn một ký hiệu, nhìn xuống trục ngang để biết số nơi có thể chọn, rồi nhìn sang trục đứng để đọc kết quả. Các ký hiệu có thể chồng lên nhau.

- **Bên trái**, ký hiệu càng cao thì tổng điểm thưởng **U** càng lớn. Mỗi nơi ghé được 1 điểm, cộng 1 điểm cho mỗi thẻ trùng sở thích. Ví dụ, ghé 3 nơi và có 2 nơi cùng khớp sở thích văn hóa thì được 5 điểm.
- **Bên phải**, ký hiệu càng thấp thì khách càng ít phải đi đường. **T** tính số phút di chuyển kể cả chặng về ga, loại trừ thời gian chờ và tham quan. Khi hai lịch của cùng một ca có cùng U, CP-SAT ưu tiên lịch có T nhỏ hơn.

**Mỗi màu và hình dạng ứng với một kịch bản.** Cùng một màu có thể bao gồm cả ba trường hợp phân bố điểm thưởng (`uniform`, `common`, `rare`). Ở chú thích hình tròn, `39/75` nghĩa là trong 75 ca lịch thoáng, có 39 ca đủ số liệu để vẽ.

| Ký hiệu | Kịch bản | Điều dễ thấy ở hình bên phải |
| --- | --- | --- |
| Tròn xanh dương | Lịch thoáng | Khách có thể dành nhiều thời gian đi đường vì đề không đặt giới hạn riêng. |
| Tam giác xanh lá | Khung giờ hẹp | Khách phải ghé đúng khung giờ, nhưng tổng số phút trên xe có thể khác nhau. |
| Vuông cam | Giới hạn tiền vé và đi đường | Các ô vuông đều ở mức 60 phút trở xuống. |
| Thoi tím | Nhiều ràng buộc kết hợp | Các hình thoi đều ở mức 90 phút trở xuống. |

> **Hình thoi tím ngoài cùng bên phải** ở cả hai đồ thị là ca `B5-large-100`. Đọc tại mốc 100 địa điểm, ta thấy lịch đạt **4 điểm thưởng** ở hình trái và cần **71 phút đi đường** ở hình phải. Có thể tra lại ca này trong [trials.csv](trials.csv).

## Hình 3. Đã tìm được lịch rồi, làm sao biết còn lịch tốt hơn?

![Khoảng cách tới cận trên của các lịch có số liệu và tỷ lệ chứng minh tối ưu trên toàn nhóm](gap-optimality.png)

**Nhìn bên phải trước.** Cột xanh lá càng cao thì càng nhiều ca đã được chứng minh tối ưu. Trong 51 lịch hợp lệ của nhóm Large ở Hình 1, CP-SAT chứng minh được 6 lịch là tốt nhất. Cột này ghi **6%** vì nhóm Large có 100 ca.

**Bên trái**, cột xanh dương càng thấp thì bộ giải càng tiến gần đến việc chứng minh tối ưu. Để so sánh hai lịch, CP-SAT tính **điểm xếp lịch Z** từ điểm thưởng và số phút đi đường. Giả sử lịch hiện tại đạt 100 điểm và bộ giải đã chứng minh rằng không lịch nào vượt quá 120 điểm. Mốc 120 gọi là **cận trên**. Chênh lệch so với 100 là 20%, gọi là **gap**.

Để vẽ một cột bên trái, ta xếp các gap trong nhóm từ nhỏ đến lớn rồi lấy giá trị ở giữa (**trung vị**). Ca chưa có lịch sẽ không có gap.

**Vì sao Medium có gap 0% mà chỉ 71% số ca được chứng minh tối ưu?** Trong 89 ca có số liệu, 71 ca có gap bằng 0. Vì hơn một nửa các giá trị bằng 0 nên giá trị ở giữa cũng bằng 0. Hình bên phải xét cả 100 ca.

> **Con số 237,1% ở nhóm Large đến từ đâu?** Sau khi xếp 51 ca theo gap, ca thứ 26 là `B5-large-075`. Lịch đạt **7.526 điểm**, còn cận trên là **25.367 điểm**. Tính `(25.367 − 7.526) / 7.526 × 100` ta được 237,1%. Cận trên còn rất cao, nhưng chưa có bằng chứng rằng có lịch tốt hơn đến mức đó.

## Hình 4. Khi có thêm địa điểm để chọn, bộ giải mất bao lâu?

![Thời gian giải của từng ca và hai mốc thời gian tính theo nhóm](scalability.png)

**Bên trái**, mỗi chấm là một lượt chạy. Càng sang phải, bộ giải càng có nhiều nơi để chọn. Càng lên cao, bộ giải càng mất nhiều giây. Dải chấm gần 10 giây gồm cả những ca đã có lịch nhưng chưa chứng minh được tối ưu và những ca chưa tìm được lịch.

**Bên phải**, đọc chiều cao hai cột theo đơn vị giây. Nhãn `100/100` cho biết cả 100 lượt đều đo được thời gian, kể cả các lượt hết giờ.

- **Cột xanh dương** là thời gian giải ở giữa khi xếp các lượt từ nhanh đến chậm (trung vị).
- **Cột cam** là mốc mà 95 trong 100 lượt đã xử lý xong (P95). Đồng hồ tính cả thời gian chuẩn bị dữ liệu trong bộ nhớ, dựng bài toán, lấy kết quả và kiểm tra lịch. Vì vậy, cột cam có thể vượt 10 giây.

> **Ở nhóm Medium**, một nửa số lượt mất khoảng **0,204 giây trở xuống** để giải. Nếu xếp 100 lượt theo tổng thời gian xử lý từ nhanh đến chậm, lượt thứ 95 mất **10,011 giây**. Hai cột đo hai mốc khác nhau nên không thể lấy hiệu của chúng để tính thời gian kiểm tra lịch.

**So sánh hai cột xanh ở Small và Large.** Thời gian giải trung vị ở Small là **6,1 mili giây** nên cột gần như chìm vào trục ngang. Ở Large, mốc này là **10,002 giây**. Nhóm Large chiếm **49/60 ca** hết giờ mà chưa tìm được lịch.

## Bảng tra cứu số liệu

Các bảng dưới đây chia cùng 300 ca theo ba cách. Đọc theo **mục đích** (tinh chỉnh hoặc đánh giá cuối), **quy mô** (Small, Medium, Large) hoặc **kịch bản** (bốn dòng cuối). Mỗi ca xuất hiện một lần trong mỗi cách chia.

### Số lịch hợp lệ, số ca tối ưu và số lỗi

Hai tỷ lệ đều tính trên toàn bộ số ca của dòng đó. Lịch hợp lệ phải ghé ít nhất một nơi. Để được tính là tối ưu, lịch còn phải qua kiểm tra điểm số và có bằng chứng rằng không thể đạt điểm cao hơn.

| Tập ca | Có lịch hợp lệ | Chứng minh tối ưu | Lịch đã kiểm | Lượt chưa kiểm | Lỗi ràng buộc / lịch bị ảnh hưởng | Lỗi thực thi |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Toàn bộ | 240/300 (80,0%) | 177/300 (59,0%) | 240 | 60 | 0 / 0 | 0 |
| Tinh chỉnh | 192/240 (80,0%) | 141/240 (58,8%) | 192 | 48 | 0 / 0 | 0 |
| Đánh giá cuối | 48/60 (80,0%) | 36/60 (60,0%) | 48 | 12 | 0 / 0 | 0 |
| Small | 100/100 (100,0%) | 100/100 (100,0%) | 100 | 0 | 0 / 0 | 0 |
| Medium | 89/100 (89,0%) | 71/100 (71,0%) | 89 | 11 | 0 / 0 | 0 |
| Large | 51/100 (51,0%) | 6/100 (6,0%) | 51 | 49 | 0 / 0 | 0 |
| Lịch thoáng | 39/75 (52,0%) | 30/75 (40,0%) | 39 | 36 | 0 / 0 | 0 |
| Chặt về giờ ghé | 62/75 (82,7%) | 41/75 (54,7%) | 62 | 13 | 0 / 0 | 0 |
| Chặt về tiền và đi đường | 66/75 (88,0%) | 52/75 (69,3%) | 66 | 9 | 0 / 0 | 0 |
| Nhiều ràng buộc | 73/75 (97,3%) | 54/75 (72,0%) | 73 | 2 | 0 / 0 | 0 |

Có 0 lượt bị sai lệch khi đối chiếu điểm số hoặc bằng chứng tối ưu.

### Điểm thưởng, thời gian đi đường và khoảng cách tới cận trên

Mỗi ô ghi **trung vị (số lượt có dữ liệu)**. Ví dụ, `8,0 (51)` nghĩa là 51 lượt có dữ liệu và giá trị ở giữa là 8. Mỗi cột được tính riêng nên các giá trị trên cùng một dòng có thể thuộc các lịch khác nhau.

| Tập ca | Z (điểm xếp lịch) | U (điểm thưởng) | T (phút) | Gap tuyệt đối (điểm Z) | Gap tương đối (%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Toàn bộ | 2.448,0 (240) | 6,0 (240) | 54,0 (240) | 0,00 (240) | 0,00 (240) |
| Tinh chỉnh | 2.446,0 (192) | 6,0 (192) | 53,0 (192) | 0,00 (192) | 0,00 (192) |
| Đánh giá cuối | 2.578,0 (48) | 6,5 (48) | 55,0 (48) | 0,00 (48) | 0,00 (48) |
| Small | 1.756,5 (100) | 5,0 (100) | 73,0 (100) | 0,00 (100) | 0,00 (100) |
| Medium | 2.807,0 (89) | 7,0 (89) | 53,0 (89) | 0,00 (89) | 0,00 (89) |
| Large | 2.852,0 (51) | 8,0 (51) | 42,0 (51) | 7.032,00 (51) | 237,06 (51) |
| Lịch thoáng | 5.791,0 (39) | 10,0 (39) | 180,0 (39) | 0,00 (39) | 0,00 (39) |
| Chặt về giờ ghé | 2.117,5 (62) | 6,0 (62) | 74,0 (62) | 0,00 (62) | 0,00 (62) |
| Chặt về tiền và đi đường | 3.202,5 (66) | 6,0 (66) | 46,0 (66) | 0,00 (66) | 0,00 (66) |
| Nhiều ràng buộc | 1.778,0 (73) | 5,0 (73) | 38,0 (73) | 0,00 (73) | 0,00 (73) |

Để đối chiếu một ca trong [trials.csv](trials.csv), dùng các công thức sau.

- **Điểm xếp lịch** `Z = (H + 1) × U − T`. H là số phút từ lúc xuất phát đến hạn về ga. Công thức ưu tiên tổng điểm thưởng U, sau đó ưu tiên ít phút di chuyển T hơn. Chỉ so sánh Z cho cùng một đề bài.
- **Gap tuyệt đối** bằng `B − Z`, với B là cận trên. **Gap tương đối** bằng `100 × (B − Z) / max(1, |Z|)` và có thể vượt 100%.
- Khi chưa tìm được lịch, các ô U, T, Z và gap để trống dù đã có cận trên. Nếu bộ giải xác nhận một lịch rỗng thì U, T và Z đều bằng 0. Bảng chỉ dùng lịch qua kiểm tra và có điểm số nhất quán.

### Thời gian xử lý

Số trong ngoặc là số lượt đo được, gồm cả lượt hết giờ hoặc gặp lỗi nếu có ghi thời gian. P95 là giá trị ở vị trí `0,95 × số lượt` làm tròn lên khi xếp thời gian từ ngắn đến dài. Phép đo toàn trình bỏ qua việc đọc, ghi tệp và tra cứu tuyến đường qua OSRM.

| Tập ca | Trung vị thời gian giải (giây) | P95 toàn trình (giây) |
| --- | ---: | ---: |
| Toàn bộ | 0,2042 (300) | 10,0891 (300) |
| Tinh chỉnh | 0,1733 (240) | 10,0887 (240) |
| Đánh giá cuối | 0,2861 (60) | 10,0914 (60) |
| Small | 0,0061 (100) | 0,0190 (100) |
| Medium | 0,2042 (100) | 10,0108 (100) |
| Large | 10,0024 (100) | 10,1075 (100) |
| Lịch thoáng | 10,0009 (75) | 10,0923 (75) |
| Chặt về giờ ghé | 5,0225 (75) | 10,0886 (75) |
| Chặt về tiền và đi đường | 0,0964 (75) | 10,1009 (75) |
| Nhiều ràng buộc | 0,0677 (75) | 10,0914 (75) |

## Thông tin để chạy lại và đối chiếu

Đợt chạy dùng bộ đề `b5-v1` với cấu hình gốc `baseline`. Cả 300 ca chạy lần lượt, mỗi ca dùng một luồng giải, giới hạn 10 giây, seed của bộ giải là 0 và seed xáo thứ tự là 20261115. Có 240 ca để tinh chỉnh và 60 ca để đánh giá cuối. Khi so sánh hai phương pháp, hãy ghép đúng mã ca và seed trên cùng bộ đề. Mã SHA-256 bên dưới giúp kiểm tra các tệp có giống nhau hay không.

- Môi trường đo dùng Python 3.12.5, OR-Tools 9.15.6755, macOS-27.2.1-arm64-arm-64bit với 8 CPU logic.
- Đợt `b5-v1-baseline-full` chạy từ `2026-12-11T14:41:15.776678+00:00` đến `2026-12-11T15:02:52.356999+00:00` (UTC).
- SHA-256 của corpus là `06fde673ef8aaea0bb13c65b7fd1340c5c4e5ae4464b5d7a7fa35801190783e8`.
- SHA-256 của kết quả thô `rows.json` là `e753859d3f2c43870576f80d61b0bf03770bd77fdbb170e2f77db3195b2a7f97`.
- SHA-256 của bộ giải là `c4adc85e93bc9f60c54e4389c4bfa60bafd2a57ee28ef2747327ad3053e1f64e`.

Các số liệu đầy đủ theo tập, quy mô và kịch bản nằm trong [summary.csv](summary.csv). Quy trình chạy lại được ghi trong [hướng dẫn evaluation](../../README.md#đánh-giá-baseline-trên-300-ca).
