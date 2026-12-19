"""Build the official B5 baseline report from a completed, archived runner output."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

from evaluation.b5_metrics import _route_scores, make_trial, summarize
from evaluation.b5_plots import write_plots


LOCK = Path(__file__).parent / "fixtures" / "b5-v1-manifest.json"
ORDER_SEED = 20261115
LABELS = {
    "all": "Toàn bộ", "tuning": "Tinh chỉnh", "holdout": "Đánh giá cuối",
    "small": "Small", "medium": "Medium", "large": "Large",
    "relaxed": "Lịch thoáng", "time_windows": "Chặt về giờ ghé",
    "budget_travel": "Chặt về tiền và đi đường", "combined": "Nhiều ràng buộc",
}


def _check_trial(row, case, number, run_dir, *, config="baseline"):
    case_id = case["id"]
    trial_id = f"{number:03d}-{case_id}-{config}-s0"
    if (row["trial_id"] != trial_id or row["config"] != config or row["seed"] != 0
            or row["time_limit_seconds"] != 10
            or row["known_nonempty_feasible"] is not True or not case["witness_route"]
            or any(row[k] != case[k] for k in ("split", "group", "n"))):
        raise ValueError(f"{case_id}: tham số hoặc thuộc tính ca khác hồ sơ B5.")
    if row["status"] != "ERROR":
        params = dict(line.split(": ", 1) for line in row["parameters"].splitlines())
        if (float(params["max_time_in_seconds"]) != 10 or params["num_search_workers"] != "1"
                or params.get("num_workers", "0") not in ("0", "1") or params["random_seed"] != "0"
                or params["linearization_level"] != "1"
                or (config == "baseline" and row.get("hint") is not None)):
            raise ValueError(f"{case_id}: thiết lập solver khác cấu hình {config}.")
        if config == "hint":
            hint = row.get("hint") or {}
            route = hint.get("route")
            if (hint.get("valid") is not True or not isinstance(route, list)
                    or hint.get("fallback_empty") != (not route)
                    or len(set(route)) != len(route)
                    or not set(route).issubset(p["id"] for p in case["places"])
                    or _route_scores(case, route) != (hint["utility"], hint["travel_minutes"], hint["objective"])):
                raise ValueError(f"{case_id}: thiếu hoặc sai lịch gợi ý Greedy.")
    archive = run_dir / "trials"
    if (json.loads((archive / f"{trial_id}.json").read_bytes()) != row
            or (archive / f"{trial_id}.log").stat().st_size == 0):
        raise ValueError(f"{trial_id}: bản lưu từng lượt khác rows.json hoặc nhật ký trống.")


def load_run(run_dir, *, config="baseline"):
    """Validate a frozen B5 archive. Callers must explicitly opt into the hint protocol."""
    expected_configs = {"baseline": {}, "hint": {"hint": True}}
    if config not in expected_configs:
        raise ValueError(f"Cấu hình ngoài giao thức B5: {config}")
    lock = json.loads(LOCK.read_bytes())
    manifest = json.loads((run_dir / "manifest.json").read_bytes())
    raw_inputs = (run_dir / "inputs.json").read_bytes()
    corpus_sha = hashlib.sha256(raw_inputs).hexdigest()
    if corpus_sha != lock["corpus_sha256"] or corpus_sha != manifest["corpus_sha256"]:
        raise ValueError("SHA-256 của đầu vào khác corpus b5-v1 đã khóa.")
    if (manifest.get("trials") != 300 or not manifest.get("finished_at_utc")
            or manifest["configs"] != {config: expected_configs[config]} or manifest["time_limit_seconds"] != 10
            or manifest["order_seed"] != ORDER_SEED or manifest.get("oracle_seconds") != 0):
        raise ValueError(f"Cần đợt {config} hoàn tất đủ 300 lượt theo giao thức B5.")
    cases = {c["id"]: c for c in json.loads(raw_inputs)["cases"]}
    order = [[c["id"], config, 0] for c in lock["cases"]]
    random.Random(ORDER_SEED).shuffle(order)
    raw_rows = (run_dir / "rows.json").read_bytes()
    rows = json.loads(raw_rows)
    observed = [[r["case_id"], r["config"], r["seed"]] for r in rows]
    if manifest["run_order"] != order or observed != order:
        raise ValueError("Danh sách ca, seed hoặc thứ tự 300 lượt khác giao thức đã khóa.")
    trials = {}
    for number, row in enumerate(rows, 1):
        case = cases[row["case_id"]]
        _check_trial(row, case, number, run_dir, config=config)
        trials[case["id"]] = make_trial(case, row)
    for name in ("travel_planner/solver.py", "evaluation/cp_sat/run.py", "travel_planner/validator.py",
                 "travel_planner/models.py", "travel_planner/greedy_hint.py"):
        archived_hash = hashlib.sha256((run_dir / "sources" / name).read_bytes()).hexdigest()
        if archived_hash != manifest["source_sha256"][name]:
            raise ValueError(f"SHA-256 của mã nguồn lưu trữ không khớp: {name}")
    environment = (run_dir / "environment.txt").read_text(encoding="utf-8").splitlines()
    if f"ortools=={manifest['ortools']}" not in environment:
        raise ValueError("Phiên bản OR-Tools trong môi trường lưu trữ khác manifest.")
    info = {k: manifest[k] for k in ("run_id", "python", "ortools", "platform", "logical_cpus",
                                      "started_at_utc", "finished_at_utc", "source_sha256")}
    info.update(corpus_sha256=corpus_sha, rows_sha256=hashlib.sha256(raw_rows).hexdigest())
    return [trials[c["id"]] for c in lock["cases"]], info


def _write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: json.dumps(value, sort_keys=True, ensure_ascii=False)
                             if isinstance(value, (dict, list)) else value for key, value in row.items()})


def _number(value, precision=0):
    return f"{value:,.{precision}f}".translate(str.maketrans(",.", ".,"))


def _ratio(count, total):
    return f"{count}/{total} ({_number(100 * count / total, 1)}%)"


def _stat(value, observations, precision=2):
    return "— (0)" if value is None else f"{_number(value, precision)} ({observations})"


def _metric_overview(rows):
    total = rows["all"]
    groups = [rows[name] for name in ("small", "medium", "large")]

    def measured(value, unit="", digits=1):
        if value is None:
            return "—"
        return _number(value, digits).rstrip("0").rstrip(",") + unit

    def rate(row):
        return measured(100 * row["feasibility_rate"], "%")

    rates = " → ".join(rate(row) for row in groups)
    times = " → ".join(measured(row["solve_median_seconds"], digits=4) for row in groups)
    return [
        "## Kết quả 8 chỉ số sau khi chạy CP-SAT",
        "",
        "Đợt chạy `b5-v1` dùng cấu hình gốc (`baseline`), chưa dùng gợi ý Greedy hoặc dự báo mưa. "
        "Mỗi ca có tối đa 10 giây để giải.",
        "",
        "| STT | Chỉ số | Kết quả | Cách đọc |",
        "| ---: | --- | --- | --- |",
        f"| 1 | Feasibility Rate | **{rate(total)}** | {total['feasible_count']}/{total['known_count']} ca "
        "có lịch hợp lệ ghé ít nhất một nơi. |",
        f"| 2 | Constraint Violations | **{total['violations']} lỗi** | Đã kiểm {total['checked_count']} lịch. "
        f"Còn {total['unchecked_count']} ca chưa kiểm được. |",
        f"| 3 | Objective Value | **Z trung vị = {measured(total['z_median'])}** | Trên {total['quality_count']} lịch, "
        f"trung vị điểm thưởng U là {measured(total['u_median'])}, "
        f"trung vị thời gian đi đường T là {measured(total['t_median'], ' phút')}. |",
        f"| 4 | Optimality Gap | **{measured(total['gap_percent_median'], '%', 2)}** | "
        f"Trung vị của tỷ lệ chênh lệch giữa điểm Z và cận trên, tính trên {total['gap_count']} lịch có đủ số liệu. |",
        f"| 5 | Optimality Rate | **{measured(100 * total['optimality_rate'], '%')}** | "
        f"CP-SAT chứng minh được lịch tốt nhất cho {total['optimal_count']}/{total['runs']} ca. |",
        f"| 6 | Solving Time | **{measured(total['solve_median_seconds'], ' giây', 4)}** | "
        f"Thời gian giải trung vị của {total['solve_count']} lượt, chưa tính chuẩn bị và kiểm tra lịch. |",
        f"| 7 | P95 Latency | **{measured(total['p95_total_seconds'], ' giây', 4)}** | "
        f"95% trong {total['latency_count']} lượt xử lý xong trong khoảng thời gian này, kể cả chuẩn bị và kiểm tra lịch. |",
        f"| 8 | Scalability | **{rates}** | Tỷ lệ có lịch theo thứ tự Small → Medium → Large. "
        f"Thời gian giải trung vị tương ứng là {times} giây. |",
        "",
        "**Trung vị** là giá trị ở giữa khi xếp các số từ nhỏ đến lớn. "
        "Ở dòng 3, mỗi số Z, U và T được lấy trung vị riêng. Vì các ca có thời lượng chuyến đi khác nhau, "
        "chỉ dùng Z để so sánh các lịch của cùng một yêu cầu.",
        "",
        "Xem [kết quả từng ca](trials.csv), [bảng tổng hợp theo nhóm](summary.csv) hoặc "
        "[so sánh 8 chỉ số với CP-SAT có gợi ý Greedy và Greedy chạy riêng](../b5-v1-comparison/report.md).",
    ]


def _reading_guide(trials, summaries, figures):
    rows = {row["value"]: row for row in summaries}
    total, medium, large = rows["all"], rows["medium"], rows["large"]
    statuses = Counter(t["status"] for t in trials)
    lines = [
        "# CP-SAT lập lịch du lịch Đà Nẵng ra sao trong 10 giây?",
        "",
        f"Trong 300 ca thử nghiệm B5, CP-SAT tìm được lịch hợp lệ cho **{total['feasible_count']} ca "
        f"({_number(100 * total['feasibility_rate'])}%)**. Trong số đó, **{total['optimal_count']} lịch** "
        f"đã được chứng minh là tốt nhất, tương đương **{_number(100 * total['optimality_rate'])}%** tổng số ca. "
        f"Bộ kiểm tra ghi nhận **{total['violations']} lỗi** trong {total['checked_count']} lịch đã kiểm.",
        "",
        *_metric_overview(rows),
        "",
        "## CP-SAT trả về những trạng thái nào?",
        "",
        "Mỗi **ca** là một yêu cầu du lịch. CP-SAT chọn nơi ghé và xếp lịch đi từ Ga Đà Nẵng rồi về lại ga. "
        "Mỗi nhóm có 100 ca. **Small** cho chọn trong 5–10 địa điểm, **Medium** có 11–30 và **Large** có 31–100. "
        "Ví dụ, một ca có 8 nơi để chọn nhưng khách có thể chỉ ghé 3 nơi.",
        "",
        "| Kết quả của bộ giải | Số ca | Ý nghĩa |",
        "| --- | ---: | --- |",
        f"| `OPTIMAL` | {statuses['OPTIMAL']} | Đã tìm được lịch và chứng minh không có lịch nào đạt điểm cao hơn. |",
        f"| `FEASIBLE` | {statuses['FEASIBLE']} | Đã tìm được lịch nhưng chưa biết có lịch tốt hơn hay không. |",
        f"| `UNKNOWN` | {statuses['UNKNOWN']} | Hết 10 giây mà chưa tìm được lịch, dù trước đó mỗi ca đều đã được kiểm tra là có lời giải. |",
    ]
    for status, count in sorted(statuses.items()):
        if status not in {"OPTIMAL", "FEASIBLE", "UNKNOWN"}:
            lines.append(f"| `{status}` | {count} | Xem chi tiết lượt chạy trong [trials.csv](trials.csv). |")
    lines.extend([
        "",
        "## Hình 1. Tìm được bao nhiêu lịch? Có lịch nào vi phạm yêu cầu?",
        "",
        f"![Tỷ lệ có lịch hợp lệ ở bên trái và số lần vi phạm từng loại ở bên phải]({figures[0]})",
        "",
        "- **Bên trái**, mỗi cột đại diện cho 100 ca. Cột càng cao thì càng nhiều ca có lịch ghé ít nhất một nơi "
        "và đáp ứng mọi yêu cầu. Đọc từ trái sang phải, tỷ lệ lần lượt là "
        f"**{rows['small']['feasible_count']}%** (Small), **{medium['feasible_count']}%** (Medium) và "
        f"**{large['feasible_count']}%** (Large).",
        "- **Bên phải**, chọn một hàng theo nhóm rồi đọc ngang. Mỗi ô đếm số lần vi phạm một loại yêu cầu. "
        "Ví dụ, ô ở hàng Large và cột “Ngân sách” đếm số lần tiền vé vượt mức khách cho phép.",
        "",
        f"> **Ở hàng Large**, con số {large['violations']} lỗi chỉ áp dụng cho {large['checked_count']} lịch đã kiểm. "
        f"Còn {large['unknown_count']} ca hết giờ mà chưa có lịch để kiểm.",
        "",
        "## Hình 2. Lịch đạt bao nhiêu điểm thưởng và khách mất bao lâu để đi đường?",
        "",
        f"![Mỗi lịch có một điểm trên đồ thị điểm thưởng và một điểm trên đồ thị số phút đi đường]({figures[1]})",
        "",
        f"Mỗi bên biểu diễn **{total['quality_count']} lịch có số liệu**. Chọn một ký hiệu, nhìn xuống trục ngang "
        "để biết số nơi có thể chọn, rồi nhìn sang trục đứng để đọc kết quả. Các ký hiệu có thể chồng lên nhau.",
        "",
        "- **Bên trái**, ký hiệu càng cao thì tổng điểm thưởng **U** càng lớn. Mỗi nơi ghé được 1 điểm, "
        "cộng 1 điểm cho mỗi thẻ trùng sở thích. Ví dụ, ghé 3 nơi và có 2 nơi cùng khớp sở thích văn hóa thì được 5 điểm.",
        "- **Bên phải**, ký hiệu càng thấp thì khách càng ít phải đi đường. **T** tính số phút di chuyển kể cả chặng về ga, "
        "loại trừ thời gian chờ và tham quan. Khi hai lịch của cùng một ca có cùng U, CP-SAT ưu tiên lịch có T nhỏ hơn.",
        "",
        "**Mỗi màu và hình dạng ứng với một kịch bản.** Cùng một màu có thể bao gồm cả ba trường hợp "
        "phân bố điểm thưởng (`uniform`, `common`, `rare`). "
        f"Ở chú thích hình tròn, `{rows['relaxed']['quality_count']}/{rows['relaxed']['runs']}` nghĩa là "
        f"trong {rows['relaxed']['runs']} ca lịch thoáng, có {rows['relaxed']['quality_count']} ca đủ số liệu để vẽ.",
        "",
        "| Ký hiệu | Kịch bản | Điều dễ thấy ở hình bên phải |",
        "| --- | --- | --- |",
        "| Tròn xanh dương | Lịch thoáng | Khách có thể dành nhiều thời gian đi đường vì đề không đặt giới hạn riêng. |",
        "| Tam giác xanh lá | Khung giờ hẹp | Khách phải ghé đúng khung giờ, nhưng tổng số phút trên xe có thể khác nhau. |",
        "| Vuông cam | Giới hạn tiền vé và đi đường | Các ô vuông đều ở mức 60 phút trở xuống. |",
        "| Thoi tím | Nhiều ràng buộc kết hợp | Các hình thoi đều ở mức 90 phút trở xuống. |",
    ])
    # The locked B5 corpus has exactly one case at x=100. Its result can change on replay.
    example = next((t for t in trials if t["n"] == 100 and t["quality_valid"]), None)
    if example:
        lines.extend([
            "",
            f"> **Hình thoi tím ngoài cùng bên phải** ở cả hai đồ thị là ca `{example['case_id']}`. "
            f"Đọc tại mốc 100 địa điểm, ta thấy lịch đạt **{example['U']} điểm thưởng** ở hình trái và cần "
            f"**{example['T']} phút đi đường** ở hình phải. Có thể tra lại ca này trong [trials.csv](trials.csv).",
        ])
    lines.extend([
        "",
        "## Hình 3. Đã tìm được lịch rồi, làm sao biết còn lịch tốt hơn?",
        "",
        f"![Khoảng cách tới cận trên của các lịch có số liệu và tỷ lệ chứng minh tối ưu trên toàn nhóm]({figures[2]})",
        "",
        "**Nhìn bên phải trước.** Cột xanh lá càng cao thì càng nhiều ca đã được chứng minh tối ưu. "
        f"Trong {large['feasible_count']} lịch hợp lệ của nhóm Large ở Hình 1, CP-SAT chứng minh được "
        f"{large['optimal_count']} lịch là tốt nhất. Cột này ghi **{large['optimal_count']}%** vì nhóm Large có 100 ca.",
        "",
        "**Bên trái**, cột xanh dương càng thấp thì bộ giải càng tiến gần đến việc chứng minh tối ưu. "
        "Để so sánh hai lịch, CP-SAT tính **điểm xếp lịch Z** từ điểm thưởng và số phút đi đường. "
        "Giả sử lịch hiện tại đạt 100 điểm và bộ giải đã chứng minh rằng không lịch nào vượt quá 120 điểm. "
        "Mốc 120 gọi là **cận trên**. Chênh lệch so với 100 là 20%, gọi là **gap**.",
        "",
        "Để vẽ một cột bên trái, ta xếp các gap trong nhóm từ nhỏ đến lớn rồi lấy giá trị ở giữa (**trung vị**). "
        "Ca chưa có lịch sẽ không có gap.",
    ])
    if medium["gap_percent_median"] == 0 and medium["optimal_count"] < medium["runs"]:
        zeros = sum(t["group"] == "medium" and t["gap_percent"] == 0 for t in trials)
        lines.extend([
            "",
            f"**Vì sao Medium có gap 0% mà chỉ {medium['optimal_count']}% số ca được chứng minh tối ưu?** "
            f"Trong {medium['gap_count']} ca có số liệu, {zeros} ca có gap bằng 0. "
            f"Vì hơn một nửa các giá trị bằng 0 nên giá trị ở giữa cũng bằng 0. Hình bên phải xét cả {medium['runs']} ca.",
        ])
    gaps = sorted((t for t in trials if t["group"] == "large" and t["gap_percent"] is not None),
                  key=lambda t: t["gap_percent"])
    if len(gaps) % 2 and large["gap_percent_median"] > 0:
        middle = len(gaps) // 2
        trial = gaps[middle]
        gap = _number(trial["gap_percent"], 1)
        lines.extend([
            "",
            f"> **Con số {gap}% ở nhóm Large đến từ đâu?** Sau khi xếp {len(gaps)} ca theo gap, "
            f"ca thứ {middle + 1} là `{trial['case_id']}`. Lịch đạt **{_number(trial['Z'])} điểm**, "
            f"còn cận trên là **{_number(trial['bound'])} điểm**. "
            f"Tính `({_number(trial['bound'])} − {_number(trial['Z'])}) / {_number(trial['Z'])} × 100` "
            f"ta được {gap}%. Cận trên còn rất cao, nhưng chưa có bằng chứng rằng có lịch tốt hơn đến mức đó.",
        ])
    lines.extend([
        "",
        "## Hình 4. Khi có thêm địa điểm để chọn, bộ giải mất bao lâu?",
        "",
        f"![Thời gian giải của từng ca và hai mốc thời gian tính theo nhóm]({figures[3]})",
        "",
        "**Bên trái**, mỗi chấm là một lượt chạy. Càng sang phải, bộ giải càng có nhiều nơi để chọn. "
        "Càng lên cao, bộ giải càng mất nhiều giây. Dải chấm gần 10 giây gồm cả những ca đã có lịch "
        "nhưng chưa chứng minh được tối ưu và những ca chưa tìm được lịch.",
        "",
        "**Bên phải**, đọc chiều cao hai cột theo đơn vị giây. Nhãn `100/100` cho biết cả 100 lượt đều đo được "
        "thời gian, kể cả các lượt hết giờ.",
        "",
        "- **Cột xanh dương** là thời gian giải ở giữa khi xếp các lượt từ nhanh đến chậm (trung vị).",
        "- **Cột cam** là mốc mà 95 trong 100 lượt đã xử lý xong (P95). Đồng hồ tính cả thời gian chuẩn bị dữ liệu "
        "trong bộ nhớ, dựng bài toán, lấy kết quả và kiểm tra lịch. Vì vậy, cột cam có thể vượt 10 giây.",
    ])
    if medium["solve_median_seconds"] is not None and medium["p95_total_seconds"] is not None:
        median = _number(medium["solve_median_seconds"], 3)
        p95 = _number(medium["p95_total_seconds"], 3)
        lines.extend([
            "",
            f"> **Ở nhóm Medium**, một nửa số lượt mất khoảng **{median} giây trở xuống** để giải. "
            f"Nếu xếp 100 lượt theo tổng thời gian xử lý từ nhanh đến chậm, lượt thứ 95 mất **{p95} giây**. "
            "Hai cột đo hai mốc khác nhau nên không thể lấy hiệu của chúng để tính thời gian kiểm tra lịch.",
        ])
    if rows["small"]["solve_median_seconds"] is not None and large["solve_median_seconds"] is not None:
        lines.extend([
            "",
            f"**So sánh hai cột xanh ở Small và Large.** Thời gian giải trung vị ở Small là "
            f"**{_number(rows['small']['solve_median_seconds'] * 1000, 1)} mili giây** nên cột gần như chìm vào trục ngang. "
            f"Ở Large, mốc này là **{_number(large['solve_median_seconds'], 3)} giây**.",
        ])
        if total["unknown_count"]:
            lines[-1] += (f" Nhóm Large chiếm **{large['unknown_count']}/{total['unknown_count']} ca** "
                          "hết giờ mà chưa tìm được lịch.")
    return lines


def _markdown(trials, summaries, info, figures):
    total = next(row for row in summaries if row["dimension"] == "all")
    lines = _reading_guide(trials, summaries, figures)
    lines.extend([
        "",
        "## Bảng tra cứu số liệu",
        "",
        "Các bảng dưới đây chia cùng 300 ca theo ba cách. Đọc theo **mục đích** (tinh chỉnh hoặc đánh giá cuối), "
        "**quy mô** (Small, Medium, Large) hoặc **kịch bản** (bốn dòng cuối). Mỗi ca xuất hiện một lần trong mỗi cách chia.",
        "",
        "### Số lịch hợp lệ, số ca tối ưu và số lỗi",
        "",
        "Hai tỷ lệ đều tính trên toàn bộ số ca của dòng đó. Lịch hợp lệ phải ghé ít nhất một nơi. "
        "Để được tính là tối ưu, lịch còn phải qua kiểm tra điểm số và có bằng chứng rằng không thể đạt điểm cao hơn.",
        "",
        "| Tập ca | Có lịch hợp lệ | Chứng minh tối ưu | Lịch đã kiểm | Lượt chưa kiểm | Lỗi ràng buộc / lịch bị ảnh hưởng | Lỗi thực thi |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in summaries:
        lines.append(f"| {LABELS[row['value']]} | {_ratio(row['feasible_count'], row['runs'])} | "
                     f"{_ratio(row['optimal_count'], row['runs'])} | {row['checked_count']} | "
                     f"{row['unchecked_count']} | {row['violations']} / {row['affected_count']} | {row['error_count']} |")
    if total["violation_counts"]:
        lines.extend(["", "| Mã lỗi khi kiểm tra lịch | Số lần | Số lịch |", "| --- | ---: | ---: |"])
        for code, count in sorted(total["violation_counts"].items()):
            lines.append(f"| `{code}` | {count} | {total['violation_affected'][code]} |")
    lines.extend([
        "", f"Có {total['metadata_error_count']} lượt bị sai lệch khi đối chiếu điểm số hoặc bằng chứng tối ưu.",
        "", "### Điểm thưởng, thời gian đi đường và khoảng cách tới cận trên", "",
        "Mỗi ô ghi **trung vị (số lượt có dữ liệu)**. Ví dụ, `8,0 (51)` nghĩa là 51 lượt có dữ liệu và "
        "giá trị ở giữa là 8. Mỗi cột được tính riêng nên các giá trị trên cùng một dòng có thể thuộc các lịch khác nhau.",
        "",
        "| Tập ca | Z (điểm xếp lịch) | U (điểm thưởng) | T (phút) | Gap tuyệt đối (điểm Z) | Gap tương đối (%) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for row in summaries:
        lines.append(f"| {LABELS[row['value']]} | {_stat(row['z_median'], row['quality_count'], 1)} | "
                     f"{_stat(row['u_median'], row['quality_count'], 1)} | "
                     f"{_stat(row['t_median'], row['quality_count'], 1)} | "
                     f"{_stat(row['gap_absolute_median'], row['gap_count'])} | "
                     f"{_stat(row['gap_percent_median'], row['gap_count'])} |")
    lines.extend([
        "",
        "Để đối chiếu một ca trong [trials.csv](trials.csv), dùng các công thức sau.",
        "",
        "- **Điểm xếp lịch** `Z = (H + 1) × U − T`. H là số phút từ lúc xuất phát đến hạn về ga. "
        "Công thức ưu tiên tổng điểm thưởng U, sau đó ưu tiên ít phút di chuyển T hơn. Chỉ so sánh Z cho cùng một đề bài.",
        "- **Gap tuyệt đối** bằng `B − Z`, với B là cận trên. **Gap tương đối** bằng `100 × (B − Z) / max(1, |Z|)` "
        "và có thể vượt 100%.",
        "- Khi chưa tìm được lịch, các ô U, T, Z và gap để trống dù đã có cận trên. "
        "Nếu bộ giải xác nhận một lịch rỗng thì U, T và Z đều bằng 0. Bảng chỉ dùng lịch qua kiểm tra và có điểm số nhất quán.",
        "", "### Thời gian xử lý", "",
        "Số trong ngoặc là số lượt đo được, gồm cả lượt hết giờ hoặc gặp lỗi nếu có ghi thời gian. "
        "P95 là giá trị ở vị trí `0,95 × số lượt` làm tròn lên khi xếp thời gian từ ngắn đến dài. "
        "Phép đo toàn trình bỏ qua việc đọc, ghi tệp và tra cứu tuyến đường qua OSRM.",
        "", "| Tập ca | Trung vị thời gian giải (giây) | P95 toàn trình (giây) |",
        "| --- | ---: | ---: |",
    ])
    for row in summaries:
        lines.append(f"| {LABELS[row['value']]} | {_stat(row['solve_median_seconds'], row['solve_count'], 4)} | "
                     f"{_stat(row['p95_total_seconds'], row['latency_count'], 4)} |")
    lines.extend([
        "", "## Thông tin để chạy lại và đối chiếu", "",
        "Đợt chạy dùng bộ đề `b5-v1` với cấu hình gốc `baseline`. Cả 300 ca chạy lần lượt, mỗi ca dùng một "
        f"luồng giải, giới hạn 10 giây, seed của bộ giải là 0 và seed xáo thứ tự là {ORDER_SEED}. "
        "Có 240 ca để tinh chỉnh và 60 ca để đánh giá cuối. Khi so sánh hai phương pháp, hãy ghép đúng mã ca "
        "và seed trên cùng bộ đề. Mã SHA-256 bên dưới giúp kiểm tra các tệp có giống nhau hay không.",
        "", f"- Môi trường đo dùng Python {info['python']}, OR-Tools {info['ortools']}, "
        f"{info['platform']} với {info['logical_cpus']} CPU logic.",
        f"- Đợt `{info['run_id']}` chạy từ `{info['started_at_utc']}` đến `{info['finished_at_utc']}` (UTC).",
        f"- SHA-256 của corpus là `{info['corpus_sha256']}`.",
        f"- SHA-256 của kết quả thô `rows.json` là `{info['rows_sha256']}`.",
        f"- SHA-256 của bộ giải là `{info['source_sha256']['travel_planner/solver.py']}`.",
        "", "Các số liệu đầy đủ theo tập, quy mô và kịch bản nằm trong [summary.csv](summary.csv). "
        "Quy trình chạy lại được ghi trong [hướng dẫn evaluation](../../README.md#đánh-giá-baseline-trên-300-ca).",
    ])
    return "\n".join(lines) + "\n"


def write_report(run_dir, output_dir):
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise ValueError(f"Thư mục xuất phải mới hoặc trống: {output_dir}")
    trials, info = load_run(run_dir)
    summaries = summarize(trials)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir.parent) as temporary:
        staged = Path(temporary) / "report"
        staged.mkdir()
        _write_csv(staged / "trials.csv", trials)
        _write_csv(staged / "summary.csv", summaries)
        figures = write_plots(staged, trials, summaries)
        (staged / "report.md").write_text(_markdown(trials, summaries, info, figures), encoding="utf-8")
        staged.rename(output_dir)
    return summaries


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        write_report(args.run_dir, args.output_dir)
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Lỗi báo cáo B5: {error}", file=sys.stderr)
        return 1
    print(f"Đã xuất báo cáo baseline 300 ca vào {args.output_dir}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
