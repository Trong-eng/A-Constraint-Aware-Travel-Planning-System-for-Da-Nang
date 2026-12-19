# OSRM cho ma trận B4

Dịch vụ xe ô tô chạy ở `http://127.0.0.1:5000`. Đồ thị dùng MLD và profile `car.lua` nguyên bản của OSRM v26.11.0. Bản dữ liệu Việt Nam ngày 30/11/2026 có thời điểm chốt OSM **2026-11-30 21:26:17 UTC**. Phiên bản, digest image, mã băm tệp nguồn và mã băm bản cắt nằm trong [road-graph.json](road-graph.json). [Bản đồ Việt Nam từ Geofabrik](https://download.geofabrik.de/asia/vietnam.html) · [OSRM v26.11.0](https://github.com/Project-OSRM/osrm-backend/releases/tag/v26.11.0)

Osmium 1.18.0 cắt theo khung **106,85°E–108,95°E và 14,70°N–16,55°N**, bao quanh toàn bộ điểm có tọa độ của B4 và vùng lân cận. Chiến lược `complete_ways` giữ đủ các nút của đường đi qua biên khung. Giới hạn vùng cắt có thể ảnh hưởng đến hành trình cần đi xa ra ngoài vùng. [Tài liệu Osmium Extract](https://docs.osmcode.org/osmium/latest/osmium-extract.html)

## Dựng và chạy

Cần Docker, curl và Python 3.11 trở lên. Chạy từ thư mục gốc dự án:

```sh
python3 docker/osrm/setup.py prepare
python3 docker/osrm/setup.py serve
```

Thư mục dữ liệu mặc định là `/tmp/b4-osrm`. Có thể đặt `B4_OSRM_CACHE` hoặc truyền `--cache` vào cả hai lệnh để dùng thư mục khác ngoài repo. Lệnh `prepare` xác minh SHA-256 trước khi dùng dữ liệu và chỉ đưa đồ thị vào thư mục đích sau khi hoàn tất cả ba bước `extract`, `partition` và `customize`. Nếu liên kết tải của bản có ngày đã hết hạn, đặt tệp `vietnam-261130.osm.pbf` có cùng SHA-256 vào thư mục dữ liệu. [Các tệp tải về của Geofabrik](https://download.geofabrik.de/asia/vietnam.html) · [Quy trình MLD của OSRM](https://github.com/Project-OSRM/osrm-backend/tree/v26.11.0#quick-start)

```sh
docker logs --tail 20 danang-b4-osrm
docker stop danang-b4-osrm
```

## Kiểm tra Table

```sh
curl -fsS 'http://127.0.0.1:5000/table/v1/driving/108.2232677,16.0603007;108.247174,16.0619421?annotations=distance,duration&exclude=ferry&radiuses=300;300'
```

Tọa độ trong URL theo thứ tự **kinh độ, vĩ độ**. Khoảng cách trả về theo mét, thời gian theo giây. Trong chế độ ô tô B4, truyền `exclude=ferry` cho cả Nearest và Table. Dịch vụ mặc định chỉ tìm đường trong bán kính 300 m quanh tọa độ, có thể đổi từng điểm bằng `radiuses`. `NoSegment` nghĩa là không tìm được đoạn đường phù hợp quanh tọa độ. Table trả `null` cho chặng giữa hai điểm đã khớp vào mạng đường mà không có tuyến ô tô giữa chúng. [Tài liệu HTTP OSRM](https://project-osrm.org/docs/v26.6.1/http.html#table-service) · [Profile xe ô tô](https://github.com/Project-OSRM/osrm-backend/blob/v26.11.0/profiles/car.lua)

Lần kiểm tra ngày 01/12/2026 trả về 5.021,9 m và 376,8 giây từ Bảo tàng Điêu khắc Chăm đến biển Mỹ Khê. Chiều ngược lại là 2.806,2 m và 191,4 giây. Khi thêm Giếng Xóm Cấm trên Cù Lao Chàm (`108.4972099,15.9550904`) vào yêu cầu Table với `exclude=ferry`, cả hai chiều nối đảo với hai điểm đất liền đều trả `null`. Nearest trả `NoSegment` cho điểm ngoài khơi `108.762,16.02` ở bán kính 300 m.

Nguồn dữ liệu © OpenStreetMap contributors. [Giấy phép ODbL](https://www.openstreetmap.org/copyright)
