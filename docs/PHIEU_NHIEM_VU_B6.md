# PHIẾU BÁO CÁO CÔNG VIỆC – BUỔI 6

## Công việc đã hoàn thành

1. **Bổ sung dữ liệu và sửa bộ lập lịch để xét thêm 16 địa điểm.** Tổng số địa điểm dùng để lập lịch hiện là **100**. Trong bộ 300 ca kiểm thử, mỗi chuyến đi đều **xuất phát từ Ga Đà Nẵng và quay về Ga Đà Nẵng**. Bản demo cho khách tự chọn điểm đi và về. Để đưa thêm 16 điểm vào danh sách lựa chọn, em sửa cách chuẩn bị dữ liệu, ràng buộc của CP-SAT và cách kiểm tra lịch cho ba trường hợp sau.

   - **7 địa điểm mở cửa theo nhiều khung giờ.** Em sửa bước chuẩn bị dữ liệu để mỗi địa điểm có thể lưu danh sách các khung mở cửa trong trường `windows`. Khi xếp lịch, CP-SAT chọn một khung mà khách có thể hoàn thành toàn bộ lượt tham quan. Ví dụ, khách đến Nhà Trưng bày Hoàng Sa lúc 11:10 và muốn ở lại 45 phút. Vì ca sáng đóng lúc 11:30, bộ lập lịch xếp lượt ghé sang ca chiều từ 13:30 đến 14:15. [Mã đọc các khung mở cửa](../data_pipeline/catalog/visit.py#L65) · [Ràng buộc chọn khung tham quan](../travel_planner/solver.py#L137)
   - **6 địa điểm có suất diễn cố định.** Em bổ sung kiểu `fixed_start` và sửa bước tạo đầu vào để giữ nguyên giờ bắt đầu, giờ kết thúc của từng suất. Bộ lập lịch chỉ chọn suất mà khách đến kịp và dùng giờ kết thúc thực tế của suất để tính chặng tiếp theo. Ví dụ, nếu khách đến Dolphinarium lúc 10:01 thì suất 10:00 đã bắt đầu. Suất sớm nhất còn kịp là 15:00–15:45, kể cả khi khách chọn thời lượng tham quan thông thường là 90 phút. [Mã chuẩn bị đầu vào cho suất diễn](../travel_planner/solver_input.py#L40) · [Mã xác định suất khách đến kịp](../travel_planner/models.py#L163)
   - **3 địa điểm dùng chung vé Thủy Sơn.** Em gán cùng mã nhóm vé `ticket_group` cho Chùa Tam Thai, Chùa Linh Ứng Non Nước, Động Huyền Không và Danh thắng Ngũ Hành Sơn. Em sửa ràng buộc ngân sách để CP-SAT tính một vé khi lịch chọn bất kỳ điểm nào trong nhóm. Khi xuất lịch, điểm đầu tiên ghi 40.000 đồng, các điểm cùng nhóm ghé sau ghi 0 đồng. Em đã kiểm tra trường hợp ghé đủ bốn điểm với tổng tiền vé đúng 40.000 đồng. [Mã xác định nhóm vé](../data_pipeline/catalog/visit.py#L95) · [Ràng buộc ngân sách theo nhóm vé](../travel_planner/solver.py#L162)

   Em cập nhật bộ kiểm tra lịch để đối chiếu lại khung giờ, thời lượng suất diễn và tiền vé ở từng điểm dừng. Khi chạy thử riêng từng địa điểm bổ sung với thời gian đi và về theo OSRM, cả **16/16 địa điểm** đều có lịch ghé hợp lệ trong yêu cầu kiểm thử. [Mã kiểm tra lịch](../travel_planner/validator.py#L6) · [Danh sách 16 địa điểm và kết quả kiểm tra](LAP_LICH_16_DIA_DIEM.md)

2. **Xây dựng bộ 300 ca kiểm thử để đánh giá bộ lập lịch.** Mỗi ca là một đề bài có **yêu cầu của khách (`request`) cố định** và **số địa điểm ứng viên (`n`) được định trước**. Yêu cầu của khách gồm giờ xuất phát, hạn về Ga Đà Nẵng, thời lượng tham quan, ngân sách vé, sở thích và giới hạn đi đường nếu có. Các ca có thể có yêu cầu khác nhau. Khi so sánh hai phương pháp trên cùng một mã ca, cả hai đều nhận đúng yêu cầu, danh sách địa điểm và ma trận thời gian di chuyển OSRM đã lưu.

   **Quy mô của mỗi ca.** Từ danh mục 100 địa điểm, em xác định trước số điểm sẽ đưa vào danh sách để bộ giải lựa chọn. Ga Đà Nẵng là nơi xuất phát và quay về, được tính riêng.

   | Nhóm | Số địa điểm ứng viên mỗi ca | Số ca kiểm thử |
   |---|---:|---:|
   | Small | 5–10 | 100 |
   | Medium | 11–30 | 100 |
   | Large | 31–100 | 100 |

   **Cách chọn địa điểm từ danh mục 100 điểm.** Sau khi ấn định `n`, em lấy ngẫu nhiên `n` địa điểm khác nhau. Để kiểm tra ảnh hưởng của sở thích khách hàng, em tạo **ba trường hợp phân bố điểm thưởng**. Cả ba dùng chung một công thức: mỗi điểm được ghé mang lại **1 điểm cơ bản, cộng 1 điểm cho mỗi thẻ địa điểm trùng với sở thích của khách**.

   | Trường hợp | Sở thích trong `request` | Cách chọn ứng viên và mục đích kiểm thử |
   |---|---|---|
   | `uniform` – các điểm đồng hạng | `interests: []` | Giữ nguyên mẫu ngẫu nhiên. Mọi địa điểm đều được 1 điểm, nên tối đa hóa tổng thưởng đồng nghĩa với tìm cách ghé được nhiều nơi nhất trong thời gian và ngân sách cho phép. |
   | `common` – nhiều điểm phù hợp sở thích | `interests: ["culture"]` | Chọn mẫu sao cho ít nhất một phần ba số ứng viên có thẻ `culture` và có ít nhất một ứng viên không mang thẻ này. Với 8 ứng viên, có từ **3 đến 7 điểm** được 2 điểm thưởng. Ca này kiểm tra cách bộ giải lựa chọn và sắp xếp lịch khi khách có nhiều nơi phù hợp sở thích. |
   | `rare` – ít điểm phù hợp sở thích | `interests: ["wellness"]` | Chọn mẫu sao cho có ít nhất một và tối đa một phần năm số ứng viên mang thẻ `wellness`, làm tròn xuống. Với 8 ứng viên, chỉ **1 điểm** được 2 điểm thưởng, 7 điểm còn lại được 1 điểm. Bộ giải phải cân nhắc liệu ghé điểm được thưởng thêm có đáng với thời gian và chi phí để đến đó hay không. |

   Với `common` và `rare`, nếu mẫu ngẫu nhiên ban đầu đã đạt tỷ lệ yêu cầu, em giữ nguyên mẫu. Nếu tỷ lệ chưa đạt, chương trình lấy ngẫu nhiên từ hai nhóm **có thẻ** và **không có thẻ** để đủ `n` điểm. Bước này giúp ca kiểm thử thực sự thể hiện sở thích của khách. Chẳng hạn, nếu khách thích `wellness` nhưng cả 8 ứng viên đều không có thẻ đó, cả 8 nơi vẫn đồng điểm và bộ giải sẽ gặp tình huống giống `uniform`. [Mã chọn địa điểm và tính phân bố điểm thưởng](../evaluation/b5_scenarios.py)

   **Các ràng buộc trong yêu cầu của khách.** Trong mỗi nhóm Small, Medium và Large, em tạo 25 ca cho từng kịch bản dưới đây. Mỗi kịch bản đều có đủ ba trường hợp `uniform`, `common` và `rare`.

   | Kịch bản | Giờ xuất phát – hạn về ga | Thời lượng ghé mỗi điểm thường | Ngân sách vé | Giới hạn đi đường | Khung giờ tại điểm |
   |---|---|---:|---:|---:|---|
   | Lịch thoáng | 08:00–18:00 | 30 phút | 700.000 đ | Không đặt | Giữ giờ mở cửa gốc |
   | Chặt về giờ ghé | 08:00–14:00 | 45 phút | 300.000 đ | Không đặt | Thu hẹp còn 75 phút tại một nửa số điểm đủ điều kiện |
   | Chặt về tiền vé và đi đường | 08:00–17:00 | 45 phút | 100.000 đ | 60 phút | Giữ giờ mở cửa gốc |
   | Nhiều ràng buộc kết hợp | 14:00–20:00 | 60 phút | 150.000 đ | 90 phút | Thu hẹp còn 90 phút tại một nửa số điểm đủ điều kiện |

   Các khung giờ thu hẹp là giả định kiểm thử và đều nằm trong một ca mở cửa thực tế. Các suất diễn giữ nguyên giờ công bố.

   **Ví dụ thực tế với ca `B5-small-052`.** Em ấn định **8 ứng viên** nên ca này thuộc nhóm Small. Khách yêu cầu xuất phát lúc **14:00**, về ga trước hoặc đúng **20:00**, ngân sách vé **150.000 đồng**, tham quan **60 phút ở mỗi điểm thường** và đi đường tổng cộng tối đa **90 phút**. Khách không chọn sở thích (`interests: []`), nên ca thuộc trường hợp `uniform`: chương trình lấy ngẫu nhiên 8 điểm từ danh mục 100 điểm và mỗi điểm đều có mức thưởng bằng 1. Từ 8 lựa chọn đó, CP-SAT xếp được lịch ghé **3 điểm** theo thứ tự **Bảo tàng Đà Nẵng → Chùa Quán Thế Âm → Biển Non Nước**, rồi về Ga Đà Nẵng lúc **17:56**. Như vậy, **8** là số điểm em định trước trong đầu vào, còn **3** là số điểm bộ giải chọn ghé theo yêu cầu của khách. [Lịch thực tế của ca B5-small-052](examples/B5-small-052.json)

   Em lưu từng ca với các trường `request` (yêu cầu cố định), `n` (số ứng viên), `reward_mode` (trường hợp phân bố điểm thưởng) và `places` (danh sách địa điểm cụ thể) để có thể tra cứu và chạy lại. Bộ đề đầy đủ được tạo tại `outputs/b5-v1/corpus.json` khi chạy lệnh sinh dữ liệu. [Bảng tra cứu theo mã ca](../evaluation/fixtures/b5-v1-manifest.json) · [Mã sinh bộ 300 ca](../evaluation/b5_cases.py) · [Hướng dẫn tái tạo bộ ca](../evaluation/README.md#bộ-300-ca-b5)

3. **Kiểm tra tính khả thi và cố định bộ ca để so sánh các phương pháp.** Với từng ca, em dựng một lịch từ ga đến một địa điểm rồi quay về ga, sau đó kiểm tra thời gian đi đường, giờ ghé, thời lượng tham quan, tiền vé và hạn quay về. **Cả 300 ca đều có ít nhất một lịch hợp lệ.** Nhờ vậy, khi bộ giải hết thời gian mà chưa tìm được lịch, em vẫn biết ca đó có lời giải.

   Trước khi chạy baseline, em cố định **240 ca để tinh chỉnh** và **60 ca để đánh giá cuối**. Trong mỗi tổ hợp nhóm và kịch bản, 20 ca dùng để tinh chỉnh và 5 ca dùng để đánh giá cuối. Hai lần sinh dữ liệu độc lập cho cùng mã SHA-256, giúp kiểm tra rằng các phương pháp sau được chạy trên cùng bộ đầu vào. [Mã kiểm tra bộ ca và lịch minh chứng](../evaluation/b5_validation.py)

4. **Chạy CP-SAT baseline trên toàn bộ 300 ca.** Em chạy thử 12 ca đại diện để kiểm tra quy trình, sau đó chạy mới cả 300 ca với một worker, seed 0 và giới hạn giải 10 giây mỗi ca. Bộ giải tìm được **240/300 lịch hợp lệ (80%)**. Trong đó, 177 ca được chứng minh tối ưu (`OPTIMAL`) và 63 ca có lịch hợp lệ nhưng chưa chứng minh được tối ưu (`FEASIBLE`). Ở 60 ca còn lại, bộ giải hết thời gian mà chưa tìm được lịch (`UNKNOWN`). Cả 240 lịch tìm được đều qua kiểm tra với **0 vi phạm ràng buộc**.

   | Nhóm | Tìm được lịch hợp lệ | Chứng minh tối ưu | Thời gian giải trung vị | P95 toàn trình |
   |---|---:|---:|---:|---:|
   | Small | 100/100 | 100/100 | 0,006 giây | 0,019 giây |
   | Medium | 89/100 | 71/100 | 0,204 giây | 10,011 giây |
   | Large | 51/100 | 6/100 | 10,002 giây | 10,108 giây |
   | **Toàn bộ** | **240/300** | **177/300** | **0,204 giây** | **10,089 giây** |

   Với cùng giới hạn 10 giây, CP-SAT chứng minh tối ưu cho toàn bộ nhóm Small. Nhóm Large chiếm 49 trong 60 ca chưa tìm được lịch. Trên riêng tập đánh giá cuối, baseline tìm được **48/60 lịch hợp lệ** và chứng minh tối ưu **36/60 ca**. [Kết quả từng lượt chạy](../evaluation/results/b5-v1-baseline/trials.csv)

5. **Hoàn thiện công cụ tính 8 metrics và vẽ 4 biểu đồ.** Em viết chương trình đọc kết quả đã lưu và tính các chỉ số theo ba nhóm.

   | Evaluation Group | Metrics |
   |---|---|
   | **Correctness Evaluation** | Feasibility Rate, Constraint Violations |
   | **Solution Quality Evaluation** | Objective Value, Optimality Gap, Optimality Rate |
   | **Performance Evaluation** | Solving Time, P95 Latency, Scalability |

   Chương trình xuất bảng kết quả từng ca, bảng tổng hợp và bốn biểu đồ thể hiện tỷ lệ tìm được lịch và các loại vi phạm, phân bố điểm thưởng và thời gian đi đường, khoảng cách tới cận trên và tỷ lệ chứng minh tối ưu, thời gian xử lý theo số địa điểm. Em đã đối chiếu đủ 300 dòng kết quả với bản ghi gốc. Khi tạo lại báo cáo, các bảng và biểu đồ cho kết quả giống lần đầu. Khi chốt báo cáo baseline, cả **152 bài kiểm thử** đều đạt. [Mã tạo báo cáo](../evaluation/b5_report.py) · [Báo cáo 8 metrics và 4 biểu đồ](../evaluation/results/b5-v1-baseline/report.md)

6. **Bổ sung điều kiện tránh mưa vào bản demo.** Em đã phân loại đủ **100/100 địa điểm** theo phần không gian khách sử dụng khi tham quan. Ga Đà Nẵng chỉ là điểm hẹn nên không tính vào 100 điểm này.

   | Loại địa điểm | Số điểm | Ví dụ | Khi xác suất mưa trên 50% |
   |---|---:|---|---|
   | Trong nhà (`indoor`) | 22 | Chợ Hàn, Bảo tàng Mỹ thuật Đà Nẵng | Vẫn có thể ghé |
   | Ngoài trời (`outdoor`) | 46 | Biển Mỹ Khê, Cầu Rồng | Bỏ khung giờ mưa |
   | Kết hợp (`mixed`) | 32 | Chợ Cồn, Ngũ Hành Sơn | Xử lý như ngoài trời |

   **Cách lập lịch.** Khi khách gửi biểu mẫu, hàm `get_weather` lấy xác suất mưa từng giờ từ [Open-Meteo](https://open-meteo.com/en/docs) theo ngày và tọa độ từng địa điểm. Em quy đổi giờ về Việt Nam. Chẳng hạn, giá trị mà nguồn ghi lúc 15:00 áp dụng cho khoảng 14:00–15:00. Dự báo có thể giống nhau ở các điểm gần nhau vì nguồn dùng ô lưới thời tiết.

   **Quy tắc bắt buộc.** Với 78 điểm ngoài trời và kết hợp, chỉ cần một phút tham quan trùng giờ có xác suất mưa **trên 50%** thì giờ bắt đầu đó không hợp lệ. Mức **đúng 50% vẫn được phép**. Em giữ các khoảng còn đủ dài trong giờ mở cửa và bỏ trọn suất diễn ngoài trời nếu suất đó trùng giờ mưa. Thời gian đi đường và chờ không tính vào lượt ghé. Greedy và CP-SAT dùng cùng các khoảng đã lọc. Sau khi giải, em kiểm tra lại lịch với giờ mở cửa gốc và dự báo từng giờ. Thiếu dữ liệu thì ứng dụng báo lỗi để khách thử lại.

   [Phân loại và lý do cho 100 điểm](../demo/environments.json) · [Lấy dự báo](../demo/forecast.py) · [Lọc giờ và kiểm tra lịch](../travel_planner/weather.py) · [Ghép với CP-SAT](../demo/planning.py)

7. **Đối chiếu CP-SAT gốc, CP-SAT có gợi ý Greedy và Greedy chạy riêng trên 300 ca.** Em dùng lại kết quả baseline ngày 11/12 và chạy thêm hai phương pháp ngày 16/12. Hai lượt CP-SAT dùng cùng mã nguồn, thứ tự ca, seed 0, một luồng và giới hạn giải 10 giây. Cả ba dùng bộ đề B5 đã khóa, cùng xuất phát từ Ga Đà Nẵng và không xét thời tiết.

   | Phương pháp | Có lịch hợp lệ | Lỗi ràng buộc | Chứng minh tối ưu | P95 toàn trình |
   | --- | ---: | ---: | ---: | ---: |
   | CP-SAT gốc | 240/300 | 0 trên 240 lịch | 177/300 | 10,0891 giây |
   | CP-SAT + Greedy Hint | 300/300 | 0 trên 300 lịch | 178/300 | 10,1577 giây |
   | Greedy chạy riêng | 300/300 | 0 trên 300 lịch | Không có cơ chế chứng minh | 0,0593 giây |

   **Kết quả nổi bật là thêm 60 lịch hợp lệ**, gồm 11 ca Medium và 49 ca Large. Trên 240 ca cả hai cấu hình CP-SAT cùng có lịch, bản có gợi ý đạt điểm Z cao hơn ở 30 ca, bằng ở 201 ca và thấp hơn ở 9 ca. Khi chỉ xét 60 ca đánh giá cuối, số lịch hợp lệ tăng từ 48 lên 60, còn số ca chứng minh tối ưu giảm từ 36 xuống 35.

   Greedy chạy riêng cho đúng tuyến gợi ý ở cả 300 ca. Sau khi nhận gợi ý, CP-SAT cải thiện điểm Z ở 149 ca và giữ nguyên điểm ở 151 ca. Greedy tạo lịch nhanh nhưng không tính được cận trên hay tự chứng minh tối ưu. [Báo cáo đủ 8 chỉ số và hai biểu đồ](../evaluation/results/b5-v1-comparison/report.md) · [Đối chiếu theo mã ca](../evaluation/results/b5-v1-comparison/paired.csv)

## Kiểm thử với dự báo thật

Em chạy biểu mẫu React trong môi trường kiểm thử jsdom, gửi yêu cầu qua HTTP đến FastAPI, lấy dự báo thật từ Open-Meteo rồi kiểm tra lịch CP-SAT và các khung mưa hiển thị trên giao diện. Bốn lượt cùng xuất phát từ Ga Đà Nẵng lúc **08:00**, về trước hoặc đúng **11:30**, ghé mỗi điểm **45 phút**, ngân sách **500.000 đồng**, tối đa **60 phút** đi đường, thích biển, ngoài trời và thiên nhiên.

| Ngày đi | Đủ giờ ghé trước khi xét mưa | Bị loại do mưa | Còn lại | Lịch tìm được |
|---|---:|---:|---:|---|
| 17/12/2026 | 72 | 0 | 72 | 4 điểm ngoài trời, có Biển Mỹ Khê |
| 20/12/2026 | 71 | 58 | 13 | 4 điểm trong nhà, có Chợ Hàn |
| 21/12/2026 | 68 | 55 | 13 | 4 điểm trong nhà, có Bảo tàng Mỹ thuật |
| 22/12/2026 | 71 | 48 | 23 | 2 điểm trong nhà và Suối Lương ngoài trời |

**Cách đọc bảng.** Cột đầu tiên sau ngày chỉ đếm những nơi đủ giờ để ghé trọn lượt trong khoảng khách chọn, chưa xét thời tiết, di chuyển và chi phí. Một nơi mất vài khung giờ vì mưa nhưng vẫn còn giờ phù hợp thì vẫn được giữ. Ví dụ, ngày 17/12 có 21 điểm bị thu hẹp giờ nhưng không điểm nào mất hết giờ ghé. Cả bốn lịch đều hợp lệ. Với ngày 17/12, bộ giải chưa chứng minh được tối ưu trong 10 giây. Ba lịch còn lại đã được chứng minh tối ưu.

**Thử đúng ngưỡng 50%.** Em đổi khung đi thành **13:45–15:20 ngày 21/12/2026**, giữ các điều kiện còn lại và thay thời lượng ghé. Tại Biển Phạm Văn Đồng, dự báo lần lượt là 52% từ 13:00, 50% từ 14:00 và 51% từ 15:00.

| Thời lượng | Kết quả | Giải thích |
|---|---|---|
| 60 phút | Ghé Biển Phạm Văn Đồng từ 14:00 đến 15:00 | Kết thúc đúng lúc khung 51% bắt đầu. |
| 61 phút | Ghé Bảo tàng Mỹ thuật từ 13:48 đến 14:49 | Bãi biển chỉ còn 60 phút phù hợp. Chợ Cồn thuộc nhóm kết hợp cũng bị loại. Bảo tàng ở trong nhà nên vẫn ghé được. |

Em còn kiểm tra suất Bài chòi ngoài trời ở Hội An lúc 19:00–21:30 ngày 20/12. Cả suất bị loại vì ba giờ liên quan có xác suất mưa lần lượt là 84%, 85% và 86%.

Các số trên là dự báo lấy lúc **16:05 ngày 16/12/2026** theo giờ Việt Nam. Dự báo có thể thay đổi khi chạy lại. [Kết quả chi tiết của các ca kiểm tra ngưỡng và suất diễn](examples/b6-weather.json) · [Kiểm thử giao diện với máy chủ thật](../frontend/tests/weather-live.tsx). Sau khi bổ sung thời tiết, cả **177 bài kiểm thử Python** đều đạt. Phần thời tiết áp dụng cho bản demo. Bộ 300 ca baseline vẫn dùng dữ liệu đã chốt để giữ nguyên điều kiện so sánh.

## Demo buổi 6

1. **Nhập yêu cầu bằng biểu mẫu và chọn điểm xuất phát.** Khách chọn Ga Đà Nẵng hoặc một trong 100 địa điểm tham quan làm nơi hẹn và quay về, nhập ngày, giờ đi và về, ngân sách vé, thời lượng ghé, giới hạn đi đường và sở thích. Hệ thống gửi trực tiếp yêu cầu này cho bộ lập lịch. Điểm hẹn không tính tiền vé hay điểm thưởng. Ngày mặc định là ngày mai theo giờ Việt Nam. Với ngày mẫu 05/12/2026, trước khi lọc theo giờ và mưa có 100 điểm tham quan khi đi từ ga và 99 điểm khi đi từ một điểm du lịch.
2. **Xem lịch trên bản đồ và lập lại khi yêu cầu thay đổi.** Giao diện hiển thị từng chặng, giờ đến, thời gian chờ, thời gian tham quan, tiền vé và giờ quay về. Khách có thể sửa yêu cầu và so sánh hai lịch. Mục **CP-SAT** cho xem dữ liệu đầu vào, kết quả và trạng thái kiểm tra.
3. **Tìm hiểu địa điểm.** Khách bấm một ghim trên bản đồ hoặc chọn **Giới thiệu** trong danh sách địa điểm hay lịch trình. Mỗi điểm có mô tả ngắn về trải nghiệm tại chỗ. Nút **Đọc bài giới thiệu** mở bài viết trong tab mới để khách giữ nguyên lịch đang xem. [Kết quả kiểm tra 100 đường dẫn](KIEM_TRA_BAI_VIET.md).
4. **Giải thích tác động của mưa.** Mở **Xác suất mưa theo giờ** để xem các địa điểm bị giới hạn hoặc bị loại. Bấm một tên để xem các giờ mưa trên bản đồ. Dưới mỗi điểm trong lịch, mở **Mưa · Cao nhất** để kiểm tra tất cả khoảng giờ mà lượt ghé đi qua.

Khi trình chiếu, em chọn **Cầu Rồng** và mẫu **Hai giờ buổi sáng**. Sau đó em đổi điểm xuất phát sang **Chợ Hàn**, hạ ngân sách vé xuống **0 đồng** và yêu cầu quay về trước hoặc đúng **09:30**. Em dùng bảng so sánh để chỉ ra các thay đổi về điểm ghé, chi phí và thời gian đi đường.

Bản demo dùng lịch gợi ý Greedy để khởi tạo CP-SAT như cấu hình ở mục 7. Khi chạy demo, khách còn được chọn điểm xuất phát và hệ thống lọc giờ tham quan theo thời tiết. [Hướng dẫn chạy demo](../README.md#chạy-demo) · [Giao diện](../frontend/src/main.tsx) · [Kết nối bộ giải](../demo/planning.py)
