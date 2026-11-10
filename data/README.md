# Dữ liệu giả lập phục vụ học tập

**Toàn bộ dữ liệu trong thư mục này là ví dụ tổng hợp, giả lập để học thuật toán lập lịch tham quan trong một ngày.** Tên địa điểm, giờ mở cửa, giá vé và thời gian di chuyển đều được tự đặt; chúng không mô tả địa điểm hay tuyến đường thực tế ở Đà Nẵng. Không dùng bộ dữ liệu này để lên kế hoạch du lịch thực tế.

- `request.json`: xuất phát từ điểm giả lập `hotel`, từ 08:00 đến 17:00, ngân sách hiện tại 0 VND, sở thích `culture` và `history`. Người học có thể thay đổi yêu cầu này để thử nghiệm; các ví dụ ngân sách 300.000 VND bên dưới là một cấu hình khác được ghi rõ.
- `places.json`: đúng 8 địa điểm giả lập. Mỗi địa điểm có mã, tên, các thẻ sở thích, giờ mở/đóng cửa, số phút tham quan và giá vé.
- `travel_minutes.json`: ma trận đầy đủ 9 × 9 cho `hotel` và 8 địa điểm. Hàng là điểm đi, cột là điểm đến. Mọi giá trị là số nguyên không âm, đơn vị phút; đi từ một điểm đến chính nó mất 0 phút.

## Quy ước

Các thời điểm có dạng `HH:MM`, cùng một ngày, không có chuyến qua đêm. `visit_minutes` và thời gian di chuyển đều tính bằng phút. Có thể đến trước giờ mở cửa và chờ; toàn bộ thời gian tham quan phải nằm trong giờ mở cửa và kết thúc trong khung thời gian yêu cầu.

`ticket_vnd` và `budget_vnd` tính bằng đồng Việt Nam (VND). Chi phí chỉ gồm vé vào cửa cho **một người**, không gồm ăn uống, mua sắm, phương tiện hay lưu trú. Giá vé 0 nghĩa là miễn phí vào cửa trong ví dụ.

`max_travel_minutes` là trường **tùy chọn** trong `request.json`: giới hạn tổng phút di chuyển, gồm đường từ nơi xuất phát, giữa các điểm và đường quay về. Không tính thời gian chờ hoặc tham quan. Với `MultiDayRequest`, đây là tổng cho **cả chuyến qua mọi ngày**, gồm chiều về của từng ngày.

```json
{
  "origin_id": "hotel",
  "start": "08:00",
  "end": "17:00",
  "budget_vnd": 100000,
  "interests": ["history", "culture"],
  "max_travel_minutes": 55
}
```

- `55`: chỉ chọn lịch có tổng di chuyển không quá 55 phút (bằng 55 vẫn hợp lệ).
- `null`, hoặc bỏ hẳn trường: không thêm giới hạn di chuyển riêng; Python dùng `None`. Giờ kết thúc chuyến đi vẫn có hiệu lực.
- `0`: chỉ cho phép lịch có tổng di chuyển bằng 0; vẫn có thể tham quan nếu các cung cần đi đều mất 0 phút.
- Số âm, số lẻ, boolean và chuỗi (kể cả chuỗi rỗng) là dữ liệu không hợp lệ. Trong JSON, dùng `null` để biểu thị không yêu cầu.

Planner vẫn ưu tiên tổng điểm rồi giảm di chuyển trong các lịch thỏa mọi ràng buộc. Nếu giới hạn loại hết lịch tham quan không rỗng và solver chứng minh được điều đó, kết quả là `no_feasible_plan` như các trường hợp bất khả thi khác.

Ma trận thời gian là mẫu cố định, đối xứng, không gọi API và không phản ánh giao thông thực tế. Các điểm được đặt trên lưới giả lập: `hotel` (0,0), `museum_a` (1,0), `heritage_b` (0,1), `gallery_c` (2,0), `park_d` (0,2), `beach_e` (3,0), `market_f` (1,2), `viewpoint_g` (3,2), `craft_h` (2,2). Thời gian giữa hai điểm bằng khoảng cách Manhattan trên lưới nhân 5 phút.

## Tình huống để kiểm tra bằng tay

Các phép so ngân sách 300.000 VND trong phần này dùng cấu hình minh họa đó; file yêu cầu hiện tại đang đặt 0 VND.

- `museum_a`, `heritage_b` và `craft_h` khớp cả hai sở thích; `gallery_c` và `market_f` khớp một sở thích.
- Nếu đi thẳng từ `hotel` lúc 08:00 tới `museum_a`, đến lúc 08:05 và chờ 55 phút trước khi tham quan từ 09:00 đến 10:00.
- `heritage_b` đóng cửa lúc 11:00 nên chuyến tham quan 75 phút phải bắt đầu chậm nhất lúc 09:45.
- `viewpoint_g` có vé 350.000 VND, vượt ngân sách ban đầu 300.000 VND nên không thể được chọn.
- Tổng vé của `museum_a`, `heritage_b` và `craft_h` là 320.000 VND, nên không thể chọn cả ba với ngân sách mẫu.
- `park_d` và `beach_e` miễn phí nhưng không khớp sở thích trong yêu cầu mẫu. Mỗi điểm vẫn được 1 tiện ích nền trong mô hình CP-SAT; lịch cụ thể phụ thuộc tổng tiện ích, tổng di chuyển và các ràng buộc. Xem [mô hình tối ưu](../docs/MENTOR.md).
