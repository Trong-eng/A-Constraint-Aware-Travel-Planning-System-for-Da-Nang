# Kết quả thực nghiệm CP-SAT — dữ liệu đã chạy và kết luận

> **Thực nghiệm ngày 15–16/11/2026.** Các kết luận ở đây áp dụng cho mô hình và tập thử nghiệm tại thời điểm đó. Tên tệp trong `experiments/cp_sat/` và các đường dẫn tương đối trong `results/` ghi lại vị trí cũ của dữ liệu, hình và nhật ký. Kho mã hiện tại chỉ lưu phần mô tả và số liệu trong bài. Xem [quy trình đánh giá hiện tại](../evaluation/README.md) và [kết quả trên 300 ca Đà Nẵng](../evaluation/results/b5-v1-comparison/report.md).

**Kết luận vào tháng 11/2026 là giữ cấu hình đang dùng khi đó** — 1 worker, seed 0, linearization mặc định 1, thời hạn mặc định 10 giây, không hint. Không sửa `planner.py`, `models.py`, `validator.py` hay oracle. `lin0` và `workers4` được giữ như tùy chọn trong công cụ nghiên cứu, không tự áp dụng cho người dùng.

Ứng viên một worker `lin0` cải thiện chất lượng ở cả hai seed của bài tuning khó, nhưng trên bài holdout khó chỉ thắng 2 seed và thua 1 seed, đồng thời cận trên yếu hơn nhiều. `workers4` cải thiện 3/3 seed của bài holdout khó với tài nguyên cao hơn, nhưng không tăng số bài được chứng minh tối ưu. Tập nhỏ và các đánh đổi này chưa đủ để đổi mặc định chung.

Đọc [tài liệu học](CP_SAT_HOC_VA_NGHIEN_CUU.md), rồi [hướng dẫn chạy](CP_SAT_HUONG_DAN_CHAY.md), sau đó dùng báo cáo này để kiểm các kết luận. Các bảng dưới đây là **số liệu thực tế**, không phải dự kiến.

## 1. Điều kiện chạy, phiên bản và dấu vết

- Python **3.12.5**, OR-Tools **9.15.6755**, Matplotlib **3.11.2**, macOS **26.6.2 arm64**; hệ điều hành báo **8 CPU logic**. Model CPU/RAM không thu thập được vì lệnh sysctl bị sandbox chặn; không suy đoán thông số. Không đo CPU-seconds, RAM đỉnh, nhiệt độ hoặc điện năng.
- Nhánh **studying**; giữ các thay đổi và file đã xóa có sẵn, không commit/push/reset/khôi phục. Mã mới chỉ nằm ở tài liệu và `experiments/`.
- Ngày bắt đầu đối chiếu nguồn/baseline: **15/11/2026**; hoàn thiện các loạt đo/kiểm tra: **16/11/2026**, giờ người dùng Asia/Ho_Chi_Minh. Timestamp UTC chính xác của từng run nằm trong manifest. Công việc có các khoảng tạm dừng giữa những lần tiếp tục; không giả định các loạt chạy diễn ra liên tục hoặc máy ở trạng thái nhiệt giống nhau.
- Baseline production: `num_search_workers=1`, seed 0, hạn 10 giây. Harness dùng cùng formulation và đổi **thời hạn/seed theo protocol** cho tất cả cấu hình đang so. `num_workers` được để 0 để fallback sang alias cũ ở các cấu hình một worker; `workers4` chỉ đặt `num_workers=4`.
- `relative_gap_limit=0`, `absolute_gap_limit=0.0001`, bằng defaults v9.15. Objective nguyên nên ngưỡng tuyệt đối dưới 1 vẫn loại được một nghiệm nguyên tốt hơn; không nới độ chính xác để tăng nhãn OPTIMAL. Xem [nguồn tham số v9.15](https://github.com/google/or-tools/blob/v9.15/ortools/sat/sat_parameters.proto).
- Tất cả trial trong một loạt chạy **tuần tự**, thứ tự trộn bằng seed 20261115; không chạy solver benchmark/test khác cùng lúc với tuning/holdout. Máy không được dành riêng ở cấp hệ điều hành. Multiworker có biến động do điều phối luồng dù giữ seed.
- Logging, solution callback và best-bound callback được bật như nhau ở mọi cấu hình. Do có overhead quan sát, thời gian harness không phải thời gian tuyệt đối của production chạy không callback.

`experiments/cp_sat/baseline/manifest.json` chứa code, dữ liệu, requirements, trạng thái Git ban đầu và hash báo cáo cũ; `experiments/cp_sat/baseline/working_tree_before.patch` ghi thay đổi core có sẵn. Mỗi run có `sources/`, `inputs.json`, `source_sha256`, `corpus_sha256`, tham số từng trial và `environment.txt`. Vì vậy thay formulation không làm mất khả năng chạy lại bản gốc.

Git HEAD lúc chụp: `fbd735f485f13a2ae5aba79c8dfffaec309bfe88`; SHA-256 planner: `51a15405bae44cb8ac1bac6411afd00dfbf37edebe9b2116ceceaea035dce9ea`. Các file trong manifest và báo cáo cũ đã được kiểm lại không đổi khi bàn giao.

## 2. Bộ bài, split và phạm vi thống kê

`experiments/cp_sat/corpus.json`, `experiments/cp_sat/generate.py`, `experiments/cp_sat/PROTOCOL.md`.

| Tập | Bài khác nhau | Mục đích | Dữ liệu/seed |
|---|---:|---|---|
| H01–H12 thủ công | 12, mỗi bài 3 POI | Tính đúng, 2 bài chỉ có lịch rỗng | Fixtures và đáp án tay nguyên bản |
| Small | 24, 3–6 POI | Đối chiếu mọi cấu hình với oracle | S01–S24, generator_seed 30001…30024 |
| Tuning | 6 | Chọn cấu hình; 10/20/40 × tight/loose | T10/T20/T40; base seed 10000+n, +500 nếu loose |
| Holdout | 6 | Đánh giá sau khóa lựa chọn | H10/H20/H40; base seed 20000+n, +500 nếu loose |

Tổng cộng 36 bài sinh khác nhau, cộng 12 bài thủ công. Tuning/holdout tách seed và ID trước khi xem kết quả; lặp seed solver không tạo thêm đầu vào độc lập. Ví dụ 18 lượt holdout mỗi cấu hình là **6 bài × 3 seed**, không phải 18 bài độc lập.

Bài tight có H=180, ngân sách 90, cap đi đường 75; loose có H=480, ngân sách 220, không cap riêng. Cửa sổ, vé, thời lượng và ma trận có hướng được sinh bằng RNG cố định. Vé 5…70 là **giá trị tổng hợp theo schema VND**, không phải giá du lịch thực tế. Generator cài tuyến P001,P002,P003: 45 phút tham quan +32 phút di chuyển, vé 30; witness qua validator. Có bất đối xứng và vi phạm tam giác chủ ý. Witness chỉ bảo đảm **tồn tại lịch**, không cho đáp án tối ưu. Nhóm bài chỉ rỗng được theo dõi riêng bằng H03/H10; mọi bài lớn ở đây biết có tour từ witness.

Pilot ở 1 giây đạt 5/6 OPTIMAL, còn T40-loose FEASIBLE. Vì đã có cả bài dễ lẫn bài chưa chứng minh được, giữ 10/20/40 và chọn **2 giây** cho tuning/holdout trước khi chọn ứng viên. Không tăng quy mô tới mức tạo tích Descartes quá lớn.

## 3. Những gì thực sự đã chạy

| Run / bằng chứng | Cấu hình/seed/hạn | Lượt | Kết quả |
|---|---|---:|---|
| `initial-hand/report.md` | Core gốc, seed 0, 10s | 12 | Tay=oracle=CP-SAT; 10 tour +2 rỗng, validator đạt |
| `learning-examples/summary.md` | H01/H06 baseline seed 0 10s | 2 | U/T/Z lần lượt 5/30/875 và 5/30/475 |
| `correctness-hand/rows.json` | 12 bài ×8 cấu hình, seed 0, 2s | 96 | 96 tối ưu khớp oracle, validator đạt; 16 lượt rỗng |
| `correctness-small/rows.json` | 24 bài ×8 cấu hình, seed 0, 2s | 192 | 192 tối ưu khớp oracle, validator đạt |
| `pilot/summary.md` | Baseline ×6 bài tuning, seed 0, 1s | 6 | 5 OPTIMAL, 1 FEASIBLE; 6 tour hợp lệ |
| `tuning/summary.md` | 6 bài ×8 cấu hình ×seed 0,1, 2s | 96 | 80 OPTIMAL, 12 FEASIBLE, 4 UNKNOWN; không lỗi tính đúng |
| `holdout/summary.md` | 6 bài ×3 cấu hình ×seed 11,22,33, 2s | 54 | 45 OPTIMAL, 9 FEASIBLE, validator54/54 |

Phạm vi loạt đo chính: **444 lượt harness =288 lượt đối chiếu oracle +156 lượt pilot/tuning/holdout**. Initial-hand, learning examples, unit tests và các lần chạy kiểm lệnh hướng dẫn được ghi riêng, không cộng để thổi phồng cỡ mẫu nghiên cứu. Không loại lượt UNKNOWN hoặc FEASIBLE khỏi bảng.

Kiểm thử logic bổ sung bao gồm: 16 bài random có hướng ×4 tổ hợp formulation =64 đối chiếu tối ưu (9.456 tuyến oracle); giữ cả 20 tuyến khả thi của H01/H06/phản ví dụ phi metric khi cố định visits/arcs; zero cap, không POI, đóng cửa sớm, max phụ sau deadline; hint đầy đủ khả thi và empty hint không ép solver trả rỗng. Các con số trong unit tests tách khỏi 288 lượt corpus ở trên.

## 4. Formulation: giả thuyết, bảo toàn và quyết định

| Biến thể | Giả thuyết | Lý do giữ đúng bài toán | Quan sát/ quyết định |
|---|---|---|---|
| bounds | Miền nhỏ hơn giúp propagation | Cận từ shortest paths có hướng; miền hợp luôn giữ departure cho điểm bỏ qua; max phụ giữ [0,1439] | Đúng trên oracle, nhưng 2 UNKNOWN ở T40-loose; không áp dụng mặc định |
| prune | Bỏ cung vô vọng giảm số biến và ràng buộc | Chỉ loại cung nếu ngay cả giờ sớm nhất cũng vượt giờ muộn nhất có thể; dùng chi phí cung thật | Đúng trên oracle; T40-loose bỏ122/1640 cung, thắng1 và hòa11 cặp tuning; lợi ích chưa đủ rộng |
| redundant | Tổng travel+visit≤H giúp LP/propagation thấy giới hạn | Tổng elapsed còn có waiting≥0, nên là hệ quả của ràng buộc gốc | Đúng nhưng thua cả 2 cặp T40-loose; cận tốt hơn không đủ bù nghiệm kém hơn |
| hint | Có tour sớm nhờ lịch dựng trước | Chèn tham lam, validator kiểm; chỉ add_hint, không fix biến | Có lợi2 cặp tuning khó, thêm chi phí tạo hint; không chọn thay lin0 theo quy tắc ưu tiên chất lượng |

Các biến thể hiện có ở [evaluation/cp_sat/variants.py](../evaluation/cp_sat/variants.py), chứng minh chi tiết ở mục6 tài liệu học. `bounds`/`prune` đều tính Floyd–Warshall trên ma trận có hướng như **relaxation**, không thay chi phí di chuyển thực bằng shortest paths. Việc chưa tìm singleton khả thi chỉ làm heuristic fallback rỗng, không loại POI hay kết luận không có tour.

T40-loose seed 0: `prune` có preprocessing 0.0053s, dựng model 0.0167s, tổng 2.0245s; `hint` mất khoảng 0.0138s để tạo gợi ý, tổng 2.0347s. Các chi phí này đã nằm trong latency, không giấu ngoài phép so. Hint có U24,T110,Z11434; chính giá trị này xuất hiện trước search chính trong log.

## 5. Tuning từng yếu tố

Tất cả một worker trừ `workers4`; cùng 2 giây, seed 0/1. `lin0`/baseline/`lin2` là các mức linearization0/1/2. Presolve/probing giữ nguyên: log T40-loose bắt đầu search khoảng0.08–0.09s trong hạn 2s, chưa có lý do đủ mạnh để thêm lượt tắt chúng. Không quét mọi tham số.

| Cấu hình | Lượt | Validator | OPTIMAL chính xác | FEASIBLE | UNKNOWN | Tổng giây median [min,max] | Tour đầu: đạt/biết khả thi; median tổng giây |
|---|---:|---:|---:|---:|---:|---|---|
| baseline | 12 | 12 | 10 | 2 | 0 | 0.0387 [0.0150,2.0206] | 12/12; 0.0301 |
| bounds | 12 | 10 | 10 | 0 | 2 | 0.0889 [0.0191,2.0310] | 10/12; 0.0275 |
| hint | 12 | 12 | 10 | 2 | 0 | 0.0405 [0.0133,2.0347] | 12/12; 0.0297 |
| lin0 | 12 | 12 | 10 | 2 | 0 | 0.0940 [0.0118,2.0207] | 12/12; 0.0279 |
| lin2 | 12 | 10 | 10 | 0 | 2 | 0.0587 [0.0227,2.0188] | 10/12; 0.0324 |
| prune | 12 | 12 | 10 | 2 | 0 | 0.0405 [0.0157,2.0257] | 12/12; 0.0318 |
| redundant | 12 | 12 | 10 | 2 | 0 | 0.0390 [0.0157,2.0207] | 12/12; 0.0305 |
| workers4 | 12 | 12 | 10 | 2 | 0 | 0.0385 [0.0138,2.0257] | 12/12; 0.0279 |

Tất cả cấu hình đều chứng minh 10/12 lượt (5/6 bài khác nhau), nên median thời gian tổng phải đọc cùng tỷ lệ này. bounds/lin2 chỉ có tour10/12; median tour đầu của chúng tính trên10 lượt thành công, không hàm ý tốt hơn cấu hình có đủ12 tour. Không có lỗi validator trong92 lượt có nghiệm; 4 UNKNOWN không có nghiệm để cấp chứng nhận.

Trên T40-loose (cùng H=480, W=481), giá trị cuối thực tế:

| Cấu hình | Seed | Status | U | T | Z=L | B | B−L |
|---|---:|---|---:|---:|---:|---:|---:|
| baseline | 0 | FEASIBLE | 24 | 115 | 11429 | 14828 | 3399 |
| baseline | 1 | FEASIBLE | 24 | 94 | 11450 | 14828 | 3378 |
| bounds | 0 | UNKNOWN | — | — | — | 14824 | — |
| bounds | 1 | UNKNOWN | — | — | — | 14824 | — |
| hint | 0 | FEASIBLE | 24 | 110 | 11434 | 14828 | 3394 |
| hint | 1 | FEASIBLE | 25 | 133 | 11892 | 14826 | 2934 |
| lin0 | 0 | FEASIBLE | 27 | 152 | 12835 | 34151 | 21316 |
| lin0 | 1 | FEASIBLE | 27 | 135 | 12852 | 35113 | 22261 |
| lin2 | 0 | UNKNOWN | — | — | — | 14816 | — |
| lin2 | 1 | UNKNOWN | — | — | — | 14821 | — |
| prune | 0 | FEASIBLE | 24 | 95 | 11449 | 14828 | 3379 |
| prune | 1 | FEASIBLE | 24 | 94 | 11450 | 14828 | 3378 |
| redundant | 0 | FEASIBLE | 22 | 109 | 10473 | 14374 | 3901 |
| redundant | 1 | FEASIBLE | 17 | 95 | 8082 | 14374 | 6292 |
| workers4 | 0 | FEASIBLE | 27 | 81 | 12906 | 14828 | 1922 |
| workers4 | 1 | FEASIBLE | 27 | 81 | 12906 | 14828 | 1922 |

So với baseline cùng bài/seed: lin0 thắng2/hòa10/thua0; hint2/10/0; prune1/11/0; redundant0/10/2; bounds và lin2 đều mất nghiệm ở 2 cặp; workers4 thắng2/10/0 với tài nguyên khác. Đây là so từng cặp, không lấy trung bình Z qua các bài H khác nhau.

Log seed 0 cho thấy baseline có 55.858 LP iterations; lin0 có 0 LP iterations, tìm U27 nhưng cận34151; bounds/lin2 đã vào search, lần lượt 41.763/38.112 LP iterations mà chưa báo nghiệm trong hạn. Vì vậy không nói chúng UNKNOWN chỉ vì chưa ra khỏi presolve. Redundant làm B từ14828 xuống14374 nhưng U seed 1 chỉ17, kém baseline24. Đây là quan sát; không xác định quan hệ nhân quả từ mỗi thống kê đơn lẻ.

Với workers4, log liệt kê `core`, `default_lp`, `no_lp`, các neighborhood LNS; có lượt `graph_cst_lns` cải thiện nghiệm. Điều đó xác nhận LNS **thực sự hoạt động** trong lượt này. Không đủ để tách toàn bộ lợi ích thành “do LNS”, vì số worker, các bộ giải con và trao đổi thông tin cùng thay đổi. Xem trích đoạn thật và giải thích ở mục7.3 tài liệu học.

`experiments/cp_sat/selection.json` khóa **lin0** làm ứng viên một worker, **workers4** làm so sánh tài nguyên, trước khi chạy holdout. Chọn lin0 theo ưu tiên chất lượng trong protocol, dù latency median tuning0.0940s kém baseline0.0387s và bound yếu. Không thử tổ hợp: lợi ích mới tập trung một bài tuning khó, chưa đủ bằng chứng rộng để thêm lựa chọn và tăng nguy cơ chọn quá hợp tập tuning. Không dùng holdout để tiếp tục chỉnh.

## 6. Holdout: xác nhận bằng ba seed mới

54 lượt: baseline/lin0/workers4 ×6 bài ×seed 11/22/33, cùng hạn 2s. Tất cả54 lượt có tour qua validator; mỗi cấu hình15/18 OPTIMAL (5/6 bài),3 FEASIBLE ở H40-loose; không UNKNOWN/lỗi. Median/min/max sau gồm cả các lượt hết hạn:

| Cấu hình | Lượt | Validator | OPTIMAL chính xác | FEASIBLE | UNKNOWN | Tổng giây median [min,max] | Tour đầu: đạt/biết khả thi; median tổng giây |
|---|---:|---:|---:|---:|---:|---|---|
| baseline | 18 | 18 | 15 | 3 | 0 | 0.1151 [0.0134,2.0258] | 18/18; 0.0324 |
| lin0 | 18 | 18 | 15 | 3 | 0 | 0.0836 [0.0129,2.0207] | 18/18; 0.0275 |
| workers4 | 18 | 18 | 15 | 3 | 0 | 0.0787 [0.0149,2.0637] | 18/18; 0.0274 |

H40-loose vẫn chưa có đáp án tối ưu đã được chứng minh; các Z sau là **incumbent**, B là cận trên:

| Cấu hình | Seed | Status | U | T | Z=L | B | B−L |
|---|---:|---|---:|---:|---:|---:|---:|
| baseline | 11 | FEASIBLE | 19 | 78 | 9061 | 11928 | 2867 |
| baseline | 22 | FEASIBLE | 21 | 99 | 10002 | 11928 | 1926 |
| baseline | 33 | FEASIBLE | 22 | 90 | 10492 | 11927 | 1435 |
| lin0 | 11 | FEASIBLE | 21 | 119 | 9982 | 34151 | 24169 |
| lin0 | 22 | FEASIBLE | 22 | 141 | 10441 | 34151 | 23710 |
| lin0 | 33 | FEASIBLE | 22 | 121 | 10461 | 33189 | 22728 |
| workers4 | 11 | FEASIBLE | 23 | 155 | 10908 | 11928 | 1020 |
| workers4 | 22 | FEASIBLE | 24 | 138 | 11406 | 11928 | 522 |
| workers4 | 33 | FEASIBLE | 23 | 138 | 10925 | 11927 | 1002 |

lin0 thắng2, thua1, hòa15 cặp. Seed33 cùng U22 nhưng T tăng từ90 lên121, nên Z giảm31; không thể chỉ báo hai ca cải thiện. Cận lin0 ở33189…34151, yếu hơn baseline11927…11928. workers4 thắng3 và hòa15 cặp, tăng U trên cả 3 seed bài khó, nhưng vẫn không chứng minh tối ưu trong hạn và dùng4 worker.

Median các thành phần tính toán (giây):

| Cấu hình | Init | Trong đó preprocess | Dựng model | Hint | Solve | Tổng |
|---|---:|---:|---:|---:|---:|---:|
| baseline | 0.0002 | 0.0000 | 0.0049 | 0.0000 | 0.1027 | 0.1151 |
| lin0 | 0.0002 | 0.0000 | 0.0051 | 0.0000 | 0.0726 | 0.0836 |
| workers4 | 0.0002 | 0.0000 | 0.0049 | 0.0000 | 0.0663 | 0.0787 |

`preprocess` là phần nằm trong init, không cộng hai lần. Tổng còn có setup tham số và extract/validator; không bằng tổng các **median** thành phần vì median không có tính cộng. `summary.csv` giữ median/min/max/số quan sát cho solve, thời gian tour đầu và proof; proof-time chỉ có trên15 lượt chứng minh được mỗi cấu hình, luôn phải đọc cùng15/18. Thời gian có tour đầu ở H40-loose: baseline khoảng0.119–0.123s từ trước solve, lin0 khoảng0.147–0.148s; median toàn tập không phản ánh riêng bài khó.

## 7. Đồ thị và cách diễn giải

**Hình trong bản gốc** — T40-loose tuning: incumbent, cận, U, T, gap (`experiments/cp_sat/results/tuning/curves/T40-loose.png`).

Tuning seed 0: bounds/lin2 có cận nhưng không có đường L. Hint cung cấp L sớm; lin0 cải thiện U nhiều hơn nhưng giữ B cao. Không vẽ L=0 cho khoảng chưa có nghiệm.

**Hình trong bản gốc** — H40-loose holdout, seed 11 (`experiments/cp_sat/results/holdout/curves/H40-loose.png`).

Holdout seed 11: workers4 cải thiện incumbent nhiều lần và giữ cận gần baseline; lin0 có nghiệm tốt hơn baseline của seed này nhưng bound rất xa. Lưu ý seed 33 là hồi quy của lin0 trong bảng, dù biểu đồ seed 11 trông thuận lợi. Mỗi hình tự chọn seed nhỏ nhất theo cấu hình; bảng vẫn giữ tất cả seed.

**Hình trong bản gốc** — H01: khoảng cận đóng lại (`experiments/cp_sat/results/learning-examples/curves/H01.png`).

Với tối đa hóa: **L(t)≤Z*≤B(t)**. Gap tuyệt đối=B−L; gap tương đối=(B−L)/max(1,|L|). Chưa có L/cận đáng tin thì null, không điền0. Trace gồm callback nghiệm, callback cận riêng và mẫu cuối, chung đồng hồ monotonic; đồ thị dùng max incumbent/min bound đã quan sát để xử lý callback nhiều worker đến trễ, vẫn giữ raw events. Đường kết thúc ở thời điểm solve hoàn tất, không kéo dài giả tới limit. Trục thời gian hình không gồm init/build/hint; các trường `*_total_seconds` có tính phần trước solve.

`proof_seconds` ghi lúc solve trả về có status/cận đủ chứng minh tối ưu nguyên, là cận trên của thời điểm nội bộ chứng minh; không giả một timestamp proof mà API chưa cung cấp. `unproven_at_limit` đánh dấu FEASIBLE/UNKNOWN trong loạt có giới hạn, không khẳng định mọi UNKNOWN nói chung đều do hết giờ. Lịch rỗng tối ưu và FEASIBLE rỗng được phân biệt như hướng dẫn chạy.

## 8. Quyết định, giới hạn và việc để sau

**Đã thực hiện:** học/tài liệu trước cải tiến; snapshot; baseline; corpus và split cố định;4 thử nghiệm formulation/hint; linearization0/1/2 và worker1/4; oracle/validator; tuning rồi khóa selection; holdout3seed; lưu log/callback/JSON/CSV/hình và kiểm lệnh. Production giữ nguyên.

**Quan sát được:** cải tiến formulation đúng trên các đối chứng nhưng không đồng nghĩa nhanh hơn; linh hoạt tham số làm thay đổi đánh đổi giữa incumbent và bound; lin0 hồi quy một cặp holdout; workers4 tốt hơn về incumbent bài khó đã đo nhưng chưa tăng coverage chứng minh tối ưu. Coverage ở đây là5/6 bài khác nhau được chứng minh trong mỗi cấu hình holdout, không phải tỷ lệ không gian nghiệm đã duyệt.

**Suy luận giới hạn:** có thể dùng workers4 như tùy chọn khi chấp nhận thêm CPU và cần incumbent tốt trên bài tổng hợp tương tự; lin0 phù hợp một số trường hợp ưu tiên nghiệm trong hạn nhưng không là lựa chọn chung cho chứng minh. Đây là suy luận từ12 bài lớn, không là cam kết. Không đổi default vì chưa có lợi ích rộng và ổn định cùng tài nguyên.

**Để sau:** thêm nhiều đầu vào độc lập/nhóm cửa sổ thực tế, benchmark nhiều máy và hạn5/10/30s, CPU-seconds/RAM, độ biến động multiworker, kết hợp có kiểm soát sau bằng chứng rộng hơn. Chưa thử tắt presolve/probing hay chỉnh chiến lược restart vì log hiện chưa gợi lợi ích rõ. Chưa nghiên cứu nhiều ngày, solver khác, nâng OR-Tools hoặc đổi hàm tiện ích. Tính phù hợp sở thích thật của công thức1+số nhãn khớp là câu hỏi nghiệp vụ riêng.

Giới hạn dữ liệu: vé tổng hợp, ma trận giả lập, mọi bài lớn có witness 3 điểm, chỉ một bài loose 40 trong mỗi split thực sự khó ở 2s; không đại diện mọi tour Đà Nẵng. Oracle tối đa8điểm nên không biết tối ưu thật của bài lớn chưa chứng minh. Không dùng seed lặp thay cho nhiều bài độc lập, không đưa kiểm định thống kê hoặc tuyên bố tăng tốc tổng quát.

## 9. Tái lập và kiểm tra bàn giao

Các lệnh trong [hướng dẫn chạy](CP_SAT_HUONG_DAN_CHAY.md) đã được thực thi theo từng block; `command-checks/results.json` lưu command và exit code thật. Các lượt này là QA lệnh, tách khỏi loạt đo444 lượt.

Các lệnh tương ứng những loạt đã chạy (bỏ output-dir để mỗi lần tạo ID mới):

```bash
.venv/bin/python -m experiments.cp_sat.run --split tune --configs baseline --seeds 0 --time-limit 1
.venv/bin/python -m experiments.cp_sat.run --split tune --configs all --seeds 0,1 --time-limit 2
.venv/bin/python -m experiments.cp_sat.run --split holdout --configs baseline,lin0,workers4 --seeds 11,22,33 --time-limit 2
.venv/bin/python -m experiments.cp_sat.report --run-dir experiments/cp_sat/results/tuning
.venv/bin/python -m experiments.cp_sat.report --run-dir experiments/cp_sat/results/holdout
```

Muốn chạy lại đúng mã của một run sau khi mã làm việc đã đổi: sao chép `sources/` của run ra thư mục mới, thêm `inputs.json` của run thành `experiments/cp_sat/corpus.json`, dùng cùng môi trường và các tham số trong manifest, nhưng đặt `--corpus` trỏ tới file inputs vừa sao chép và bỏ `--output-dir` cũ để không ghi đè. Snapshot baseline có sẵn đầy đủ main/data và lệnh chạy trực tiếp ở hướng dẫn. Khi phiên bản Python/OR-Tools hoặc phần cứng khác, không kỳ vọng cùng microsecond/tuyến đồng tối ưu; so U/T/Z và trạng thái trước.

Review độc lập đã kiểm chứng proof pruning, nguồn oracle, trạng thái/null, giữ Git/snapshot và khóa holdout. Các lỗi công cụ được phát hiện và sửa trước bàn giao: exception từng làm mất nhãn biết có tour và latency nên giảm mẫu số thành công; test chèn exception đã tái hiện rồi vượt qua sau sửa. Bảng tổng hợp đã tính cả lỗi metadata/oracle, không cấp proof-speed cho lượt bị bác; trace đồ thị chống cập nhật trễ. Log các run đầu có vài message dính dòng do cách nối callback; dữ liệu không mất, raw cũ giữ nguyên; runner hiện lưu mỗi chunk có ngắt dòng. Các sửa này không thay formulation/tham số hay số liệu thô đã công bố.

Kiểm chứng bàn giao cuối: **48/48 unit tests đạt**, **14/14 block lệnh hướng dẫn chạy thành công**; xem `experiments/cp_sat/results/final-tests.txt` và `experiments/cp_sat/results/final-audit.json`. Đã sao chép source snapshot của learning-examples sang thư mục tạm độc lập, chạy lại H01/H06 bằng inputs đã lưu và thu đúng U/T/Z=5/30/875,5/30/475; `experiments/cp_sat/results/snapshot-replay.json`.
