# PHIẾU BÁO CÁO CÔNG VIỆC – BUỔI 5

## Công việc đã hoàn thành

1. **Thu thập dữ liệu từ hai nguồn và xử lý các mục trùng.** Hàm `capture_sources()` lần lượt gọi bộ thu thập của từng nguồn. Em đối chiếu số mục thu được với tổng số từng nguồn công bố. [Xem hàm capture_sources()](../data_pipeline/snapshot.py#L38)

   - **FantastiCity.** Em chọn bản đồ du lịch Đà Nẵng này vì có thông tin về loại hình điểm đến và tọa độ để tính đường đi. Em thu đủ 165 mục hiển thị trên bản đồ. [Mở bản đồ đã thu thập](https://vrmap.danangfantasticity.com/globe/index.php?code=c4ca4238a0b923820dcc509a6f75849b) · [Mã thu thập FantastiCity](../data_pipeline/sources/fantasticity.py#L206)
   - **Du lịch Bản Địa.** Em chọn nguồn này để bổ sung các điểm còn thiếu trong danh sách FantastiCity, như Chợ Cồn và Chợ Hàn, đồng thời dùng tên gọi khác và mô tả vị trí để nhận diện các mục trùng. Em thu đủ 134 mục từ tệp JSON công khai. [Mở tệp JSON gốc](https://mytour.danang.vn/ai/local-attractions.json) · [Mã thu thập Du lịch Bản Địa](../data_pipeline/sources/local_attractions.py#L148)

   Hai nguồn cung cấp **299 mục**. Em đối chiếu tên, địa chỉ và vị trí, gộp 45 mục trùng, xác định 34 mục ngoài phạm vi và ghi riêng 14 mục cần kiểm tra thêm. Ví dụ, Lễ hội Quán Thế Âm được gắn với Chùa Quán Thế Âm, nơi tổ chức lễ hội. Kết quả là **206 địa điểm trong danh mục thu thập ban đầu**. Sau bước bổ sung tọa độ, giá vé và giờ mở cửa ở mục 4, **danh mục dùng để lập lịch hiện có 104 địa điểm**. [Bảng đối chiếu dữ liệu nguồn](../data/snapshots/b4-8e2fba578efd72824581fe19/reconciliation.csv) · [places.json – danh sách 104 địa điểm, kèm mã, tên, tọa độ, giá vé và giờ mở cửa](../data/enriched/exports/2026-12-05/places.json)

2. **Tính quãng đường và thời gian di chuyển bằng OSRM.** OSRM (*Open Source Routing Machine*) là công cụ mã nguồn mở dùng dữ liệu đường bộ của OpenStreetMap để tìm tuyến ô tô giữa các tọa độ. Công cụ trả về quãng đường tính bằng mét và thời gian dự kiến tính bằng giây cho từng chiều. Hai chiều có thể khác nhau do đường một chiều hoặc hướng rẽ. Bộ lập lịch chia số giây cho 60 rồi làm tròn lên phút để kiểm tra thời gian ghé từng điểm và quay về ga.

   Ví dụ, tuyến ô tô từ Công viên APEC đến Chợ Hàn dài khoảng **1,263 km**, mất **101,7 giây**, được tính là **2 phút** trong lịch. Chiều ngược lại dài **1,402 km**, mất **123,5 giây**, được tính là **3 phút**. [Mã tính khoảng cách và thời gian](../data_pipeline/routing/matrix.py)

   Ma trận hiện tại gồm **105 vị trí** vì tính cả **104 địa điểm tham quan** và **Ga Đà Nẵng** làm nơi xuất phát, quay về. Trong 104 địa điểm, OSRM tìm được đường ô tô cho cả chiều đi từ ga và chiều về ga ở **100 điểm**. [Bảng tọa độ và nguồn đối chiếu](../data/enriched/coordinates.csv) · [Ma trận OSRM gốc](../data/enriched/matrix.json)

   Tệp `travel_minutes.json` lưu số phút đi ô tô giữa 105 vị trí. Để tra một chặng, dùng mã trong `places.json` để tìm điểm đi rồi điểm đến.  [travel_minutes.json – bảng thời gian di chuyển theo từng chiều](../data/enriched/exports/2026-12-05/travel_minutes.json)

3. **Cho khách chọn thời gian tham quan cho chuyến đi.** Ban đầu, bộ lập lịch dùng ba đầu vào cho 8 địa điểm mẫu gồm yêu cầu của khách (`request`), danh sách địa điểm (`places`) và bảng thời gian di chuyển giữa các điểm (`travel_minutes`). Mỗi địa điểm mẫu đã có sẵn số phút tham quan (`visit_minutes`), chẳng hạn 60 phút ở bảo tàng và 75 phút ở khu di sản. Tệp lịch sử `data/places.json` chứa 8 địa điểm mẫu của phiên bản đầu.

   Khi mở rộng sang các địa điểm thực tế, cùng một nơi có khách muốn ghé nhanh, có khách muốn ở lại lâu hơn. Vì vậy, em cho khách nhập `visit_minutes` một lần trong yêu cầu của mình. Nếu khách chọn **45 phút**, bộ lập lịch dành **45 phút ở mỗi điểm được ghé** trong chuyến đó. Thời gian đi đường và chờ mở cửa được cộng riêng. [Tệp yêu cầu của khách](../data/request-example.json) · [Mã gán thời lượng cho từng điểm](../travel_planner/solver_input.py#L40)

4. **Tra cứu thông tin còn thiếu và xây dựng lớp tiền xử lý cho bộ lập lịch.** Đã dùng Google để tìm bổ sung giá vé và giờ mở cửa, đồng thời đối chiếu tọa độ trên Google Maps với địa chỉ do các điểm đến và cổng du lịch công bố. Khi có nhiều mức vé hoặc khung giờ cho cùng một điểm, bộ dữ liệu dùng một phương án phù hợp với lượt tham quan và lưu nguồn để tra lại. Ví dụ, Làng lụa Hội An dùng mức vé tham quan tự do 50.000 đồng và khung giờ 08:30–16:30. [Danh mục và nguồn tra cứu](../data/enriched/catalog.json) · [Giá tham quan Làng lụa Hội An](https://localtrips.org/products/hoi-an-silk-village-da-nang) · [Giờ tham quan trên Hộ chiếu Di sản Đà Nẵng](https://danangfantasticity.com/wp-content/uploads/2026/01/Ho-Chieu-Di-san-Da-Nang.pdf#page=9)

   - **Ghép và chuẩn hóa thông tin từng điểm.** Dùng mã địa điểm để ghép tọa độ, giá vé, giờ mở cửa và dữ liệu đường đi. Quy đổi loại hình từ các nguồn về cùng bộ thẻ sở thích. Ví dụ, Bảo tàng Điêu khắc Chăm Đà Nẵng có thẻ văn hóa và lịch sử. [Mã ghép và chuẩn hóa dữ liệu](../data_pipeline/catalog/visit.py#L146)
   - **Chọn dữ liệu áp dụng cho ngày khách đi.** Tra giá và giờ theo ngày, kiểm tra đường ô tô từ ga đến từng điểm rồi quay về ga. Với các điểm nằm trong cùng một vé, bộ lập lịch dùng điểm đại diện để tránh tính tiền hai lần. [Mã chọn giá vé và giờ mở cửa theo ngày](../data_pipeline/catalog/enrichment.py#L59)
   - **Chuẩn bị dữ liệu để xếp lịch.** Gán số phút tham quan khách đã nhập cho mỗi điểm và lấy thời gian đi theo từng chiều. Bộ lập lịch nhận ba đầu vào gồm yêu cầu của khách, danh sách điểm và bảng thời gian đi đường. [Mã chuẩn bị đầu vào cho bộ lập lịch](../travel_planner/solver_input.py#L61)



5. **Chạy thử bộ lập lịch cho ngày 05/12/2026.** Em dùng yêu cầu xuất phát từ Ga Đà Nẵng lúc 08:00, quay về ga chậm nhất lúc 17:00, ngân sách vé 200.000 đồng và thời gian tham quan 45 phút mỗi điểm. Khách ưu tiên lịch sử, văn hóa và nghệ thuật. [Yêu cầu dùng để chạy thử](../data/request-example.json)

   Sau khi rà soát **104 địa điểm**, hệ thống xác định **84 điểm đủ điều kiện** để bộ lập lịch lựa chọn. Lịch đề xuất có tổng tiền vé **175.000 đồng** và về ga lúc **16:54**. Kết quả đã qua kiểm tra giờ tham quan, thời gian di chuyển và ngân sách. [Kết quả lọc địa điểm theo ngày](../data/enriched/dated/2026-12-05/5d2cc354ee3c04eb6b450f1ac497e83f299317dcf265dca6427333d98a919f2f/coverage.json)

   **Thời gian chạy.** Em đặt giới hạn giải **10 giây**. Tính từ lúc bắt đầu giải, CP-SAT tìm được lịch có điểm ghé đầu tiên sau **1,13 giây** và đạt điểm số tốt nhất của lần chạy sau **1,56 giây**. Bộ giải tiếp tục tìm kiếm và dừng sau **10,07 giây**. Tính cả chuẩn bị dữ liệu và kiểm tra lịch, hệ thống trả kết quả sau **10,30 giây**.

   **Kiểm tra tối ưu.** Hàm mục tiêu ưu tiên tổng điểm thưởng, rồi ưu tiên lịch có ít phút đi đường hơn khi bằng điểm thưởng. Lịch đạt giá trị mục tiêu **13.306**. Khi dừng, CP-SAT vẫn còn cận trên **51.439** và trả trạng thái `FEASIBLE`, nghĩa là lịch hợp lệ nhưng chưa được chứng minh tối ưu. Khi bộ giải chứng minh không còn lịch nào có điểm cao hơn, nó trả `OPTIMAL`. [Mã tính hàm mục tiêu](../travel_planner/solver.py#L188) · [Mã ghi trạng thái và cận trên](../travel_planner/solver.py#L231)

   **Chạy yêu cầu này trên phiên bản hiện tại.** Từ thư mục gốc của dự án, dùng lệnh dưới đây để lập lịch với ma trận OSRM đã lưu cho ngày 05/12/2026. [Phiên bản buổi 6](LAP_LICH_16_DIA_DIEM.md) xét 100 điểm thay vì 84 điểm như ở buổi 5 nên lịch trả về có thể khác kết quả trên.

   ```sh
   .venv/bin/python -B -m travel_planner --snapshot b4-8e2fba578efd72824581fe19 --enriched --method osrm --request data/request-example.json --time-limit 10
   ```

## Công việc dự kiến

**Xây dựng bộ 300 ca kiểm thử để đánh giá bộ lập lịch.** Dùng thời gian di chuyển từ ma trận OSRM. Trong mỗi nhóm, tạo các mức khó bằng cách thay đổi độ rộng của khung giờ tham quan (`time window`), giới hạn thời gian chuyến đi, số lượng ràng buộc và cách phân bố điểm thưởng giữa các địa điểm.

| Nhóm | Số địa điểm mỗi ca | Số ca kiểm thử |
| --- | ---: | ---: |
| Small | 5–10 | 100 |
| Medium | 11–30 | 100 |
| Large | 31–100 | 100 |
| **Tổng** | | **300** |

**Kết quả thực hiện mục 300 ca.** Đã khóa bộ `b5-v1` với 240 ca tinh chỉnh và 60 ca đánh giá cuối. Cả 300 ca có lịch minh chứng hợp lệ và hai lần sinh độc lập cho cùng SHA-256. Đã chạy thử baseline trên 12 ca tinh chỉnh, mỗi nhóm một ca cho từng kịch bản, với một worker, seed 0 và giới hạn 10 giây mỗi ca. Có 7 lượt `OPTIMAL`, 4 lượt `FEASIBLE` và 1 lượt `UNKNOWN` (B5-large-049). Cả 11 lịch tìm được đều qua bộ kiểm tra. [Manifest chuẩn và danh sách 12 ca](../evaluation/fixtures/b5-v1-manifest.json) · [Lệnh tạo bộ ca, kiểm tra và chạy lại baseline](../evaluation/README.md#bộ-300-ca-b5)

Hoàn thiện nốt bộ evaluation để sau này làm phương pháp so sánh với cp sat hoặc tinh chỉnh cp sat cho tối ưu với bài toán của mình rồi so sánh baseline

| Evaluation Group | Metrics |
| --- | --- |
| **Correctness Evaluation** | Feasibility Rate, Constraint Violations |
| **Solution Quality Evaluation** | Objective Value, Optimality Gap, Optimality Rate |
| **Performance Evaluation** | Solving Time, P95 Latency, Scalability |

- **Feasibility Rate** đo tỷ lệ tìm được lịch hợp lệ có điểm ghé trong các ca có thể lập lịch.
- **Constraint Violations** đếm số lần vi phạm giờ tham quan, ngân sách hoặc giờ quay về.
- **Objective Value** chấm điểm lịch theo tổng điểm thưởng. Nếu bằng điểm, ưu tiên lịch đi đường ít hơn.
- **Optimality Gap** đo mức chênh với điểm tối ưu hoặc cận trên khi chưa biết điểm tối ưu.
- **Optimality Rate** đo tỷ lệ lượt chạy chứng minh được lịch tìm ra là tối ưu.
- **Solving Time** đo thời gian từ lúc gọi bộ giải đến lúc nhận kết quả.
- **P95 Latency** là mốc thời gian mà 95% lượt lập lịch hoàn thành, tính cả chuẩn bị và kiểm tra kết quả.
- **Scalability** xem thời gian chạy và tỷ lệ tìm được lịch thay đổi ra sao khi tăng số địa điểm.

Vẽ biểu đồ thông qua các metrics tính được.

## Kết quả đánh giá baseline trên 300 ca

Ngày 11/12/2026, em chạy lại toàn bộ `b5-v1` với CP-SAT baseline, một worker, seed 0 và giới hạn giải 10 giây/ca. Bộ giải tìm được lịch có ít nhất một điểm ghé ở **240/300 ca (80%)**. Trong đó, **177/300 ca (59%)** được chứng minh tối ưu, 63 ca có nghiệm `FEASIBLE`. Cả 240 lịch đều qua kiểm tra với **0 vi phạm ràng buộc**. 60 lượt còn lại trả `UNKNOWN` dù mỗi ca đều có lịch minh chứng.

| Quy mô | Có lịch hợp lệ | Chứng minh tối ưu | Thời gian giải trung vị | P95 toàn trình |
| --- | ---: | ---: | ---: | ---: |
| Small | 100/100 | 100/100 | 0,0061 giây | 0,0190 giây |
| Medium | 89/100 | 71/100 | 0,2042 giây | 10,0108 giây |
| Large | 51/100 | 6/100 | 10,0024 giây | 10,1075 giây |
| **Toàn bộ** | **240/300** | **177/300** | **0,2042 giây** | **10,0891 giây** |

Trên 240 lịch hợp lệ, trung vị tổng điểm thưởng là **6**, trung vị thời gian đi đường là **54 phút** và trung vị gap tương đối là **0%**. Riêng 51 ca Large có nghiệm đạt trung vị gap **237,06%**, tính theo khoảng cách giữa cận trên và giá trị nghiệm tìm được. Các ca chưa có nghiệm vẫn được tính trong tỷ lệ tìm lịch và P95. Trên tập đánh giá cuối, baseline tìm được **48/60 lịch** và chứng minh tối ưu **36/60 ca**.

[Báo cáo tám chỉ số và bốn biểu đồ](../evaluation/results/b5-v1-baseline/report.md) · [Dữ liệu từng ca để so sánh phương pháp](../evaluation/results/b5-v1-baseline/trials.csv) · [Mã tạo báo cáo](../evaluation/b5_report.py).
