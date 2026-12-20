# Objective có ý nghĩa với người dùng đến mức nào?

**Có bằng chứng rằng sở thích và cách sử dụng thời gian là những yếu tố cần quan tâm khi tạo lịch trình. Chưa có bằng chứng trong ba nguồn đã kiểm tra xác nhận công thức cụ thể của repo hoặc các hệ số của nó.** Objective hiện là một đại lượng đại diện có giả định rõ ràng, chưa phải thang đo hài lòng đã được xác thực.

## 1. Chính xác ta đang giả định điều gì?

```text
u_i = 1 + |interests ∩ tags_i|
U   = Σ u_i x_i
T   = tổng phút di chuyển, kể cả quay về
H   = số phút từ lúc xuất phát đến hạn quay về
Z   = H × U − T       → tối đa hóa
```

| Thành phần | Giả định về người dùng | Mức bằng chứng hiện có |
| --- | --- | --- |
| Khớp sở thích làm tăng điểm | Điểm phù hợp sở thích có giá trị với khách | Có cơ sở ở mức ý tưởng cá nhân hóa; nghiên cứu không xác nhận phép đếm tag của repo |
| Điểm nền `1` cho mọi lần ghé | Ngay cả điểm không khớp cũng có ích | Chưa xác lập; nhiều điểm hơn không tự chứng minh trải nghiệm tốt hơn |
| Mỗi tag khớp cộng `1` | Các sở thích quan trọng như nhau | Chưa xác lập trọng số bằng nhau |
| Cộng điểm giữa các POI | Giá trị độc lập, không giảm khi lặp trải nghiệm | Chưa xác lập tính cộng tuyến tính |
| `W = H` | Tăng một điểm U đáng ưu tiên hơn mọi tiết kiệm T khả thi | Chỉ được chứng minh về số học; chưa xác nhận đây là sở thích của khách |
| Trừ T | Khi U bằng nhau, ít di chuyển hơn tốt hơn | Cần kiểm chứng trong bối cảnh cụ thể; đi bộ tham quan có thể cũng là trải nghiệm |
| Thời lượng ghé cố định; chờ và vé chỉ vào ràng buộc | Những khác biệt này không có điểm riêng | Có nguy cơ bỏ sót nhịp độ và chi phí mà khách quan tâm |

Mỗi lượt ghé cần ít nhất một phút nên mọi lịch có điểm ghé đều thỏa `T ≤ H − 1`. Lịch rỗng có `T = 0`. Do đó trọng số `H` bảo đảm ưu tiên tổng điểm nguyên `U`. Thời gian lái xe chỉ phân hạng khi hai lịch bằng điểm. Đây là lựa chọn thiết kế của dự án. Việc khách du lịch có cùng thứ tự ưu tiên hay không vẫn cần kiểm chứng.

## 2. Ba nguồn thực sự cho thấy gì?

**García, Linaza & Arbelaitz (2012), ENTER, tr. 284–295.** Thử nghiệm hệ thống ở San Sebastián với **20 người**: **16/20** thấy POI hợp sở thích, **14/20** thấy lịch đủ hài lòng. Người tham gia được chỉnh lịch trước khi trả lời. Mẫu nhỏ, nhiều người quen thành phố, không nhóm đối chứng; kết quả đánh giá cả hệ thống. Đây là cơ sở đo sở thích/hài lòng, không xác nhận riêng hàm điểm. Vị trí: §4.2–4.5, PDF trang 7–8. [Bản toàn văn từ cơ quan tác giả](https://www.vicomtech.org/upload/download/publicaciones/20120124_AnderGarcia_Evaluation_incollection_20.pdf).

**Erbil & Wörndl (2022), ENTER, tr. 187–199.** **53 người** chấm lịch theo persona; không phải chuyến đi thực địa. Table 3: mức phù hợp phong cách của TLVD **4,20/5**, baseline PBTL **3,78/5**, kiểm định tổng thể **p=0,03**. Hài lòng tổng thể: **4,09** và **3,91**, nhưng **p=0,115**, chưa có khác biệt có ý nghĩa ở ngưỡng 0,05. Không gọi p tổng thể là p của riêng cặp này. Khảo sát **242 người** ở phần trước chỉ dùng xây hệ số cường độ. Vị trí: §5, Table 3, tr. 195–197. [Toàn văn nhà xuất bản](https://link.springer.com/chapter/10.1007/978-3-030-94751-4_17).

**Zheng (2015), JAABE 14(2), tr. 363–370.** Thực địa Banqiao với **20 người**, 10 mỗi nhóm. Nhóm có tuyến gợi ý đi qua trung bình **23,7** điểm, nhóm tự lập **17,4**; cả hai có **15 lượt nhận xét tích cực**. Một số người phàn nàn tuyến dài hơn thói quen đi bộ. Số lượt nhận xét không phải thang hài lòng và không chứng minh hai nhóm hài lòng ngang nhau. Kết quả cảnh báo việc dùng số điểm ghé làm đại diện duy nhất. Vị trí: §2.3, Table 1 và thảo luận tr. 369. [Toàn văn tạp chí](https://www.jstage.jst.go.jp/article/jaabe/14/2/14_363/_pdf).

Ba nghiên cứu không đánh giá CP-SAT của repo, không dùng cùng công thức và không xác thực người dùng mục tiêu ở Đà Nẵng. Các tỷ lệ trong bài của García cũng không phải “objective của mình đúng 70–80%”.

## 3. Câu hỏi cần kiểm chứng với người dùng

Hai giả thuyết cần kiểm chứng là **giá trị của điểm nền** và **mức sẵn lòng đánh đổi thời gian để tăng độ phù hợp**. Bằng chứng bên ngoài giúp đặt đúng câu hỏi; không thể dùng nó để tự điền hệ số cho khách Đà Nẵng.

Muốn bổ sung bằng chứng cho chính repo, cần phân biệt:

- **Ưu tiên trước chuyến đi:** người dùng mục tiêu chọn giữa các lịch khả thi, có mô tả POI, thời gian và giá; che U/Z, đảo thứ tự, cho phép hòa/không chọn. Kiểm soát các yếu tố khác nếu muốn kiểm tra riêng một giả định.
- **Khả năng dự đoán:** đối chiếu thứ hạng objective với lựa chọn trên dữ liệu giữ riêng khỏi hiệu chỉnh tham số. Báo số người và số cặp riêng; các câu trả lời của cùng người không độc lập. Xử lý hòa từ trước.
- **Trải nghiệm thực tế:** đo hài lòng, mệt mỏi, bỏ điểm và thay đổi lịch sau chuyến đi. Đồng thuận trên cặp lịch chỉ đo ưu tiên khai báo, chưa đo hài lòng thực địa.

Đây là đề xuất kiểm chứng tiếp theo, **chưa được thực hiện**. Không đặt một tỷ lệ đạt tùy ý rồi gọi đó là bằng chứng hợp lệ; cỡ mẫu, độ bất định và mức cải thiện có ý nghĩa cần xác định trước khi thử nghiệm chính thức.

## 4. Cách trình bày với mentor

> Em dùng điểm khớp sở thích và thời gian di chuyển làm các đại lượng đại diện. Nghiên cứu người dùng bên ngoài hỗ trợ việc xem xét sở thích và nhịp độ, nhưng chưa xác nhận công thức `1 + số tag khớp` hay ưu tiên tuyệt đối `W=H`. Các hệ số hiện là giả định thiết kế. Core hiện có validator kiểm tra tính hợp lệ của lịch; tính tối ưu cần được đối chiếu độc lập, còn thứ hạng lịch và trải nghiệm cần được kiểm chứng với người dùng mục tiêu.
