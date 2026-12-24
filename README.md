# A Constraint-Aware Travel Planning System for Da Nang

**DanangGo · Lập lịch du lịch Đà Nẵng trong một ngày**

Bạn có hai giờ trước chuyến tàu, muốn ghé vài nơi gần ga và về đúng giờ? **DanangGo** chọn địa điểm và sắp thứ tự ghé theo thời gian, ngân sách vé, sở thích và dự báo mưa. Bạn nhận được lịch từng chặng, gồm giờ đến, thời gian chờ, giờ tham quan, tiền vé và giờ quay về điểm xuất phát.

[Chạy demo](#chạy-demo) · [Thử một chuyến đi](#thử-một-chuyến-đi) · [Kết quả 300 ca](#kết-quả-trên-300-ca) · [Tài liệu kỹ thuật](#tài-liệu-kỹ-thuật)

## Chạy demo

Chuẩn bị **Git**, **Python 3.12** (lệnh `python3` có mô-đun `venv`) và **Node.js 22.13 trở lên** kèm npm. Dùng Terminal trên macOS, Linux hoặc WSL trên Windows. Cần Internet để tải thư viện lần đầu và lấy dự báo thời tiết khi lập lịch.

```sh
git clone https://github.com/Trong-eng/A-Constraint-Aware-Travel-Planning-System-for-Da-Nang.git "A Constraint-Aware Travel Planning System for Da Nang"
cd "A Constraint-Aware Travel Planning System for Da Nang"
./demo.sh
```

Khi Terminal hiện `Uvicorn running`, mở **[http://127.0.0.1:8765](http://127.0.0.1:8765)**. Giữ Terminal mở khi dùng và nhấn `Ctrl+C` để dừng. Những lần sau, chạy `./demo.sh` từ thư mục dự án.

Script tạo môi trường Python riêng, cài các gói cần thiết, biên dịch giao diện rồi phục vụ cả web và API trên cùng một cổng. Dữ liệu địa điểm và thời gian đi ô tô đã có sẵn. Bạn không cần khóa API, Docker hay mô hình ngôn ngữ.

<details>
<summary>Nếu chưa mở được ứng dụng</summary>

- **Thiếu công cụ** — Kiểm tra `python3 --version`, `node --version` và `npm --version`. Nếu máy dùng Python khác làm mặc định, chạy `python3.12 -m venv .venv` trước lần khởi động đầu tiên.
- **Cổng 8765 đã bận** — Chạy `PORT=8766 ./demo.sh` rồi mở [http://127.0.0.1:8766](http://127.0.0.1:8766).
- **Không tải được dự báo** — Kiểm tra kết nối, chọn ngày trong khoảng cho phép hoặc thử lại sau vài phút. Ứng dụng dừng lập lịch khi thiếu dữ liệu mưa cần thiết.
- **Chưa tìm được lịch** — Mở **CP-SAT** để xem trạng thái. Nếu bộ giải hết giờ (`UNKNOWN`), thử tăng **Thời gian giải tối đa**. Nếu không có lịch phù hợp, thử kéo dài chuyến đi, giảm thời lượng ghé hoặc tăng giới hạn đi đường.

</details>

## Thử một chuyến đi

1. Giữ **Ga Đà Nẵng** làm điểm xuất phát và chọn ngày mai. Trong **Chọn kịch bản mẫu**, chọn **Hai giờ buổi sáng**. Chuyến đi bắt đầu lúc 08:00, về trước hoặc đúng 10:00, ngân sách vé 100.000 đồng và tối đa 30 phút đi đường.
2. Nhấn **Lập lịch trình**. Chọn một điểm trong lịch để xem trên bản đồ. Mở **Giới thiệu** để đọc mô tả và bài viết về địa điểm. Mở **Xác suất mưa theo giờ** để xem khung giờ bị loại.
3. Chọn **Chỉnh sửa chuyến đi**, đổi điểm xuất phát sang **Chợ Hàn** và thử giảm ngân sách vé xuống 0 đồng. Nhấn **Lập lại lịch trình** rồi **So sánh với lịch trước**. Trình duyệt lưu tối đa 10 lịch thành công trong **Lịch sử**.

<p align="center">
  <img src="report/figures/screenshots/itinerary.png" width="720" alt="Ví dụ lịch từ Ga Đà Nẵng qua Chợ Cồn và Hội Thánh Truyền Giáo Cao Đài Đà Nẵng, quay về ga lúc 09:47">
</p>

*Ví dụ một chuyến đi hai giờ. Lịch thực tế phụ thuộc ngày đi và dự báo mưa.* [Xem biểu mẫu](report/figures/screenshots/request.png) · [Xem màn hình so sánh](report/figures/screenshots/comparison.png)

## Cách DanangGo chọn địa điểm

- **Điểm đi và về.** Chọn Ga Đà Nẵng hoặc một trong 100 địa điểm tham quan làm điểm hẹn. Lịch quay lại đúng nơi đó. Điểm hẹn không tính tiền vé, điểm thưởng hay thời gian tham quan. Số nơi có thể ghé phụ thuộc ngày đi và giờ mở cửa.
- **Thời lượng và tiền vé.** Điểm thông thường dùng thời lượng bạn nhập. Suất diễn phải bắt đầu đúng giờ và kéo dài theo chương trình. Các điểm dùng chung một vé chỉ tính tiền một lần. Ngân sách trong biểu mẫu chỉ tính vé tham quan.
- **Tránh mưa.** Với 46 điểm ngoài trời và 32 điểm kết hợp, cả lượt ghé phải nằm trong các giờ có xác suất mưa **không quá 50%**. Ví dụ, nếu xác suất mưa từ 15:00 là 60%, khách có thể kết thúc lượt ghé lúc 15:00 nhưng không thể ở đến 15:01. Quy tắc này không áp dụng cho 22 điểm trong nhà, thời gian chờ hay di chuyển.
- **Sở thích.** Mỗi điểm ghé được 1 điểm thưởng, cộng 1 điểm cho mỗi thẻ trùng sở thích. Bộ giải ưu tiên tổng điểm thưởng cao nhất. Khi bằng điểm, lịch có ít phút đi đường hơn được ưu tiên.

Giao diện **React + Leaflet** gửi biểu mẫu tới **FastAPI**. Máy chủ lấy dự báo theo giờ từ Open-Meteo, lọc khung giờ tham quan rồi dùng **Greedy** để gợi ý một lịch ban đầu. **OR-Tools CP-SAT** tìm lịch tốt hơn. Hệ thống kiểm tra lại lịch với yêu cầu và dữ liệu thời tiết trước khi trả kết quả.

**Thời gian giải tối đa** mặc định là **10 giây**. Bạn có thể nhập số giây nguyên từ **2** trở lên cho từng lần lập lịch (trường `time_limit_seconds` của `POST /api/plan`). Giới hạn chỉ áp dụng cho bước tìm kiếm của CP-SAT. Thời gian lấy dự báo và kiểm tra lịch được tính riêng.

| Thành phần | Điều cần biết khi dùng |
| --- | --- |
| [Dự báo thời tiết](demo/forecast.py) | Theo giờ Việt Nam, lưu tạm 15 phút. Chọn được tối đa 14 ngày tới. Ngày đã qua dùng dự báo lưu trữ, tối đa 92 ngày trước và trong phạm vi dữ liệu tham quan. |
| [Bản đồ](frontend/src/basemap.ts) | Nền OpenStreetMap có sơ đồ dự phòng. Đường nối ghim minh họa thứ tự ghé. Thời gian ô tô lấy từ ma trận OSRM theo từng chiều, chưa tính giao thông trực tiếp. |
| [Danh mục](data/README.md) | Giá vé và giờ mở cửa là dữ liệu tham khảo. Xem [100 bài giới thiệu](docs/KIEM_TRA_BAI_VIET.md) và [phân loại trong nhà, ngoài trời, kết hợp](demo/environments.json). |
| [Thông tin bộ giải](travel_planner/solver.py) | `OPTIMAL` nghĩa là đã chứng minh tối ưu. `FEASIBLE` nghĩa là có lịch hợp lệ nhưng có thể còn lịch tốt hơn. `UNKNOWN` nghĩa là chưa đủ căn cứ kết luận trong thời gian cho phép. |

## Kết quả trên 300 ca

Khi thêm gợi ý Greedy, CP-SAT tìm được **300/300 lịch hợp lệ**, tăng 56 lịch so với bản gốc. Trong 244 ca cả hai cùng có lịch, bản có gợi ý đạt điểm cao hơn ở 33 ca, bằng ở 199 ca và thấp hơn ở 12 ca.

| Chỉ số | CP-SAT gốc | CP-SAT + Greedy Hint | Greedy chạy riêng |
| --- | ---: | ---: | ---: |
| Tỷ lệ có lịch hợp lệ | 81,33% | 100% | 100% |
| Số vi phạm ràng buộc | 0 trên 244 lịch | 0 trên 300 lịch | 0 trên 300 lịch |
| Điểm mục tiêu Z trung vị¹ | 2.439,5 | 2.461 | 2.147 |
| Khoảng cách tới cận trên trung vị¹ | 0% | 0% | — |
| Tỷ lệ chứng minh tối ưu | 59% | 58,67% | — |
| Thời gian giải trung vị | 0,1829 giây | 0,1515 giây | 0,0013 giây |
| Thời gian xử lý P95 | 10,0888 giây | 10,1563 giây | 0,0567 giây |
| Tỷ lệ có lịch theo nhóm nhỏ → vừa → lớn | 100% → 88% → 56% | 100% → 100% → 100% | 100% → 100% → 100% |

¹ Để so sánh công bằng, các trung vị Z và gap ở đây cùng dùng 244 yêu cầu có lịch từ cả ba phương pháp. Điểm `Z = H × U − T` ưu tiên tổng điểm thưởng U, sau đó chọn lịch ít phút lái xe T hơn. Mỗi lượt ghé mất ít nhất một phút trong quỹ thời gian H. Greedy chạy riêng không tính cận trên hay chứng minh tối ưu.

Bộ thử nghiệm dùng 300 yêu cầu xuất phát và quay về Ga Đà Nẵng, **không xét thời tiết**. Hai cấu hình CP-SAT có 10 giây tìm kiếm mỗi ca. Thời gian toàn trình tính cả chuẩn bị và kiểm tra kết quả. P95 dùng cả 300 lượt của từng phương pháp, kể cả lượt chưa tìm được lịch.

[Báo cáo và biểu đồ](evaluation/results/b5-v1-comparison/report.md) · [Đối chiếu từng ca](evaluation/results/b5-v1-comparison/paired.csv) · [Hướng dẫn chạy lại](evaluation/README.md#so-sánh-greedy-và-cp-sat-trên-300-ca)

## Tài liệu kỹ thuật

| Thư mục | Nội dung |
| --- | --- |
| [frontend/](frontend/) | Biểu mẫu, bản đồ, lịch trình, lịch sử và so sánh |
| [demo/](demo/) | API, dự báo, mô tả và phân loại địa điểm |
| [travel_planner/](travel_planner/) | Mô hình CP-SAT, Greedy, ràng buộc thời tiết và kiểm tra lịch |
| [data/](data/README.md) · [data_pipeline/](data_pipeline/) | Dữ liệu gốc, quy tắc xử lý, giá vé và giờ mở cửa |
| [docker/osrm/](docker/osrm/README.md) | Dựng lại dịch vụ định tuyến khi cần cập nhật ma trận |
| [evaluation/](evaluation/README.md) · [tests/](tests/) | Bộ đề, công cụ đo và kiểm thử |
| [docs/](docs/) · [report/](report/README.txt) | [Phiếu buổi 6](docs/PHIEU_NHIEM_VU_B6.md), ghi chú nghiên cứu và mã nguồn báo cáo LaTeX |

<details>
<summary>Kiểm thử, phát triển giao diện và chạy bằng dòng lệnh</summary>

Sau khi chạy demo lần đầu, mở Terminal khác tại thư mục dự án. Cài thêm các thư viện cho biểu đồ và kiểm tra bài viết rồi chạy kiểm thử.

```sh
.venv/bin/python -m pip install -r evaluation/cp_sat/requirements.txt beautifulsoup4==4.15.0
.venv/bin/python -B -m unittest discover
npm test --prefix frontend
```

Kiểm thử giao diện trên dùng dữ liệu thời tiết đã lưu và gọi bộ giải thật. Hai bài kiểm tra bản lưu thực nghiệm sẽ tự bỏ qua nếu máy chưa có các lượt chạy gốc trong `outputs/`. Để thử từ biểu mẫu tới API với **dự báo mới**, giữ máy chủ demo đang chạy và dùng `npm run test:weather --prefix frontend`. Nếu đổi cổng, đặt cùng biến `PORT` cho lệnh kiểm thử.

- Phát triển giao diện với tải lại tự động bằng `npm run dev --prefix frontend` khi API đang ở cổng 8765.
- Kiểm tra lại nguồn bài viết bằng `.venv/bin/python -B -m demo.check_guides --report docs/KIEM_TRA_BAI_VIET.md`. Lệnh này truy cập các trang nguồn và cập nhật báo cáo.
- Chạy bộ lập lịch với [yêu cầu mẫu](data/request-example.json) bằng lệnh bên dưới. Lệnh dùng dữ liệu đã lưu, không gọi dự báo như giao diện web.

```sh
.venv/bin/python -B -m travel_planner --snapshot latest --request data/request-example.json
```

</details>
