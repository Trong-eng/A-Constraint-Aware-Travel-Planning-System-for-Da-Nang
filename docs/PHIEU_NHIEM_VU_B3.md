# PHIẾU BÁO CÁO CÔNG VIỆC

## Công việc đã hoàn thành

1. **Tìm hiểu độ phức tạp và phương pháp giải bài toán lập lịch du lịch.**

   Phân biệt dạng tối ưu và dạng quyết định của bài toán:

   - **Dạng tối ưu:** khi người dùng không đặt ngưỡng chất lượng cụ thể mà yêu cầu lịch phù hợp nhất, hệ thống tìm lịch có giá trị hàm mục tiêu tốt nhất trong các ràng buộc về ngân sách, giờ mở cửa, thời lượng và hạn quay về. Dạng tối ưu tổng quát được nghiên cứu theo tính **NP-hard**.

     Ví dụ người dùng nhập: “Tôi có một ngày ở Đà Nẵng, ngân sách 500.000 đồng, thích biển và văn hoá. Hãy chọn lịch trình phù hợp nhất cho tôi.”

     Hệ thống cần tìm lịch tốt nhất theo sở thích và các giới hạn được cung cấp.

   - **Dạng quyết định:** khi yêu cầu là kiểm tra có tồn tại lịch đáp ứng các ngưỡng đã đặt hay không, bài toán cần trả lời **có hoặc không**. Đây là dạng tổng quát cần xem xét tính **NP-complete**.

     Ví dụ người dùng nhập: “Trong một ngày với 500.000 đồng, tôi có thể ghé ít nhất 4 điểm và đi đường tổng cộng không quá 1 giờ không?”

     Hệ thống kiểm tra có tồn tại lịch đáp ứng đủ yêu cầu hay không; nếu có thì đưa ra một lịch minh chứng.

   **CP-SAT hỗ trợ mô hình hóa và giải cả hai dạng:** tìm nghiệm tối ưu hoặc tìm nghiệm thỏa các yêu cầu đã đặt.

   Việc thêm điều kiện không tự động chuyển bài toán từ NP-hard sang NP-complete. Nếu thêm giới hạn di chuyển nhưng vẫn yêu cầu tìm lịch tốt nhất, đó vẫn là bài toán tối ưu có thêm ràng buộc. Code hiện tại thuộc trường hợp này khi sử dụng `max_travel_minutes`.

2. **Xây dựng bộ kiểm chứng tính hợp lệ của lịch trình.**

   Sau khi solver xuất lịch, validator tính lại từ dữ liệu đầu vào để kiểm tra các ràng buộc về giờ mở cửa, thời lượng tham quan, ngân sách, tổng thời gian di chuyển và hạn quay về. Bước này xác nhận lịch có thỏa các điều kiện đã khai báo hay không; chưa xác nhận lịch tối ưu.

3. **Xây dựng bộ kiểm chứng độc lập tính tối ưu trên các bài toán nhỏ.**

   Thiết kế **12 bài kiểm tra giả lập, mỗi bài có 3 địa điểm**, kèm đáp án tính tay và lập luận vì sao đáp án đó tối ưu. Các bài bao phủ ngân sách vừa đủ, thiếu một đơn vị hoặc bằng 0; quay về đúng hạn hoặc vượt hạn; chờ mở cửa và không kịp giờ đóng cửa; giới hạn di chuyển gồm cả chiều về; thời gian đi/về bất đối xứng; tuyến đồng hạng; và trường hợp tiện ích cao hơn nhưng phải di chuyển nhiều hơn.

   Với mỗi bài, bộ vét cạn độc lập xét **đủ 16 tuyến**, gồm lịch rỗng và mọi cách chọn, sắp thứ tự các điểm. Bộ vét cạn tự tính tính khả thi và giá trị hàm mục tiêu để tìm đáp án tối ưu; không gọi CP-SAT hoặc dùng lại validator để lọc tuyến. Đáp án vét cạn được đối chiếu với đáp án tính tay trước khi dùng làm chuẩn.

   Lịch CP-SAT được kiểm tra hợp lệ và **tính lại giá trị hàm mục tiêu từ tuyến thực tế**, rồi so với đáp án vét cạn. Hai lịch không cần giống tuyến hoặc thứ tự ghé: nếu đều hợp lệ và cùng đạt giá trị mục tiêu tốt nhất thì cùng tối ưu.

   **Kết quả chạy ngày 11-11-2026: 12/12 bài khớp giữa tính tay, vét cạn và CP-SAT**, gồm 10 lịch có điểm ghé và 2 lịch rỗng tối ưu. Tổng cộng 192 tuyến được xét. Kết quả xác nhận trên bộ bài đã kiểm tra, chưa phải kết luận cho mọi đầu vào hoặc khả năng thực hiện ngoài đời.

   Xem [bộ 12 bài và hướng dẫn kiểm chứng](../evaluation/README.md#kiểm-chứng-tối-ưu-độc-lập-trên-12-bài-tính-tay) và [đáp án tính tay từng bài](../evaluation/fixtures/hand_expected.json). Báo cáo gốc của buổi 3 từng được lưu tại `verification/results/report.md`.

## Công việc dự kiến


1. **Chuẩn bị dữ liệu thực tế cho Đà Nẵng:** bổ sung nhiều địa điểm, thông tin giờ mở cửa, giá vé, thời lượng tham quan và thời gian di chuyển. Phân tích việc bổ sung dữ liệu ảnh hưởng thế nào đến các tham số, biến quyết định và hàm mục tiêu của bộ lập lịch.

2. **Mở rộng bộ lập lịch từ một ngày lên nhiều ngày:** phân bổ địa điểm và thời gian tham quan cho từng ngày. Phân tích những thay đổi cần có ở biến quyết định, ràng buộc và hàm mục tiêu khi tối ưu lịch trình cho toàn bộ chuyến đi.

tìm hiểu trong cái tool cp sat nay có các method nào vì các chặng method nó khác nhau, để có thể sau này tinh chỉnh được.
ngoài ra tìm hiểu phương pháp đánh giá hàm mục tiêu, method tối ưu thông độ coverage, thời gian hội tụ hay gì gì ấy
mình đã xđịnh được bài toán mình là np hard thì có những method nào để giải để tìm nghiệm tối ưu, ngay trong tool or tool có nhiều method mà thì mình tinh chỉnh sao cho phù hợp với bài toán của mình để kiểu tính nhanh hơn, chuẩn hơn hay gì đấy.
