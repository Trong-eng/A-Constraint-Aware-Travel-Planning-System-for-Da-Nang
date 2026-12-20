# Hướng dẫn chạy và đọc kết quả nghiên cứu CP-SAT

> **Tài liệu lưu trữ tháng 11/2026.** Phần đầu dưới đây dùng mã hiện tại. Các mục 1–8 giữ lại lệnh và đường dẫn của bản nghiên cứu cũ để đối chiếu. Kho mã này không chứa các thư mục `experiments/`, `verification/` hoặc các kết quả cũ trong đó. Xem [hướng dẫn đánh giá hiện tại](../evaluation/README.md) để chạy bộ 300 ca.

## Chạy thử H01 và H06 với mã hiện tại

Mở Terminal tại thư mục gốc dự án. Tạo môi trường ảo nếu chưa có, rồi chạy hai bài nhỏ với công cụ vét cạn để kiểm tra kết quả.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r evaluation/cp_sat/requirements.txt
work=$(mktemp -d)
.venv/bin/python -B -m evaluation.cp_sat.run --corpus evaluation/fixtures/hand_cases.json \
  --case H01,H06 --configs baseline --seeds 0 --time-limit 10 --oracle --archive \
  --output-dir "$work/run"
.venv/bin/python -B -m evaluation.cp_sat.report --run-dir "$work/run"
echo "$work/run/summary.md"
```

Với công thức hiện tại `Z = H × U − T`, cả hai lịch tối ưu có `U=5`, `T=30`. H01 có 180 phút nên đạt `Z=870`. H06 có 100 phút nên đạt `Z=470`. Bảng lưu trữ ở mục 2 bên dưới dùng trọng số cũ lớn hơn một đơn vị, nên mỗi điểm số cao hơn 5.

Báo cáo nằm ở đường dẫn cuối cùng trên Terminal. Thư mục `trials/` bên cạnh báo cáo chứa nhật ký từng lượt. Để chạy giao diện có dữ liệu Đà Nẵng, xem [hướng dẫn demo](../README.md).

---

**Bản hướng dẫn gốc tháng 11/2026**

Đọc [tài liệu học](CP_SAT_HOC_VA_NGHIEN_CUU.md) trước nếu chưa rõ U/T/Z, incumbent và bound. Các lệnh dưới đây dùng phiên bản tháng 11/2026 và môi trường `.venv` đã có. Toàn bộ lệnh bắt đầu từ thư mục gốc dự án, trừ block snapshot có `cd` riêng.

## 1. Môi trường và lệnh nhanh nhất

```bash
# Chạy từ thư mục gốc của phiên bản tháng 11/2026.
.venv/bin/python -c 'import sys, ortools; print(sys.version.split()[0], ortools.__version__)'
.venv/bin/python main.py --json
```

Phiên bản thực tế: **Python 3.12.5; OR-Tools 9.15.6755**. Môi trường hiện có Matplotlib 3.11.2 để vẽ biểu đồ; `report.py` tự đặt thư mục cache tạm có quyền ghi. Không cần kích hoạt venv khi gọi Python theo đường dẫn như trên. Không nâng OR-Tools giữa các lượt so sánh. `requirements.txt` ở gốc khóa phiên bản solver; `experiments/cp_sat/requirements.txt` khóa thêm Matplotlib cho việc tạo hình; môi trường đầy đủ của từng lần chạy nằm trong `environment.txt`.

`main.py` dùng dữ liệu tại `data/`, gọi cấu hình production: một worker, seed 0, mặc định 10 giây; in tuyến, thời gian từng điểm, U/T/Z và `validation`. Muốn xem dạng dễ đọc, bỏ `--json`.

Các lệnh này chạy core nguyên bản; thí nghiệm không thay mặc định production.

## 2. Chạy H01 và H06 để liên hệ với tài liệu học

```bash
.venv/bin/python -m experiments.cp_sat.run \
  --corpus verification/fixtures/hand_cases.json \
  --case H01,H06 --configs baseline --seeds 0 --time-limit 10 --oracle
```

Runner in dòng tóm tắt từng lượt và đường dẫn `Results: ...`. Khi bỏ `--output-dir`, nó tạo thư mục mới bằng timestamp UTC và hậu tố ngẫu nhiên. Vì vậy có thể chạy lại mà không ghi đè bằng chứng cũ. Thứ tự lượt chạy được trộn bằng `--order-seed`, mặc định 20261115; thứ tự cụ thể lưu trong manifest.

**Kết quả thực tế đã lưu** tại `learning-examples/rows.json`:

| Bài | Trạng thái | Tuyến trong lượt đã lưu | U | T | Z | B | Validator/oracle |
|---|---|---|---:|---:|---:|---:|---|
| H01 | OPTIMAL | hotel → A → B → hotel | 5 | 30 | 875 | 875 | Đạt / khớp tối ưu |
| H06 | OPTIMAL | hotel → B → A → hotel | 5 | 30 | 475 | 475 | Đạt / khớp tối ưu |

H01 có thể trả B,A mà vẫn đúng cùng U/T/Z. H06 có A chờ từ 08:50 đến 09:00; về 09:40. Đây là dữ liệu thực tế, không phải đầu ra minh họa dự kiến. Thời gian chạy lại có thể khác.

Đọc tuyến, kiểm tra và U/T/Z từ file đã lưu:

```bash
.venv/bin/python - <<'PY'
import json
from pathlib import Path
rows = json.loads(Path('experiments/cp_sat/results/learning-examples/rows.json').read_text())
for row in rows:
    print(row['case_id'], row['status'],
          [stop['place_id'] for stop in row['plan']['stops']],
          'validator=', row['validator_valid'],
          'U/T/Z=', (row['U'], row['T'], row['Z']), 'B=', row['bound'])
    for stop in row['plan']['stops']:
        print(' ', stop['place_id'], stop['arrival'], stop['start'], stop['end'])
PY
```

## 3. Xem log và biểu đồ

Log của mỗi lượt nằm ở `trials/<trial_id>.log`; JSON cùng tên giữ tham số, tuyến, phép đo và chuỗi callback. Xem log H01 đã giải thích từng dòng ở mục 7 tài liệu học:

```bash
cat experiments/cp_sat/results/initial-H01.log
```

Tạo lại bảng và biểu đồ từ số liệu đã lưu, **không gọi lại solver**:

```bash
.venv/bin/python -m experiments.cp_sat.report \
  --run-dir experiments/cp_sat/results/learning-examples
```

Lệnh tạo/viết lại các sản phẩm dẫn xuất trong thư mục đó:

- `summary.csv`: thống kê theo cấu hình, số lượt và tỷ lệ thành công cùng median/min/max.
- `summary.md`: bảng tổng hợp và từng lượt, luôn giữ ca FEASIBLE/UNKNOWN/lỗi.
- `curves/<case_id>.png` và `.svg`: bốn ô Z với L/B, U, T, và gap theo thời gian.
- `report_manifest.json`: liên hệ sản phẩm dẫn xuất với run gốc.

`rows.json`, `manifest.json`, log và source snapshot không bị thay đổi bởi `report.py`. Với một lần chạy mới, thay giá trị `--run-dir` bằng đúng đường dẫn ở dòng `Results:`. Biểu đồ chọn seed nhỏ nhất có trong run cho mỗi cấu hình để giữ hình dễ đọc; các seed còn lại vẫn ở bảng và dữ liệu thô. Muốn nhìn riêng một seed, chạy run chỉ chứa seed đó.

Cách đọc hình:

- Đường L là objective của incumbent, đường B là cận trên. Chưa có nghiệm thì L để trống, không vẽ thành 0.
- Gap là `B−L`; gap tương đối trong JSON là `(B−L)/max(1,abs(L))`.
- U và T dùng ô/trục riêng. U tăng có thể làm T tăng mà vẫn tốt hơn theo ưu tiên hiện tại.
- Trục thời gian bắt đầu ngay trước `solve`, không gồm phần dựng model/hint. Xem trường `first_nonempty_total_seconds` nếu quan tâm trải nghiệm đầu cuối.
- Đường kết thúc khi solver dừng; không kéo dài giả tới giới hạn thời gian.

## 4. Đối chiếu tính tay, oracle và solver

Chạy kiểm thử có sẵn và kiểm thử logic nghiên cứu mới:

```bash
.venv/bin/python -m unittest discover -s verification/tests -v
.venv/bin/python -m unittest discover -s experiments/cp_sat/tests -v
```

Đối chiếu 12 bài thủ công bằng công cụ gốc, ghi vào một thư mục tạm mới:

```bash
CP_SAT_CHECK_DIR="$(mktemp -d)"
.venv/bin/python -m verification.compare --output-dir "$CP_SAT_CHECK_DIR"
```

Không bỏ `--output-dir` ở lệnh `verification.compare`: mặc định của công cụ cũ là `verification/results`, có thể ghi đè báo cáo kiểm chứng cũ. Bằng chứng ban đầu của nghiên cứu này nằm ở `initial-hand/report.md`.

Sinh lại corpus đã định trước rồi chạy bài nhỏ đối chứng độc lập:

```bash
.venv/bin/python -m experiments.cp_sat.generate
.venv/bin/python -m experiments.cp_sat.run \
  --split small --configs all --seeds 0 --time-limit 2 --oracle
```

Generator tạo 36 bài: 6 tuning, 6 holdout, 24 bài nhỏ 3–6 điểm. Nếu `corpus.json` đã tồn tại và có nội dung giống hệt, generator giữ nguyên; nếu khác thì từ chối thay thế. Mỗi bài có `generator_seed` và `witness_route`. Witness chỉ chứng minh tồn tại tuyến, không phải đáp án tối ưu.

`--oracle` chỉ được dùng khi mọi bài đã chọn có tối đa 8 điểm. Oracle vét tất cả hoán vị của mọi tập con và không dùng planner/validator để tính khả thi hay mục tiêu. Đừng bật oracle cho 20/40 điểm. Nếu `oracle_assessment.conclusion=optimal_match`, lịch thực tế đã khớp mục tiêu tối ưu độc lập; vẫn xem `status` để biết solver có tự chứng minh tối ưu trong hạn hay không.

Kiểm tra tất cả cấu hình trên toàn bộ 12 bài thủ công (96 lượt):

```bash
.venv/bin/python -m experiments.cp_sat.run \
  --corpus verification/fixtures/hand_cases.json \
  --split all --configs all --seeds 0 --time-limit 2 --oracle
```

## 5. Chạy cấu hình gốc và từng biến thể

`--configs` nhận một tên, danh sách ngăn cách bằng dấu phẩy, hoặc `all`. Không chèn khoảng trắng bên trong danh sách.

| Tên | Khác biệt so với baseline |
|---|---|
| `baseline` | Formulation gốc, 1 worker, linearization 1, không hint |
| `lin0` | Chỉ đặt linearization 0 |
| `lin2` | Chỉ đặt linearization 2 |
| `workers4` | Chỉ đổi sang 4 worker; đây là thử tài nguyên và portfolio |
| `bounds` | Cận thời gian từ shortest paths có hướng, giữ trường hợp bỏ điểm |
| `prune` | Chỉ bỏ các cung chắc chắn bất khả thi theo cận thời gian |
| `redundant` | Thêm ràng buộc suy ra `T+Σduration×visit≤H` |
| `hint` | Gợi ý một lịch được dựng tham lam và kiểm hợp lệ; không ép tuyến |

Ví dụ một lượt baseline trên bài tuning 20 điểm chặt:

```bash
.venv/bin/python -m experiments.cp_sat.run \
  --case T20-tight --configs baseline --seeds 0 --time-limit 2
```

Để chạy riêng `lin2`, thay `baseline` bằng `lin2`; tương tự với mọi tên trong bảng. Để so tất cả trong cùng run:

```bash
.venv/bin/python -m experiments.cp_sat.run \
  --case T20-tight --configs all --seeds 0 --time-limit 2
```

Lệnh trên là bài luyện thao tác và so cấu hình trên một bài; quyết định chọn cấu hình phải dựa toàn bộ quy trình đã khai báo, không chỉ một case. Thời hạn 2 giây là lựa chọn rõ ràng của lệnh; mặc định core vẫn 10 giây. Không dùng hai lượt khác thời hạn để nói cấu hình nào tốt hơn.

Mọi cấu hình trong runner dùng relative gap=0 và absolute gap=0.0001, bằng baseline v9.15. Objective nguyên nên ngưỡng tuyệt đối này không chấp nhận một giá trị nguyên tốt hơn còn tồn tại. `baseline` giữ alias `num_search_workers=1`; `workers4` đặt `num_workers=4` và không đồng thời đặt alias cũ khác giá trị.

### Chạy mã baseline đóng băng

Snapshot giữ cả code và dữ liệu, không chỉ tham số. Chạy riêng từ thư mục snapshot để các import và dữ liệu mặc định trỏ về bản gốc:

```bash
(
  cd experiments/cp_sat/baseline
  ../../../.venv/bin/python main.py --json
)
```

Các dấu ngoặc tròn tạo subshell, khi xong shell vẫn ở gốc repo. Snapshot có `manifest.json`, SHA-256 và `working_tree_before.patch`; `validator.py` trong snapshot bao gồm thay đổi có sẵn của người dùng tại thời điểm bắt đầu. Không khôi phục snapshot đè lên workspace. Các run thí nghiệm còn giữ bản sao code thực tế trong `sources/` của chính run đó.

## 6. Chọn bài, seed, thời hạn và dữ liệu khác

| Muốn đổi gì | Cách làm |
|---|---|
| Một hoặc vài bài | `--case T10-tight,T40-loose`; tùy chọn này ưu tiên hơn `--split` |
| Cả tập tuning/holdout/small | `--split tune`, `--split holdout`, `--split small` |
| Toàn bộ corpus | `--split all`; chú ý tổng số lượt và không bật oracle nếu có bài >8 điểm |
| Seed solver | `--seeds 0,1` hoặc `--seeds 11,22,33`; số nguyên không âm, không trùng |
| Giới hạn solve | `--time-limit 2`; số giây hữu hạn >0, không gồm preprocessing/build/hint |
| Thứ tự chạy | `--order-seed 20261115`; không phải seed của solver hoặc seed sinh dữ liệu |
| File corpus khác | `--corpus đường/dẫn/file.json`; dạng object có danh sách `cases`, mỗi case có `id`, `request`, `places`, `travel_minutes` |
| Tên thư mục kết quả cụ thể | `--output-dir experiments/cp_sat/results/tên-mới`; runner từ chối nếu thư mục đã tồn tại |
| Dữ liệu dùng CLI production | `main.py --data-dir thư_mục --json`; thư mục chứa `request.json`, `places.json`, `travel_minutes.json` |

Các seed sinh dữ liệu được cố định trong `generate.py`; đổi `--seeds` không tạo bài mới. Muốn nghiên cứu một corpus mới, lưu file tên khác và khai báo lại split trước khi chọn cấu hình. Giữ các dữ liệu và run của nghiên cứu đã công bố.

CLI đầy đủ có thể xem bằng:

```bash
.venv/bin/python -m experiments.cp_sat.run --help
.venv/bin/python -m experiments.cp_sat.generate --help
.venv/bin/python -m experiments.cp_sat.report --help
```

## 7. Hiểu đầu ra, lịch rỗng và lỗi

Runner tạo các file sau:

| File/trường | Ý nghĩa |
|---|---|
| `manifest.json` | Version/máy/thời hạn/config, thứ tự chạy, hash dữ liệu và code, thời điểm bắt đầu/kết thúc |
| `inputs.json` | Toàn bộ corpus gốc đã đọc, không chỉ các dòng tóm tắt |
| `environment.txt` | `pip freeze` của môi trường chạy |
| `sources/` | Bản sao code liên quan của chính lần chạy |
| `rows.json` | Mọi lượt, cập nhật sau mỗi lượt để giữ bằng chứng nếu bị gián đoạn |
| `trials/*.json`, `trials/*.log` | Kết quả chi tiết và log CP-SAT từng lượt |
| `events` | `solution`, `bound`, `final` cùng một mốc đồng hồ monotonic |
| `metrics` | Init/preprocess/build/hint/setup/solve/extract-validation/total |
| `validator_valid` | true nếu lịch đã kiểm đạt; null khi chưa có nghiệm để kiểm |
| `exact_optimal` | Nhãn OPTIMAL và khoảng cận đủ chứng minh tối ưu nguyên |
| `first_nonempty_seconds` | Giây từ trước solve tới nghiệm có điểm tham quan đầu tiên; null nếu chưa thấy |
| `known_nonempty_feasible` | Biết có tour từ oracle/witness, biết chỉ rỗng từ oracle, hoặc null khi chưa biết |

`preprocess_seconds` là một phần của `init_seconds`, không cộng nó lần nữa khi tự tính tổng. `total_seconds` là xử lý tính toán của một case, gồm kiểm lịch và tạo hint; không gồm khởi động process, đọc/ghi file kết quả, vẽ hình hoặc vét cạn oracle. `solver_statistics.wall_time` là đồng hồ nội bộ solver; `metrics.solve_seconds` là thời gian Python bọc lời gọi solve nên có thể khác một chút. `proof_seconds` là thời điểm solve trả về với chứng nhận, không khẳng định là đúng thời điểm nội bộ solver vừa chứng minh xong.

- `OPTIMAL` có tour: dùng được và đã chứng minh tối ưu chính xác dưới các ngưỡng của nghiên cứu.
- `FEASIBLE` có tour: dùng được nếu validator đạt, nhưng chưa chứng minh tối ưu; đọc U/T/Z/B/gap.
- `UNKNOWN`: chưa có nghiệm được báo; U/T/Z phải null. Bound có thể null nếu chưa có một cận hữu hạn được quan sát. Không tự điền 0.
- `OPTIMAL`, tuyến rỗng, Z=0: theo công thức hiện tại đã chứng minh không có tour không rỗng; `TripPlan.status=no_feasible_plan`. H03 và H10 là hai bài kiểm tra này.
- `FEASIBLE`, tuyến rỗng: lịch rỗng hợp lệ nhưng chưa biết có tour hay không; `TripPlan.status=unknown`. Runner kiểm riêng hình học của lịch rỗng bằng bản sao có status chuẩn hóa và ghi `validation_scope=empty_route_only_status_normalized`; không sửa status của plan gốc, không chứng nhận không có tour.
- `MODEL_INVALID`, `INFEASIBLE`, `ERROR`, validator lỗi hoặc metadata sai: xem trường lỗi và log; không bỏ lượt ấy khỏi mẫu thống kê.

Ví dụ giới hạn cực nhỏ để thấy nhánh “chưa có nghiệm”:

```bash
.venv/bin/python -m experiments.cp_sat.run \
  --corpus verification/fixtures/hand_cases.json \
  --case H01 --configs baseline --seeds 0 --time-limit 0.000000001
```

Đây là kiểm tra cách báo trạng thái, không phải đo hiệu năng có ý nghĩa. Giới hạn rất nhỏ không cho phép gọi UNKNOWN là “bài toán không khả thi”. `unproven_at_limit` trong JSON đánh dấu trạng thái chưa chứng minh sau lượt chạy có giới hạn; bản thân tên trạng thái không xác định mọi nguyên nhân dừng.

Mã thoát của **runner nghiên cứu**: 0 nếu không phát hiện lỗi tính đúng, kể cả có FEASIBLE/UNKNOWN; 1 nếu có lỗi mô hình/validator/đối chiếu; lỗi đối số thường là 2. Vì vậy exit code 0 không có nghĩa mọi bài đã tối ưu. Mã thoát **main.py** khác: 0 thành công, 1 lỗi solver/validator, 2 lỗi đầu vào, 3 trạng thái `unknown`.

## 8. Chạy lại toàn bộ nghiên cứu

`experiments/cp_sat/PROTOCOL.md` ghi split và quy tắc chọn cấu hình trước khi đo. [Báo cáo kết quả](CP_SAT_KET_QUA_THUC_NGHIEM.md) liệt kê run thực tế, số lượt, thời hạn chính, ứng viên khóa trước holdout và các lệnh đúng của từng chặng. Khi chạy lại nguyên loạt, lấy các cấu hình/thời hạn/seed ở đó; bỏ `--output-dir` hoặc dùng tên thư mục mới để bảo toàn run cũ.

Thứ tự là: kiểm thử và H01/H06 → sinh/kiểm corpus → pilot baseline trên tuning → đối chiếu formulation với oracle → tuning từng yếu tố → khóa ứng viên → holdout nhiều seed → tạo bảng/biểu đồ → đọc cả ca lỗi/hết hạn để kết luận. Không chọn lại ứng viên dựa trên holdout rồi gọi cùng tập ấy là đánh giá giữ riêng.
