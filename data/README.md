# Dữ liệu địa điểm du lịch Đà Nẵng

Snapshot hiện hành được ghi trong [LATEST](LATEST). Danh sách dùng địa giới
Đà Nẵng sau khi sáp nhập toàn bộ tỉnh Quảng Nam và thành phố Đà Nẵng cũ.
[Nghị quyết 202/2025/QH15](https://vanban.chinhphu.vn/?classid=0&docid=213930&pageid=27160).

## Lập lịch từ danh mục 104 địa điểm

Chạy từ thư mục gốc với môi trường Python đã cài [phụ thuộc của dự án](../requirements.txt).
[Yêu cầu mẫu](request-example.json) dành cho ngày 05/12/2026, từ 08:00 đến
17:00, với ngân sách vé 200.000 đồng, sở thích `history`, `culture`, `art`
và 45 phút tại mỗi điểm tham quan thông thường. Để đổi lịch, đặt `visit_date` từ 03/12/2026 trở đi
và `visit_minutes` bằng số phút nguyên dương muốn dành cho các điểm này. Với show, bộ giải dùng giờ bắt đầu và kết thúc của suất.
Có thể đặt `max_travel_minutes` để giới hạn tổng thời gian đi đường.

```sh
.venv/bin/python -m travel_planner --snapshot latest \
  --request data/request-example.json
```

Lệnh dùng giá vé phổ thông dành cho người lớn Việt Nam không thường trú tại
Đà Nẵng, ngày và giờ địa phương, ô tô đi và về Ga Đà Nẵng. Giờ theo thứ, mùa
và ngày cụ thể được áp dụng theo phạm vi công bố của từng nguồn. Lệnh chạy
với ma trận đã lưu và xuất các lý do bỏ qua địa điểm theo ngày đi. Mặc định bộ giải dùng thời gian OSRM. Chọn `--method estimated`
để dùng `ceil(6 × km đường chim bay)` trên cùng tập chặng ô tô được phép.
Thêm `--output-dir` với một thư mục mới hoặc rỗng để lưu `plan.json`, ba
tệp đầu vào cho `travel_planner.native_cli` và `corpus.json` cho công cụ đánh giá.

| Tệp | Nội dung |
| --- | --- |
| [catalog.json](enriched/catalog.json) | 104 địa điểm có tọa độ, mức vé, khung tham quan và nguồn tra cứu. |
| [admissions.csv](enriched/admissions.csv) | Bảng tra giá và giờ, kèm ngày áp dụng minh họa và nguồn của từng điểm. |
| [matrix.json](enriched/matrix.json) | Ma trận 105 × 105 kể cả Ga Đà Nẵng. Có 100 địa điểm có tuyến ô tô cả hai chiều từ ga. |
| [research.json](enriched/research.json) | Căn cứ được lệnh lập lịch dùng để áp giá và giờ theo ngày yêu cầu. |

Các giá vé và khung giờ chọn từ phương án tham khảo mang nhãn `reference_option`
cùng nguồn áp dụng. Ngày 05/12/2026 có 100 địa điểm đáp ứng đầu vào của bộ
giải. Bốn điểm thiếu tuyến ô tô đi và về từ Ga Đà Nẵng. Giờ trong ngày và ngân sách của khách quyết định những điểm có thể ghé trong một lịch cụ thể. [Kết quả kiểm tra 104 điểm](../docs/LAP_LICH_16_DIA_DIEM.md). Hồ sơ tra cứu toàn
bộ 206 điểm của snapshot nằm trong [bản đối chiếu ngày 03/12/2026](review/2026-12-03-full/gaps.csv).

### Tra cứu nhanh ngày 05/12/2026

- [places.json](enriched/exports/2026-12-05/places.json) xếp 104 địa điểm theo tên. Mỗi mục ghi giá vé bằng đồng, khung giờ, thẻ sở thích, tọa độ và số phút đi từ ga (`minutes_from_station`) và về ga (`minutes_to_station`). Với `fixed_start`, mỗi khung giờ là một suất diễn trọn vẹn. Trường `reference_options` đánh dấu giờ hoặc giá vé tham khảo. Dùng `place_id` để xem nguồn và điều kiện áp dụng trong [catalog.json](enriched/catalog.json).
- [travel_minutes.json](enriched/exports/2026-12-05/travel_minutes.json) dùng tên điểm đi ở lớp ngoài, tên điểm đến ở lớp trong. Tìm `"Công viên APEC": {` rồi tìm `"Chợ Hàn"` trong mục đó để thấy chiều đi mất 2 phút. Chiều về mất 3 phút. Giá trị `null` nghĩa là OSRM không tìm được tuyến ô tô cho chiều đó.

Hai tệp này chỉ dùng để tra cứu. Demo đọc ma trận gốc và áp dụng giá, giờ theo ngày đi.
Để lấy ba tệp đầu vào theo mã địa điểm cho bộ giải, thêm `--output-dir` với đường dẫn thư mục mới hoặc rỗng vào lệnh lập lịch ở trên.

## Kết quả ngày 30/11/2026

| Nguồn | Đã thu / nguồn báo | Giữ | Gộp | Ngoài địa bàn | Chờ xác minh |
| --- | ---: | ---: | ---: | ---: | ---: |
| FantastiCity | 165 / 165 | 151 | 4 | 0 | 10 |
| Du lịch Bản Địa | 134 / 134 | 55 | 41 | 34 | 4 |
| **Tổng** | **299 / 299** | **206** | **45** | **34** | **14** |

Có 53 địa điểm chỉ xuất hiện ở Du lịch Bản Địa và 43 địa điểm có hồ sơ ở cả
hai nguồn. JSON Du lịch Bản Địa ghi ngày cập nhật là 11/11/2026. FantastiCity
trả nội dung giới thiệu cho 102 trong 103 liên kết bài viết riêng biệt.
Bài Biển Non Nước (9511) báo lỗi từ nguồn. Bản ghi của bãi biển vẫn có
trong dữ liệu và bảng đối chiếu.
[Bản đồ FantastiCity](https://vrmap.danangfantasticity.com/) ·
[JSON Du lịch Bản Địa](https://mytour.danang.vn/ai/local-attractions.json).

## Chạy lại

Từ thư mục gốc của dự án, chạy lệnh sau với Python 3.12.

```sh
python3 -m data_pipeline --snapshot latest
```

Lệnh đọc hai bản gốc và các quyết định đã lưu trong snapshot, dựng lại danh
sách và đối chiếu từng tệp với bản đã công bố. Có thể truyền mã snapshot thay
cho `latest`.

## Cập nhật từ nguồn

Cài Playwright và Chromium trong môi trường Python dùng để thu dữ liệu.

```sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 -m data_pipeline --refresh
```

Có thể đặt `B4_CHROME_EXECUTABLE` thành đường dẫn đến Chrome đã cài. FantastiCity
được đọc qua trình duyệt và đối chiếu số thẻ với tổng đang hiển thị. Du lịch
Bản Địa được tải qua HTTP, với trình duyệt làm phương án dự phòng khi phản hồi
không phải JSON hợp lệ. Một lỗi thu hoặc lỗi đếm làm lệnh trả về mã khác 0 và
giữ nguyên `LATEST`.

Nếu hai bản gốc đã được thu riêng, nhập chúng bằng lệnh sau.

```sh
python3 -m data_pipeline --from-raw /đường/dẫn/fantasticity.json /đường/dẫn/local-attractions.json
```

Bản FantastiCity gồm thứ tự mã theo giao diện, các đối tượng nguồn nhúng trong
trang và trạng thái từng bài chi tiết. Bản Du lịch Bản Địa là JSON của nguồn.
Hai mục FantastiCity có trong dữ liệu nhúng nhưng không xuất hiện ở danh sách
giao diện được liệt kê trong `embedded_not_listed_ids` của manifest.

## Đọc snapshot

| Tệp | Nội dung |
| --- | --- |
| `raw/` | Hai bản thu cùng mã nguồn để tra ngược. |
| `places.json` | Danh sách địa điểm vật lý, mỗi điểm có một `place_id` và các hồ sơ nguồn. |
| `reconciliation.csv` | Một dòng cho mỗi mục nguồn, có trạng thái, lý do, căn cứ và `place_id` nếu đã xác định. |
| `manifest.json` | Tổng số nguồn công bố, số đã thu, kết quả đối chiếu và SHA-256 từng tệp. |
| `review.json` | Các quyết định phạm vi và gộp đã dùng cho snapshot này. |
| `identities-before.json`, `identities.json` | Ánh xạ mã nguồn sang mã điểm trước và sau khi công bố. |

Tọa độ trong hồ sơ nguồn là giá trị do nguồn công bố. Các ghim đã biết có vấn
đề và cụm có tọa độ mâu thuẫn giữ nguyên bằng chứng nguồn. Giá trị tọa độ chung
cho các trường hợp ấy để trống khi cần xác minh. Những điểm địa phương chưa
có tọa độ vẫn được giữ khi đã xác định được địa điểm vật lý.

Các quyết định mặc định cho lượt cập nhật mới nằm trong
[scope_decisions.json](rules/registry/scope_decisions.json) và
[merge_decisions.json](rules/registry/merge_decisions.json).

## Ma trận di chuyển

[Ma trận lưu sẵn](enriched/matrix.json) dùng cùng thứ tự `node_ids` cho
hàng và cột. Nó lưu khoảng cách đường chim bay (km), ước lượng di chuyển
`ceil(6 × km)` (phút), khoảng cách OSRM (m), thời gian OSRM (giây) và trạng
thái từng chặng có hướng. Trong 104 địa điểm, 48 điểm có tọa độ xác minh
riêng và 56 điểm dùng ghim đối chiếu theo nguồn. [Bảng tọa độ](enriched/coordinates.csv) ·
[Báo cáo độ phủ](enriched/coverage.json).

Điểm trên đất liền và trên đảo dùng cùng dữ liệu đường. Chế độ ô tô loại phà.
Lượt tính dùng OSRM v26.11.0, profile `car`, thuật toán MLD và OpenStreetMap
chốt lúc 21:26:17 UTC ngày 30/11/2026. Khoảng cách là chiều dài của tuyến nhanh
theo profile. [Thông tin đồ thị và lệnh dựng OSRM](../docker/osrm/README.md) ·
[Tài liệu Table](https://project-osrm.org/docs/v26.6.1/http.html#table-service).

Để tính lại ma trận cho toàn bộ snapshot, khởi động OSRM ở cổng 5000 bằng
hướng dẫn Docker ở trên, rồi chạy từ thư mục gốc.

```sh
python3 -m data_pipeline.routing.matrix build --snapshot latest --output-dir /tmp/danang-routing
```

Có thể truyền `--origin` với tệp JSON có cùng định dạng
[điểm xuất phát mẫu](origin-ga-da-nang.json), hoặc lặp `--coordinates` để dùng
bảng quyết định tọa độ riêng. Bán kính ghim đường mặc định là 350 m. Mỗi khối
OSRM thành công được lưu vào SQLite theo phiên bản đồ thị và cặp tọa độ có
hướng. Đổi một tọa độ chỉ phát sinh truy vấn OSRM cho các chặng liên quan.
Lượt có lỗi kỹ thuật lưu tệp `.partial` và giữ bản ma trận đã hoàn thành.

Đường chéo bằng `0`. Bảng dưới mô tả trạng thái của từng chặng.

| Trạng thái | Ý nghĩa |
| --- | --- |
| `ok` | OSRM tính được cả mét lẫn giây. |
| `missing_coordinates` | Một đầu chặng chưa có tọa độ đủ căn cứ. |
| `no_car_route` | Table trả về ô tuyến rỗng hoặc có căn cứ địa điểm không đón được ô tô tại mốc đã chọn. |
| `snap_unresolved` | OSRM chưa tìm được đoạn đường trong bán kính ghim quanh tọa độ. |
| `service_error` | Có lỗi dịch vụ hoặc phản hồi trong lượt tính. Có thể chạy lại để tiếp tục. |

Lệnh xuất dưới đây nhận một tệp JSON dạng danh sách mã điểm, gồm điểm xuất
phát. Hai ma trận xuất dùng cùng tập mã và cùng tập chặng ô tô. Thời gian
OSRM làm tròn lên phút. Chặng `no_car_route` có giá trị `H + 1` trong cả
hai ma trận, với `H` là số phút của chuyến. Lệnh báo lỗi nếu tập được chọn
còn ô thiếu tọa độ, chưa ghim được đường hoặc lỗi dịch vụ.

```sh
python3 -m data_pipeline.routing.matrix export \
  --matrix data/enriched/matrix.json \
  --point-ids selected-ids.json --trip-minutes 480 --output travel-views.json
```

Dữ liệu đường © OpenStreetMap contributors. [Giấy phép ODbL](https://www.openstreetmap.org/copyright).

## Đánh giá CP-SAT trên địa điểm Đà Nẵng

`evaluation.cases` tạo bốn ca từ cùng yêu cầu và tập điểm đủ điều kiện, kết
hợp hai cách tính thời gian di chuyển với thời lượng tham quan 45 hoặc 90
phút. Bộ ca nhỏ chọn tối đa bảy điểm để đối chiếu với vét cạn. Xem lệnh
dựng bộ ca, chạy từng cấu hình và đọc kết quả trong
[hướng dẫn kiểm chứng](../evaluation/README.md).
