# PHIẾU BÁO CÁO CÔNG VIỆC – BUỔI 4

## Công việc đã hoàn thành

1. **Tìm hiểu cách CP-SAT suy luận và học từ xung đột.** Học thông qua ví dụ bài toán ba lô để minh họa cách bộ giải thử một quyết định, lan truyền ràng buộc, phát hiện mâu thuẫn, học mệnh đề mới và quay lui. Qua cùng ví dụ, giải thích cách thăm dò có thể loại một giá trị và cách thư giãn tuyến tính (LP Relaxation) tạo cận trên để loại một nhánh.
2. **Xác định ba cách tinh chỉnh bộ lập lịch du lịch một ngày.** Khi dựng `CpModel`, có thể lọc trước những chặng đi chắc chắn làm khách về trễ. Qua `add_hint`, có thể đưa cho bộ giải một lịch khả thi để tham khảo. Qua `CpSolver.parameters`, có thể điều chỉnh mức sử dụng LP Relaxation hoặc số worker tham gia tìm kiếm.
3. **So sánh từng thay đổi với cấu hình gốc trên cùng một yêu cầu.** Sử dụng ca T40-loose gồm 40 địa điểm giả lập, khung giờ 08:00–16:00 và ngân sách vé 220 đồng, với giá vé giả lập từ 6 đến 61 đồng. Các lượt dùng cùng dữ liệu, cách chấm điểm, một worker, seed 0 và thời hạn giải 2 giây.
4. **Ghi nhận tác dụng của từng cách tinh chỉnh.** Lọc cung giảm số chặng cần đưa vào mô hình từ 1.640 xuống 1.518. Thêm nghiệm gợi ý giúp có tuyến đầu tiên sớm hơn trong lượt đo, từ 0,136 xuống 0,116 giây, đã tính cả thời gian dựng gợi ý. Khi chuyển mức LP từ 1 xuống 0, điểm lịch tăng từ 11.429 lên 12.835 nhưng cận trên cũng tăng từ 14.828 lên 34.151. Cả bốn lượt đều tìm được lịch khả thi và chưa chứng minh được tối ưu trong 2 giây.

## Công việc dự kiến

1. Chuẩn bị dữ liệu thực tế cho nhiều địa điểm du lịch tại Đà Nẵng, gồm giá vé, giờ mở cửa, thời lượng tham quan và thời gian di chuyển giữa các điểm.
2. Chạy bộ lập lịch du lịch lịch 1 ngày với dữ liệu đã chuẩn bị để xem có khó khăn nào phát sinh, chẳng hạn mất nhiều thời gian mới tìm được lịch. Từ đó, thử các cách tinh chỉnh đã học và so sánh kết quả trước và sau.
