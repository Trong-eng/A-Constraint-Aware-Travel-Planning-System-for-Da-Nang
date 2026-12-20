# Đánh giá bộ lập lịch CP-SAT

## Bộ 300 ca B5

`b5-v1` dùng 100 địa điểm có đường ô tô từ Ga Đà Nẵng và trở về ngày 05/12/2026. Mỗi ca có ba đầu vào cho runner gồm `request`, `places` và `travel_minutes`. Ma trận con giữ số phút OSRM của từng chiều. Mỗi nhóm có 100 ca, với 5–10 điểm cho Small, 11–30 cho Medium và 31–100 cho Large. Cả 300 ca đều có một tuyến minh chứng qua một điểm đã được kiểm tra bằng `validate_plan()`. Runner chỉ dùng minh chứng để xác định ca có lịch khả thi.

| Kịch bản (`profile`) | Khung chuyến đi | Phút ghé mỗi điểm thường | Ngân sách vé | Giới hạn đi đường |
| --- | --- | ---: | ---: | ---: |
| `relaxed` | 08:00–18:00 | 30 | 700.000 đ | Không đặt |
| `time_windows` | 08:00–14:00 | 45 | 300.000 đ | Không đặt |
| `budget_travel` | 08:00–17:00 | 45 | 100.000 đ | 60 phút |
| `combined` | 14:00–20:00 | 60 | 150.000 đ | 90 phút |

Với `time_windows` và `combined`, trường `narrowed_ids` liệt kê những điểm có khung giờ giả lập. Bộ sinh chọn một nửa số điểm liên tục đủ điều kiện, làm tròn xuống. Mỗi khung mới nằm trong một ca mở cửa gốc, dài bằng thời lượng ghé cộng 30 phút, phù hợp với giờ ngừng nhận khách và có đủ thời gian ghé trong khung chuyến đi. Các suất diễn dùng giờ thực tế. Giá vé, nhóm vé và thẻ địa điểm lấy từ danh mục gốc.

Mỗi tổ hợp nhóm và kịch bản có 25 ca, gồm 20 ca tinh chỉnh (`tuning`) và 5 ca đánh giá cuối (`holdout`). Ba chế độ thưởng luân phiên trong mỗi tổ hợp. Ở `uniform`, mọi điểm được 1 điểm. Ở `common`, thẻ `culture` giúp ít nhất một phần ba số địa điểm được 2 điểm và có ít nhất một điểm thường. Ở `rare`, từ 1 đến một phần năm số địa điểm được 2 điểm nhờ thẻ `wellness`. Trường `reward_histogram` ghi số địa điểm ở từng mức thưởng. Danh sách ID, tập chia, 12 ca chạy thử và SHA-256 đã được khóa trước khi chạy baseline. [Manifest chuẩn](fixtures/b5-v1-manifest.json)

**Sinh và kiểm tra lại** từ thư mục gốc với Python 3.12. Lệnh xuất cần thư mục mới hoặc rỗng. Lệnh kiểm tra đọc lại từng ca, đối chiếu các chặng với OSRM, dựng lại lịch minh chứng và kiểm tra manifest.

```sh
.venv/bin/python -B -m evaluation.b5_cases --output-dir outputs/b5-v1
.venv/bin/python -B -m evaluation.b5_cases --verify-dir outputs/b5-v1
```

**Chạy lại 12 ca baseline.** Manifest chọn ca đứng thứ 11 trong 20 ca tinh chỉnh của mỗi tổ hợp khi sắp theo số địa điểm rồi theo ID. Mốc so sánh là cấu hình `baseline` của runner, dùng một worker, seed solver 0 và 10 giây giải mỗi ca. Seed sinh dữ liệu của bộ chính thức là `20261205`.

```sh
cases=$(.venv/bin/python -c 'import json; print(",".join(json.load(open("outputs/b5-v1/manifest.json"))["smoke_case_ids"]))')
.venv/bin/python -B -m evaluation.cp_sat.run --corpus outputs/b5-v1/corpus.json \
  --case "$cases" --configs baseline --seeds 0 --time-limit 10 --archive \
  --output-dir outputs/b5-v1-baseline-replay
```

Để so sánh phương pháp mới, dùng lại corpus có cùng SHA-256, ghép kết quả theo `case_id` và seed solver. Dùng `--split tuning` khi lựa chọn cấu hình, rồi dùng `--split holdout` cho lần đánh giá cuối.

## Đánh giá baseline trên 300 ca

Mốc chính thức dùng CP-SAT của runner với cấu hình `baseline`, một worker, seed 0 và giới hạn giải 10 giây mỗi ca. Cả 300 lượt chạy tuần tự theo một thứ tự xáo cố định. Để lặp lại phép đo trên máy khác, dùng cùng corpus và cài các phiên bản trong `evaluation/cp_sat/requirements.txt`. Lệnh sau lưu đầu vào, tham số, môi trường, mã nguồn, nhật ký và lịch của từng ca vào thư mục mới.

```sh
.venv/bin/python -B -m evaluation.b5_cases --verify-dir outputs/b5-v1
.venv/bin/python -B -m evaluation.cp_sat.run \
  --corpus outputs/b5-v1/corpus.json --split all --configs baseline \
  --seeds 0 --time-limit 10 --order-seed 20261115 --archive \
  --output-dir outputs/b5-v1-baseline-full
```

Sau khi đủ 300 lượt, có thể tái tạo toàn bộ báo cáo từ bản lưu. Chọn thư mục đầu ra mới hoặc trống. Lệnh kiểm tra SHA-256 của corpus, giao thức, danh sách ca và bản ghi từng lượt trước khi tính số liệu.

```sh
.venv/bin/python -B -m evaluation.b5_report \
  --run-dir outputs/b5-v1-baseline-full --output-dir outputs/b5-v1-report-replay
```

[Báo cáo chính thức](results/b5-v1-baseline/report.md) trình bày tám chỉ số và bốn biểu đồ. [Bảng 300 lượt](results/b5-v1-baseline/trials.csv) có khóa `case_id` và `seed` để ghép kết quả sau này. [Bảng tổng hợp](results/b5-v1-baseline/summary.csv) cho biết tử số, mẫu số và số lượt có dữ liệu theo tập, quy mô và kịch bản. Trong CSV, `feasibility_rate` và `optimality_rate` nằm trong khoảng 0–1, `gap_percent` dùng đơn vị phần trăm và ô trống biểu thị thiếu số đo. Ví dụ, một lượt `UNKNOWN` vẫn có thời gian giải và có thể có cận trên, còn ô điểm và gap để trống. Giữ cùng quy ước thời gian và SHA-256 corpus khi đối chiếu với phương pháp mới.

## So sánh Greedy và CP-SAT trên 300 ca

[Báo cáo 8 chỉ số](results/b5-v1-comparison/report.md) đặt CP-SAT gốc cạnh CP-SAT có gợi ý Greedy và Greedy chạy riêng. Mở [bảng ghép 300 ca](results/b5-v1-comparison/paired.csv) để tra một yêu cầu, [bảng 900 lượt](results/b5-v1-comparison/trials.csv) để xem thứ tự các điểm ghé hoặc [bảng tổng hợp](results/b5-v1-comparison/summary.csv) để lọc theo quy mô, kịch bản và tập đánh giá.

Cả ba phương pháp dùng đúng bộ `b5-v1` đã khóa. Hai lượt CP-SAT dùng cùng phiên bản mã nguồn, một worker, seed 0 và tối đa 10 giây tìm kiếm. Điều kiện mưa chỉ áp dụng khi chạy demo. Ở cấu hình `hint`, thời gian tạo và gắn gợi ý được tính vào tổng thời gian xử lý. Nếu CP-SAT chưa trả lời giải, kết quả vẫn ghi `UNKNOWN` dù Greedy đã có lịch. Greedy chạy riêng đo thời gian chèn điểm mà không dựng hoặc giải mô hình CP-SAT.

**Chạy lại từ đầu.** Tạo `outputs/b5-v1` theo hướng dẫn đầu trang nếu chưa có. Chạy tuần tự từ thư mục dự án, dùng thư mục mới cho mỗi phép đo.

```sh
work=$(mktemp -d "$PWD/outputs/b5-comparison.XXXXXX")
for config in baseline hint; do
  .venv/bin/python -B -m evaluation.cp_sat.run \
    --corpus outputs/b5-v1/corpus.json --split all --configs "$config" \
    --seeds 0 --time-limit 10 --order-seed 20261115 --archive \
    --output-dir "$work/$config" || break
done
.venv/bin/python -B -m evaluation.b5_greedy \
  --corpus outputs/b5-v1/corpus.json --output-dir "$work/greedy"
.venv/bin/python -B -m evaluation.b5_comparison \
  --baseline-dir "$work/baseline" --hint-dir "$work/hint" \
  --greedy-dir "$work/greedy" --output-dir "$work/report"
```

**Tạo lại báo cáo từ số đo đã lưu.** Hai cấu hình CP-SAT dùng cùng phiên bản mã nguồn, được lưu trong thư mục `sources` của từng đợt chạy. Cả hai dùng `Z = H × U − T`. Không ghép kết quả từ các lần chạy có trọng số khác nhau. Chương trình kiểm tra SHA-256, cấu hình và thứ tự ca, xác minh lại từng lịch và đối chiếu tuyến Greedy với gợi ý trước khi xuất. Với ba bản lưu có sẵn trên máy, chỉ cần chạy lệnh sau vào một thư mục mới.

```sh
.venv/bin/python -B -m evaluation.b5_comparison \
  --baseline-dir outputs/b5-v1-baseline-full --hint-dir outputs/b5-v1-hint-full \
  --greedy-dir outputs/b5-v1-greedy-full --output-dir outputs/b5-v1-comparison-replay
```

Trong `paired.csv`, cột `hint_vs_baseline` phân biệt ca có thêm lịch (`gained`), mất lịch (`lost`) hoặc cả hai chưa có lịch (`neither`). Chỉ khi cả hai cùng có lịch, cột này mới so điểm Z (`higher`, `equal`, `lower`). `delta_Z` bằng điểm khi có gợi ý trừ điểm gốc. `certified_Z` chỉ có giá trị nếu ít nhất một lượt CP-SAT chứng minh được tối ưu. Greedy không tự tính cận hoặc chứng minh tối ưu, vì vậy các ô gap và tỷ lệ chứng minh tối ưu của Greedy được để trống.

## So sánh cấu hình trên địa điểm Đà Nẵng

Từ thư mục gốc, dùng môi trường Python đã cài `requirements.txt`. Lệnh sau
lấy các điểm đủ điều kiện cho ngày trong [yêu cầu mẫu](../data/request-example.json)
và tạo bốn ca trong `corpus.json`. Mỗi ca dùng thời gian đi đường OSRM hoặc
ước lượng và thời lượng 45 hoặc 90 phút cho mỗi điểm tham quan thông thường. Show dùng thời lượng của suất diễn. Các ca trong
`oracle-corpus.json` dùng cùng một tập con tối đa bảy điểm thật để có thể
vét cạn mọi thứ tự tham quan.

```sh
results=$(mktemp -d)
.venv/bin/python -m evaluation.cases --snapshot latest \
  --request data/request-example.json --output-dir "$results"

.venv/bin/python -m evaluation.cp_sat.run --corpus "$results/corpus.json" \
  --split all --configs baseline,prune,hint,lin0 --seeds 0,1,2 --time-limit 2 \
  --output-dir "$results/full"

.venv/bin/python -m evaluation.cp_sat.run --corpus "$results/oracle-corpus.json" \
  --split all --configs baseline,prune,hint,lin0 --seeds 0 --time-limit 2 \
  --oracle --output-dir "$results/oracle"
```

Hai lệnh đánh giá cần thư mục đầu ra mới. Trong mỗi thư mục, `inputs.json`
lưu bộ ca, `manifest.json` lưu cấu hình, thứ tự chạy, phiên bản và SHA-256
của mã nguồn và đầu vào. `rows.json` ghi trạng thái solver, lịch tìm được,
giá trị mục tiêu, cận trên và thời gian từng lượt.

Thêm `--archive` vào lệnh `evaluation.cp_sat.run` khi cần lưu mã nguồn
trong `sources/`, phiên bản các gói trong `environment.txt` và bản JSON
cùng nhật ký của từng lượt trong `trials/`. Để chạy lại bằng mã đã lưu,
vào `sources/`, dùng các tham số trong `manifest.json` và đặt
`--corpus ../inputs.json` cùng một `--output-dir` mới.

Kết quả đối chiếu vét cạn nằm ở `oracle_assessment` của từng lượt trong bộ
ca nhỏ. Trạng thái `FEASIBLE` trên bộ đầy đủ có nghĩa bộ giải tìm được lịch
hợp lệ và còn thiếu chứng minh tối ưu. Với một yêu cầu và một phương pháp di
chuyển cụ thể, cũng có thể truyền `corpus.json` do
[`python -m travel_planner --output-dir`](../data/README.md) xuất ra.

Để tạo bảng tổng hợp và biểu đồ từ các lượt đã chạy, cài thêm thư viện vẽ
rồi chạy lệnh báo cáo cho thư mục cần xem.

```sh
.venv/bin/python -m pip install -r evaluation/cp_sat/requirements.txt
.venv/bin/python -m evaluation.cp_sat.report --run-dir "$results/full"
```

Xem `summary.md` để so mục tiêu và khoảng cách đến cận trên giữa các cấu
hình trên cùng một ca. `summary.csv` tổng hợp thời gian và số lượt đạt theo
cấu hình. Để gộp cả hai bộ thành báo cáo 48 lượt đầy đủ và 16 lượt
đối chiếu, chạy lệnh sau. Kết quả ở `report.md` và `trials.csv` trong
thư mục `$results`.

```sh
.venv/bin/python -m evaluation.benchmark_report "$results"
```

## Kiểm chứng tối ưu độc lập trên 12 bài tính tay

Bộ kiểm tra đối chiếu đáp án tính tay với vét cạn, rồi đối chiếu lịch CP-SAT với tối ưu vét cạn. Mỗi bài có ba địa điểm giả lập A/B/C và 16 tuyến có thể xét, kể cả lịch rỗng.

### Mã kiểm chứng và dữ liệu kiểm thử

| File | Nội dung |
| --- | --- |
| [fixtures/hand_cases.json](fixtures/hand_cases.json) | 12 đầu vào của bộ kiểm thử tính tay |
| [fixtures/hand_expected.json](fixtures/hand_expected.json) | U*, T*, Z*, tuyến mẫu và lập luận tính tay cho từng bài |
| [oracle.py](oracle.py) | Liệt kê mọi tập con có thứ tự, tự tính lịch và chọn objective lớn nhất |
| [compare.py](compare.py) | Đối chiếu tính tay/vét cạn, gọi CP-SAT, validator và tự tính lại đầu ra |
| [tests/test_oracle.py](../tests/test_oracle.py), [tests/test_compare.py](../tests/test_compare.py) | Kiểm tra bộ vét cạn và việc phân loại/đối chiếu kết quả |

### Dữ liệu và đáp án tính tay

Dữ liệu được tự thiết kế, không lấy từ địa điểm thật. Bài nền H01 có khung 08:00–11:00, ngân sách 100.000 đ, sở thích culture/history. A có tiện ích 3/vé 60.000 đ; B có tiện ích 2/vé 40.000 đ; C có tiện ích 1/vé 40.000 đ. Mỗi điểm tham quan 30 phút, mở 08:00–11:00. Mọi chặng giữa hai điểm khác nhau mất 10 phút, gồm cả đi/về hotel; đường chéo bằng 0.

| Bài | Thay đổi từ H01 | U* | T* | Z* |
| --- | --- | ---: | ---: | ---: |
| H01 | Giữ nguyên; hai tuyến A→B/B→A đồng hạng | 5 | 30 | 870 |
| H02 | Ngân sách 99.999 đ | 3 | 20 | 520 |
| H03 | Ngân sách 0 đ | 0 | 0 | 0 |
| H04 | Hạn quay về 09:30 | 5 | 30 | 420 |
| H05 | Hạn quay về 09:29 | 3 | 20 | 247 |
| H06 | A mở 09:00, hạn quay về 09:40 | 5 | 30 | 470 |
| H07 | A đóng 08:39 | 3 | 30 | 510 |
| H08 | Giới hạn di chuyển 30 phút | 5 | 30 | 870 |
| H09 | Giới hạn di chuyển 29 phút | 3 | 20 | 520 |
| H10 | Giới hạn di chuyển 0 phút | 0 | 0 | 0 |
| H11 | Chỉ B→hotel tăng thành 80 phút | 5 | 30 | 870 |
| H12 | Ngân sách 60.000 đ; mọi chặng nối A với điểm khác là 50 phút theo cả hai chiều | 3 | 100 | 440 |

Mỗi bài có dữ liệu và đáp án tính tay riêng. Các thay đổi so với H01 độc lập với nhau. Điểm `Z = H × U − T` dùng toàn bộ số phút `H` từ lúc xuất phát đến hạn quay về. Giới hạn di chuyển chỉ là một ràng buộc. Chẳng hạn H08 cho phép lái xe tối đa 30 phút trong chuyến đi 180 phút, nên `Z = 180 × 5 − 30 = 870`.

### Chạy bộ kiểm thử tính tay

```sh
.venv/bin/python -m unittest discover -v
.venv/bin/python -m evaluation.compare --output-dir "$(mktemp -d)"
```

Lệnh đối chiếu ghi `results.json` và `report.md` vào thư mục đầu ra đã chọn.

Có thể chọn `--cases`, `--expected`, `--time-limit`. Các file đầu vào và đáp án phải có cùng tập ID duy nhất, không rỗng. Bộ mặc định có 12 bài; corpus tùy chọn được báo đúng số bài thực tế, không tự gắn nhãn là 12 bài. Oracle giới hạn tối đa 8 điểm/bài để chặn các lần vét cạn quá lớn; bộ hiện tại chỉ đánh giá 3 điểm/bài.

Mã thoát: **0** khi mọi bài có oracle khớp tính tay và đầu ra CP-SAT nhất quán, được xác nhận tối ưu độc lập; **1** khi đối chiếu chưa đạt đầy đủ (kể cả UNKNOWN/FEASIBLE chưa tối ưu); **2** khi dữ liệu/tham số hoặc việc đọc/ghi không hợp lệ. Mã 1 không mặc định có nghĩa CP-SAT bị lỗi: đọc kết luận từng bài.

### Cách kiểm chứng

`oracle.py` dùng thư viện chuẩn Python để kiểm tra độc lập với bộ lập lịch và OR-Tools. Với mỗi thứ tự ghé, oracle tìm khung sớm nhất đủ thời gian tham quan hoặc suất diễn đầu tiên khách đến kịp. Các khung của một địa điểm được sắp theo thời gian và không chồng lấn. Vì khách có thể chờ ở điểm kế tiếp, kết thúc sớm hơn luôn giữ được các lựa chọn còn lại. Oracle cộng điểm theo từng địa điểm, tính tiền một lần cho mỗi nhóm vé và kiểm tra từng chặng, kể cả đường về.

Mọi tuyến ứng viên đều có bản ghi: tuyến, giờ, U/T/Z và lỗi ràng buộc nếu bị loại. H01 có 16 tuyến ứng viên, 10 tuyến hợp lệ gồm lịch rỗng, 2 tuyến tối ưu đồng hạng. Mỗi lượt ghé cần ít nhất một phút, còn lịch rỗng có `T = 0`. Vì vậy `0 ≤ T ≤ H − 1` và tăng một điểm nguyên `U` luôn có lợi hơn mọi mức tiết kiệm thời gian lái xe. Khi `U` bằng nhau, tuyến có `T` nhỏ hơn đạt `Z` cao hơn.

Runner kiểm tra **toàn bộ** đáp án tính tay và tuyến chứng minh trước khi gọi CP-SAT. Nếu có một bài lệch, tất cả lời gọi solver bị chặn; JSON vẫn lưu sai lệch để điều tra. Đáp án tay không được ghi lại từ kết quả chương trình.

Khi có kết quả chuyến đi xác định, runner gọi validator hiện tại, tự dựng lại lịch từ thứ tự điểm, so lịch sớm nhất và tính lại U/T/Z, tiền, tổng di chuyển. Cả metadata objective/utility/weight đều phải khớp; một lịch có objective đúng nhưng thời gian hoặc metadata sai sẽ không được tính là kết quả xác nhận sạch.

| Kết luận | Ý nghĩa |
| --- | --- |
| `optimal_match` | Hợp lệ, lịch/metadata nhất quán, Z tính lại bằng tối ưu vét cạn; chấp nhận tuyến đồng hạng khác |
| `suboptimal_feasible` | Solver FEASIBLE trả nghiệm hợp lệ kém chuẩn; chưa đạt tối ưu trong lần chạy |
| `optimality_mismatch` | Solver OPTIMAL lệch chuẩn, hoặc nghiệm tính lại tốt hơn chuẩn; cần điều tra cả oracle và planner |
| `no_plan_claim_contradicted` | Planner kết luận không có lịch ghé điểm nhưng oracle tìm được một lịch như vậy |
| `invalid_plan`, `schedule_error`, `metadata_error` | Phát hiện vi phạm hoặc sai lệch đầu ra |
| `no_solution`, `unresolved_empty` | UNKNOWN hoặc lịch rỗng mới ở FEASIBLE; không cấp chứng nhận |
| `solver_error` | Lời gọi planner hoặc quá trình kiểm tra kết quả phát sinh lỗi; chi tiết được lưu |

FEASIBLE có thể được xác nhận tối ưu từ bên ngoài nếu nghiệm khớp oracle. Riêng kết quả `unknown` với lịch rỗng FEASIBLE vẫn được giữ ở trạng thái chưa kết luận theo hợp đồng CLI hiện tại. Validator có thể chấp nhận chờ thêm hợp lệ; runner kiểm tra riêng quy tắc bắt đầu sớm nhất mà planner đang mô hình hóa.

### Đọc kết quả tính tay

JSON chứa đầu vào và đáp án tay của từng bài, oracle, lịch CP-SAT, giá trị tính lại, Δ=Z*−Z, lỗi kiểm tra, thời gian, cấu hình, phiên bản Python/OR-Tools và SHA-256 của dữ liệu/mã nguồn. Tỷ lệ luôn giữ cả ca lỗi và chưa có kết luận trong mẫu số. Thời gian planner gồm dựng mô hình, giải và trích nghiệm; không gồm oracle, validator hoặc đọc/ghi báo cáo.

Các unit test có đầu ra bị cố ý sửa để kiểm tra việc bắt lỗi, cùng kiểm tra CLI và lần chạy solver thật. Những tình huống kiểm thử đó không cộng vào 12 bài thực nghiệm. Kết quả chỉ xác nhận trên bộ giả lập này; chưa đánh giá khả năng mở rộng, dữ liệu giao thông thực hoặc mức hài lòng của người dùng.
