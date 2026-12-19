# Lập lịch cho 16 địa điểm theo ca, suất diễn và vé chung

Với ngày tham quan **05/12/2026**, bộ lập lịch có **100 ứng viên trong danh mục 104 địa điểm**, tăng từ 84. Có 7 điểm mở nhiều khung, 6 điểm có suất diễn cố định và 3 điểm thành phần dùng vé Thủy Sơn được đưa vào tập ứng viên. Số điểm thực sự ghé trong một ngày còn phụ thuộc vào giờ xuất phát, giờ quay về, ngân sách, sở thích và thời gian di chuyển. [Yêu cầu mẫu](../data/request-example.json) · [Bảng lọc trước thay đổi](../data/enriched/dated/2026-12-05/5d2cc354ee3c04eb6b450f1ac497e83f299317dcf265dca6427333d98a919f2f/eligibility.csv).

## Bảy điểm có nhiều khung tham quan

Toàn bộ lượt ghé phải nằm trong cùng một khung. Ví dụ, ở Nhà Trưng bày Hoàng Sa, khách đến lúc 11:10 và muốn tham quan 45 phút. Ca sáng đóng lúc 11:30 nên lịch sớm nhất là 13:30–14:15. Với SKY36, hai khung thuộc hai đầu của cùng ngày lịch.

| Địa điểm | Các khung ngày 05/12/2026 |
| --- | --- |
| Quần thể Tượng đài Mẹ Việt Nam Anh hùng | 07:30–11:00 và 13:30–16:30 |
| SKY36 | 00:00–02:00 và 18:00–24:00 |
| Bảo tàng Y khoa Trường Đại học Phan Châu Trinh | 07:45–11:30 và 12:30–16:30 |
| Bảo tàng Hồ Chí Minh – CNQK 5 và Bảo tàng Khu 5 | 08:00–12:00 và 14:00–16:30 |
| Nhà Trưng bày Hoàng Sa | 08:00–11:30 và 13:30–17:00 |
| Nhà thờ giáo xứ Chính tòa Đà Nẵng | 08:00–11:30 và 13:30–16:30 |
| Bảo tàng Đà Nẵng cơ sở 2 | 07:30–11:30 và 13:30–16:30 |

## Sáu điểm có suất cố định

Khách phải đến trước hoặc đúng giờ bắt đầu. Nếu đến lúc 10:01 tại Dolphinarium thì suất sớm nhất còn kịp là 15:00–15:45. Dù khách đặt thời lượng thông thường là 90 phút, lịch vẫn tính đủ 45 phút của suất này.

| Địa điểm | Các suất ngày 05/12/2026 |
| --- | --- |
| Da Nang Dolphinarium – show Vũ Điệu Đại Dương | 10:00–10:45 và 15:00–15:45 |
| Đà Nẵng quyến rũ | 17:00–18:00 và 19:30–20:30 |
| The Heritage Show | 17:00–18:00 |
| Áo Dài Show Đà Nẵng | 17:00–18:00 và 19:45–20:45 |
| Nghệ thuật Bài chòi Trung Bộ Việt Nam | 19:00–21:30 |
| Trung tâm biểu diễn nghệ thuật Lune Hội An | 18:00–19:00 |

## Ba điểm dùng chung vé Thủy Sơn

Chùa Tam Thai, Chùa Linh Ứng Non Nước và Động Huyền Không dùng chung vé **40.000 đồng/người** với Danh thắng Ngũ Hành Sơn. Lịch ghi toàn bộ tiền vé tại điểm đầu tiên khách ghé trong nhóm và ghi 0 đồng ở những điểm tiếp theo, kể cả khi giữa hai lần ghé có một điểm ngoài khu. Khách có thể ghé riêng một chùa hoặc động mà không cần thêm điểm đại diện vào lịch. Quy tắc áp dụng cho mọi nhóm có quan hệ vé chung trong dữ liệu. [Giá vé và điều kiện áp dụng](../data/enriched/catalog.json).

Mỗi điểm ghé vẫn đóng góp `1 + số thẻ sở thích trùng khớp` vào tổng điểm thưởng. Thứ tự ưu tiên của bộ giải vẫn là tối đa hóa tổng điểm thưởng, sau đó giảm tổng thời gian di chuyển.

## Bốn điểm tiếp tục bị loại

Ma trận lưu trạng thái `no_car_route` cho cả chiều từ Ga Đà Nẵng đến bốn tọa độ này và chiều về. Bộ lọc kiểm tra cả hai chiều. [Bảng tọa độ và cách tiếp cận](../data/enriched/coordinates.csv) · [Ma trận di chuyển](../data/enriched/matrix.json).

| Địa điểm | Lý do tại tọa độ đang dùng |
| --- | --- |
| Cầu Vàng | Ghim nằm ngay trên cầu trong Bà Nà Hills. Khách lên bằng cáp treo rồi đi bộ. Vé Bà Nà Hills đã bao gồm Cầu Vàng, nhưng tại ghim này vẫn thiếu tuyến ô tô. |
| Chùa Cầu Hội An | Ghim nằm trên lối đi bộ nối đường Trần Phú và Nguyễn Thị Minh Khai. Hai khung tham quan đã có trong dữ liệu, nhưng ô tô không vào được công trình. |
| Miếu Tổ Nghề Yến | Miếu ở Bãi Hương, Cù Lao Chàm. Hành trình từ đất liền cần chặng đường thủy. Dữ liệu ô tô của dự án loại phà và không có tuyến từ ga ra đảo. |
| Cầu Nguyễn Văn Trỗi | Ghim nằm trên mặt cầu dành cho người đi bộ. Ô tô không tới được vị trí tham quan đó. |

## Phần mã đã thay đổi

- Bước chuẩn bị dữ liệu giữ các khung theo ngày, phân biệt suất diễn với thời gian vào cửa tự do và nối điểm chính với các điểm dùng chung vé. [Tạo danh mục](../data_pipeline/catalog/visit.py) · [Xuất đầu vào cho bộ giải](../travel_planner/solver_input.py).
- CP-SAT dùng giờ kết thúc của khung được chọn để tính chặng tiếp theo và chặng về. Ngân sách tính theo vé từng khu và các vé độc lập. Bộ dựng lịch gợi ý và bộ kiểm tra lịch cũng áp dụng giờ và vé theo từng điểm dừng. [Mô hình đầu vào](../travel_planner/models.py) · [Bộ giải](../travel_planner/solver.py) · [Lịch gợi ý](../travel_planner/greedy_hint.py) · [Kiểm tra lịch](../travel_planner/validator.py).
- Các cấu hình đánh giá và bộ kiểm chứng vét cạn sử dụng cùng quy tắc giờ và vé. Oracle tự tính lại lịch, tiền và điểm thưởng từ dữ liệu đầu vào. [Biến thể CP-SAT](../evaluation/cp_sat/variants.py) · [Oracle](../evaluation/oracle.py).
- Khi chạy từ snapshot, từ danh mục mới đã lưu hoặc từ ba tệp JSON đã xuất, bộ lập lịch dùng một lịch gợi ý hợp lệ để CP-SAT bắt đầu tìm kiếm. [Lệnh lập lịch](../travel_planner/plan.py) · [Lệnh đọc ba tệp JSON](../travel_planner/native_cli.py).

## Kết quả kiểm tra

Toàn bộ **134 test** của repo đã chạy đạt. Các ca biên kiểm tra khách vừa kịp giờ đóng ca, đến muộn một phút so với giờ diễn, hai suất có độ dài khác nhau, ngân sách thiếu một đồng so với giá vé chung và lịch bị thu vé hai lần. [Kiểm thử ca, suất diễn và vé chung](../tests/test_visit_constraints.py).

| Phép kiểm tra | Kết quả |
| --- | --- |
| So sánh tập mã địa điểm trước và sau với cả hai phương pháp di chuyển | Giữ đủ 84 mã cũ và thêm đúng 16 mã. Còn 4 điểm có lý do `road_no_car_route`. [Bảng đủ điều kiện sau thay đổi](../data/enriched/dated/2026-12-05/8bc4b49c9c4d0c0abafbf06c0a40e6f731d8d45ee287fe8482752734dbc99ddf/eligibility.csv). |
| Xếp riêng từng điểm mới, dùng thời gian đi và về theo OSRM | **16/16** có lịch hợp lệ với yêu cầu 08:00–23:30, ngân sách 700.000 đồng và thời lượng thường 90 phút. Các show bắt đầu và kết thúc đúng suất. [Kiểm thử với dữ liệu thật](../tests/test_plan.py). |
| Xếp cả 4 điểm Thủy Sơn với ngân sách đúng 40.000 đồng | Ghé đủ 4 điểm. Tiền vé lần lượt là 40.000, 0, 0 và 0 đồng. Tổng điểm thưởng bằng tổng của 4 điểm. |
| Ca có cả vé chung, nhiều khung và show, 06:00–23:59, ngân sách 2.000.000 đồng, thời lượng thường 90 phút | Cả 8 cấu hình CP-SAT khớp kết quả vét cạn trên tập 7 địa điểm gồm 4 điểm Thủy Sơn, Dolphinarium, SKY36 và Nhà Trưng bày Hoàng Sa. Cả 7 điểm đều được ghé, tổng tiền 390.000 đồng gồm một vé khu và một vé show. |

Với yêu cầu mẫu 08:00–17:00 và giới hạn giải 10 giây, một lần chạy tìm được lịch **7 điểm**, tiền vé **195.000 đồng**, về ga lúc **16:56**. Lệnh đọc lại ba tệp JSON đã xuất cũng trả về 7 điểm, cùng tổng vé và giờ về. Bộ kiểm tra xác nhận cả hai lịch hợp lệ. CP-SAT trả `FEASIBLE`, nghĩa là các lần chạy này chưa chứng minh tối ưu.

Chạy lại từ thư mục gốc của repo bằng hai lệnh sau.

```sh
.venv/bin/python -B -m unittest discover
.venv/bin/python -B -m travel_planner --snapshot latest --request data/request-example.json
```
