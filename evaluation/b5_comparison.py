"""Replay and pair the three archived evaluations of the locked B5 requests."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory

from evaluation.b5_greedy import load_greedy, validate_stored_plan
from evaluation.b5_hint_plots import write_comparison_plots
from evaluation.b5_metrics import summarize
from evaluation.b5_report import LABELS, _number, _write_csv, load_run


METHODS = {"baseline": "CP-SAT gốc", "hint": "CP-SAT + Greedy Hint", "greedy": "Greedy riêng"}
SIZES = ("small", "medium", "large")


def _read_solver(directory, config, cases):
    trials, info = load_run(directory, config=config)
    rows = {r["case_id"]: r for r in json.loads((directory / "rows.json").read_bytes())}
    parameters = {row["parameters"] for row in rows.values() if row.get("parameters")}
    if len(parameters) != 1:
        raise ValueError(f"{config}: các lượt chạy dùng thiết lập CP-SAT khác nhau.")
    info["parameters"] = parameters.pop()
    for trial in trials:
        case_id = trial["case_id"]
        row = rows[case_id]
        if trial["error"] or trial["metadata_errors"] or trial["status"] not in ("UNKNOWN", "FEASIBLE", "OPTIMAL"):
            raise ValueError(f"{case_id}: cần kiểm tra lỗi khi chạy {config}.")
        plan = row["plan"]
        if trial["has_solution"]:
            if not trial["nonempty"] and trial["status"] == "FEASIBLE":
                plan = dict(plan, status="no_feasible_plan")
            errors = validate_stored_plan(cases[case_id], plan)
            if errors != row["validation_errors"] or (not errors) != trial["validator_valid"]:
                raise ValueError(f"{case_id}: kết quả kiểm tra lại lịch khác bản lưu.")
        elif plan["stops"] or trial["checked"]:
            raise ValueError(f"{case_id}: trạng thái UNKNOWN nhưng có lịch.")
        trial["route"] = [stop["place_id"] for stop in plan["stops"]]
        trial["hint_seconds"] = row["metrics"]["hint_seconds"]
        if config == "hint":
            trial["initial_route"] = row["hint"]["route"]
        if (not math.isfinite(trial["hint_seconds"]) or trial["hint_seconds"] < 0
                or (config == "baseline" and trial["hint_seconds"] != 0)
                or trial["total_seconds"] is None or trial["solve_seconds"] is None
                or trial["solve_seconds"] + trial["hint_seconds"] > trial["total_seconds"] + 1e-6):
            raise ValueError(f"{case_id}: thời gian đo không nhất quán.")
    return trials, info


def _outcome(first, second):
    """Quality changes only make sense when both methods returned a valid visit."""
    a, b = first["feasible"], second["feasible"]
    if not a or not b:
        return "gained" if b else "lost" if a else "neither"
    if not first["quality_valid"] or not second["quality_valid"]:
        raise ValueError("Thiếu điểm để đối chiếu hai lịch hợp lệ.")
    return "higher" if second["Z"] > first["Z"] else "lower" if second["Z"] < first["Z"] else "equal"


def pair_trials(baseline, hint, greedy):
    paired = []
    for a, b, g in zip(baseline, hint, greedy, strict=True):
        keys = ("case_id", "seed", "group", "split", "n", "profile", "reward_mode")
        case_id = a["case_id"]
        if not all(a[k] == b[k] == g[k] for k in keys):
            raise ValueError(f"{case_id}: sai khóa ghép ca.")
        if g["route"] != b["initial_route"]:
            raise ValueError(f"{case_id}: Greedy chạy riêng cho tuyến khác lịch gợi ý.")
        scores = [t["Z"] for t in (a, b, g) if t["feasible"] and t["quality_valid"]]
        caps = [t["bound"] for t in (a, b) if t["bound"] is not None]
        optimal = next((t["Z"] for t in (a, b) if t["optimal"]), None)
        if (scores and caps and max(scores) > min(caps) + 1e-6) or (
                optimal is not None and max(scores) != optimal):
            raise ValueError(f"{case_id}: có lịch vượt cận trên hoặc mâu thuẫn với chứng nhận tối ưu.")
        row = {k: a[k] for k in keys}
        for name, trial in zip(METHODS, (a, b, g), strict=True):
            for key in ("status", "feasible", "U", "T", "Z", "gap_percent", "solve_seconds", "total_seconds"):
                row[f"{name}_{key}"] = trial[key]
        for k in ("U", "T", "Z"):
            row[f"delta_{k}"] = b[k] - a[k] if a["feasible"] and b["feasible"] else None
        row.update(hint_vs_baseline=_outcome(a, b), hint_vs_greedy=_outcome(g, b),
                   delta_total_seconds=b["total_seconds"] - a["total_seconds"],
                   hint_seconds=b["hint_seconds"], certified_Z=optimal)
        paired.append(row)
    if len({(r["case_id"], r["seed"]) for r in paired}) != len(paired):
        raise ValueError("Có lượt chạy bị lặp mã ca và seed.")
    return paired


def load_comparison(baseline_dir, hint_dir, greedy_dir):
    corpus_path = baseline_dir / "inputs.json"
    cases = {case["id"]: case for case in json.loads(corpus_path.read_bytes())["cases"]}
    runs, info = {}, {}
    for name, root in (("baseline", baseline_dir), ("hint", hint_dir)):
        runs[name], info[name] = _read_solver(root, name, cases)
    runs["greedy"], info["greedy"] = load_greedy(greedy_dir, corpus_path)
    for key in ("corpus_sha256", "python", "ortools", "platform", "logical_cpus"):
        if len({data[key] for data in info.values()}) != 1:
            raise ValueError(f"Các đợt đo khác nhau về {key}.")
    for key in ("source_sha256", "parameters"):
        if info["baseline"][key] != info["hint"][key]:
            raise ValueError(f"Hai đợt CP-SAT khác nhau về {key}.")
    return runs, info, pair_trials(**runs)


def method_summary(runs):
    rows = []
    for method, trials in runs.items():
        for summary in summarize(trials):
            if method == "greedy":
                # The heuristic has no proof mechanism. Missing is different from zero.
                summary.update(optimal_count=None, optimality_rate=None)
            rows.append({"method": method, **summary})
    return rows


def _fmt(value, digits=1):
    if value is None:
        return "—"
    result = _number(value, digits)
    return result.rstrip("0").rstrip(",") if digits else result


def _rate(count, runs):
    return f"{count}/{runs} ({_fmt(100 * count / runs, 2)}%)"


def _seconds(value):
    return f"{_fmt(value, 4)} s" if value is not None else "—"


def _overview(s):
    """Keep aggregate scores descriptive. Only compare Z across identical requests."""
    rows = [s[name, "all"] for name in METHODS]
    values = [
        ("Feasibility Rate · Có lịch", [_rate(r["feasible_count"], r["known_count"]) for r in rows]),
        ("Constraint Violations · Số lỗi", [f"{r['violations']} lỗi / {r['checked_count']} lịch" for r in rows]),
        ("Objective Value · Trung vị Z", [f"{_fmt(r['z_median'])} ({r['quality_count']} lịch)" for r in rows]),
        ("Optimality Gap · Trung vị", [f"{_fmt(r['gap_percent_median'], 2)}% ({r['gap_count']} lịch)"
                                       if r["gap_count"] else "—" for r in rows]),
        ("Optimality Rate · Đã chứng minh tối ưu",
         [_rate(r["optimal_count"], r["runs"]) if r["optimal_count"] is not None else "—" for r in rows]),
        ("Solving Time · Trung vị", [_seconds(r["solve_median_seconds"]) for r in rows]),
        ("P95 Latency · Toàn trình", [_seconds(r["p95_total_seconds"]) for r in rows]),
        ("Scalability · Tỷ lệ có lịch khi tăng quy mô",
         [" → ".join(f"{_fmt(100 * s[m, size]['feasibility_rate'])}%" for size in SIZES) for m in METHODS]),
    ]
    return ["| STT | Chỉ số | " + " | ".join(METHODS.values()) + " |",
            "| ---: | --- | ---: | ---: | ---: |",
            *(f"| {n} | {title} | " + " | ".join(cells) + " |"
              for n, (title, cells) in enumerate(values, 1))]


def _breakdown(s, dimensions):
    lines = ["| Nhóm | Phương pháp | Có lịch | Tối ưu | U | T (phút) | Gap | Giải (s) | P95 (s) |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for group in dimensions:
        for method, name in METHODS.items():
            r = s[method, group]
            opt = f"{r['optimal_count']}/{r['runs']}" if r["optimal_count"] is not None else "—"
            gap = f"{_fmt(r['gap_percent_median'], 2)}%" if r["gap_count"] else "—"
            lines.append(f"| {LABELS[group]} | {name} | {r['feasible_count']}/{r['runs']} | {opt} | "
                         f"{_fmt(r['u_median'])} | {_fmt(r['t_median'])} | {gap} | "
                         f"{_fmt(r['solve_median_seconds'], 4)} | {_fmt(r['p95_total_seconds'], 4)} |")
    return lines


def _comparison_text(pairs, key):
    results = Counter(p[key] for p in pairs)
    shared = sum(results[k] for k in ("higher", "equal", "lower"))
    return (f"Trong {shared} ca cả hai cùng có lịch, CP-SAT + Greedy Hint đạt điểm Z "
            f"**cao hơn ở {results['higher']} ca**, bằng ở {results['equal']} ca "
            f"và thấp hơn ở {results['lower']} ca.")


def _score_changes(pairs):
    matched = [p for p in pairs if p["delta_Z"] is not None]
    gains = sum(p["delta_U"] > 0 for p in matched)
    losses = sum(p["delta_U"] < 0 for p in matched)
    shorter = sum(p["delta_U"] == 0 and p["delta_T"] < 0 for p in matched)
    longer = sum(p["delta_U"] == 0 and p["delta_T"] > 0 for p in matched)
    return (f"- **Điểm tăng** ở {gains} ca nhờ có thêm điểm thưởng và {shorter} ca nhờ bớt phút đi đường "
            "khi điểm thưởng bằng nhau.\n"
            f"- **Điểm giảm** ở {losses} ca do ít điểm thưởng hơn và {longer} ca do đi đường lâu hơn "
            "khi điểm thưởng bằng nhau.")


def _matched_medians(pairs, group=None):
    data = [p for p in pairs if p["delta_Z"] is not None and (group is None or p["group"] == group)]
    if not data:
        return []
    lines = []
    for method in ("baseline", "hint"):
        cells = []
        for k in ("Z", "U", "T", "gap_percent"):
            numbers = [r[f"{method}_{k}"] for r in data if r[f"{method}_{k}"] is not None]
            cells.append(_fmt(median(numbers), 2) if numbers else "—")
        scope = LABELS[group] if group else "Cả ba nhóm"
        lines.append(f"| {scope} ({len(data)} ca) | {METHODS[method]} | " + " | ".join(cells) + " |")
    return lines


def _examples(pairs):
    """Choose the largest instance of each observed outcome, never a made-up itinerary."""
    labels = {"gained": "Có thêm lịch", "lost": "Mất lịch", "higher": "Điểm tăng", "lower": "Điểm giảm"}
    lines = ["| Tình huống | Mã ca | Số điểm ứng viên | CP-SAT gốc | CP-SAT + Greedy Hint |",
             "| --- | --- | ---: | --- | --- |"]

    def score(row, method):
        if not row[f"{method}_feasible"]:
            return row[f"{method}_status"]
        return f"U = {row[f'{method}_U']}, T = {row[f'{method}_T']} phút"

    for outcome, label in labels.items():
        examples = (p for p in pairs if p["hint_vs_baseline"] == outcome)
        p = max(examples, key=lambda x: x["n"], default=None)
        if p:
            lines.append(f"| {label} | `{p['case_id']}` | {p['n']} | {score(p, 'baseline')} | {score(p, 'hint')} |")
    if len(lines) == 2:
        return []
    return ["", "Mỗi dòng dưới đây lấy ca có nhiều điểm ứng viên nhất trong từng tình huống. "
            "Bạn có thể tìm lại mã ca trong [bảng đối chiếu](paired.csv).", "", *lines]


def _proof_example(pairs):
    example = next((p for p in pairs if p["baseline_status"] == "FEASIBLE"
                    and p["hint_status"] == "OPTIMAL" and p["delta_Z"] == 0), None)
    if example is None:
        return []
    return ["", f"> **Cùng điểm, khác mức chắc chắn.** Ở ca `{example['case_id']}`, hai cách đều đạt "
            f"{example['hint_U']} điểm thưởng và cần {example['hint_T']} phút đi đường. "
            "CP-SAT gốc hết 10 giây khi vẫn chưa loại trừ khả năng có lịch tốt hơn. "
            f"Khi có gợi ý Greedy, CP-SAT chứng minh được điểm này là tối ưu sau "
            f"{_fmt(example['hint_solve_seconds'], 2)} giây."]


def _markdown(summaries, pairs, info, figures):
    s = {(r["method"], r["value"]): r for r in summaries}
    a, b = s["baseline", "all"], s["hint", "all"]
    ha, hb = s["baseline", "holdout"], s["hint", "holdout"]
    outcomes = Counter(p["hint_vs_baseline"] for p in pairs)
    fewer_unknown = sum(p["baseline_status"] == "UNKNOWN" and p["hint_feasible"] for p in pairs)
    proofs_gained = sum(p["baseline_status"] != "OPTIMAL" and p["hint_status"] == "OPTIMAL" for p in pairs)
    proofs_lost = sum(p["baseline_status"] == "OPTIMAL" and p["hint_status"] != "OPTIMAL" for p in pairs)
    extra = b["feasible_count"] - a["feasible_count"]
    change = f"{'tăng' if extra > 0 else 'giảm'} {abs(extra)} ca" if extra else "giữ nguyên"
    known = [p for p in pairs if p["certified_Z"] is not None]
    greedy_matches = sum(p["greedy_Z"] == p["certified_Z"] for p in known)
    prep = median(p["hint_seconds"] for p in pairs)
    return "\n".join([
        "# Greedy giúp CP-SAT lập lịch tốt hơn đến đâu?",
        "",
        f"Trên cùng 300 yêu cầu, số ca có lịch hợp lệ **{change}** khi thêm gợi ý Greedy, "
        f"từ **{_fmt(100 * a['feasibility_rate'])}%** thành **{_fmt(100 * b['feasibility_rate'])}%**. "
        f"Riêng nhóm Large, CP-SAT gốc tìm được {s['baseline', 'large']['feasible_count']}/100 lịch, "
        f"còn bản có gợi ý tìm được {s['hint', 'large']['feasible_count']}/100. "
        f"Trong 300 ca, hai cách chứng minh được tối ưu lần lượt ở {a['optimal_count']} và {b['optimal_count']} ca.",
        "",
        "## Kết quả 8 chỉ số",
        "",
        "Hai cột CP-SAT dùng cùng bộ giải. Ở cột có gợi ý, Greedy xếp một lịch trước rồi CP-SAT tìm cách cải thiện. "
        "Cột Greedy riêng dừng ngay sau khi xếp lịch và kiểm tra kết quả.",
        "",
        *_overview(s),
        "",
        "- **Dòng 1 và 5** tính trên cả 300 yêu cầu. Lịch hợp lệ phải ghé ít nhất một nơi. "
        "Dòng 2 chỉ đếm lỗi trên lịch đã kiểm. Ca chưa có lời giải vẫn được tính vào thời gian chạy.",
        "- **Dòng 3 và 4** chỉ dùng các ca có số đo. Mỗi phương pháp có thể tìm được lịch cho những yêu cầu khác nhau, "
        "nên chỉ so điểm Z khi ghép đúng cùng một ca. Gap trung vị bằng 0% cho biết ít nhất một nửa số lịch được đo có gap bằng 0.",
        "- **Dấu —** ở cột Greedy có nghĩa là thuật toán này không tính cận trên và không tự chứng minh tối ưu.",
        "- **Dòng 6 và 7** đo bằng giây. Trung vị là mốc ở giữa khi xếp từ nhanh đến chậm. P95 là thời gian "
        "của lượt thứ 285 trong 300 lượt nếu xếp theo tổng thời gian xử lý.",
        "- **Dòng 8** đọc từ Small (5–10 điểm) qua Medium (11–30) đến Large (31–100). Mỗi nhóm có 100 yêu cầu.",
        "",
        "## Những ca nào thay đổi khi thêm gợi ý?",
        "",
        f"Trong {a['unknown_count']} ca CP-SAT gốc trả về `UNKNOWN`, có **{fewer_unknown} ca tìm được lịch** "
        f"khi thêm gợi ý. Số ca chỉ CP-SAT gốc tìm được lịch là {outcomes['lost']}. "
        f"Có {proofs_gained} ca mới chứng minh được tối ưu và {proofs_lost} ca trước đây đã chứng minh được "
        "nhưng lần này chưa chứng minh được.",
        "",
        f"![Số lịch hợp lệ và số lịch tối ưu trong mỗi nhóm]({figures[0]})",
        "",
        "Nhìn bên trái để biết khách có nhận được lịch hay không. Bên phải cho biết có bao nhiêu ca đã chắc chắn "
        "không còn lịch nào tốt hơn. Mỗi cặp cột cùng nhóm dùng đúng 100 yêu cầu như nhau.",
        *_proof_example(pairs),
        "",
        "## Chất lượng lịch và thời gian chờ",
        "",
        _comparison_text(pairs, "hint_vs_baseline") + " Ca chỉ một bên có lịch được tính riêng ở trên. "
        "Hai lịch cùng Z có thể khác tuyến.",
        "",
        _score_changes(pairs),
        "",
        "Để so sánh trên **cùng tập yêu cầu**, bảng sau chỉ lấy các ca mà cả hai cách đều trả được lịch. "
        "Mỗi cột ghi trung vị riêng. Hai dòng cuối tách riêng các ca Large trong tập này.",
        "",
        "| Phạm vi | Phương pháp | Z | U | T (phút) | Gap (%) |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
        *_matched_medians(pairs),
        *_matched_medians(pairs, "large"),
        "",
        f"![Điểm trên từng cặp lịch và thời gian toàn trình P95]({figures[1]})",
        "",
        "Bảng bên trái đếm số lần điểm Z thay đổi khi thêm gợi ý. Cột bên phải đo thời gian của toàn bộ lượt "
        "trong từng nhóm, gồm cả những lượt chưa có lịch.",
        "",
        f"**Thời gian tạo và gắn lịch gợi ý** có trung vị {_fmt(prep * 1000, 2)} mili giây. "
        "Đồng hồ 10 giây của CP-SAT chỉ bắt đầu sau bước này. P95 toàn trình tính cả chuẩn bị, dựng mô hình, "
        "gợi ý nếu có, giải, đọc và kiểm tra kết quả. Vì thế P95 có thể lớn hơn 10 giây.",
        "",
        "Điểm thưởng U càng cao càng tốt. Nếu U bằng nhau thì ưu tiên lịch có T phút di chuyển ít hơn. "
        "Với H là số phút của chuyến đi, điểm xếp lịch được tính bằng `Z = H × U − T`. "
        "Gap tương đối được tính bằng `100 × (cận trên − Z) / max(1, |Z|)` và có thể vượt 100%.",
        *_examples(pairs),
        "",
        "## Nếu chỉ dùng Greedy thì sao?",
        "",
        "Lịch Greedy chạy riêng trùng thứ tự địa điểm với lịch dùng làm gợi ý ở cả 300 ca. "
        + _comparison_text(pairs, "hint_vs_greedy"),
        "",
        f"Trong **{len(known)} ca** mà ít nhất một lượt CP-SAT đã chứng minh tối ưu, "
        f"Greedy chạy riêng đạt cùng điểm tối ưu ở **{greedy_matches} ca**. "
        "Đây là kết quả đối chiếu sau khi chạy. Bản thân Greedy không cung cấp bằng chứng tối ưu.",
        "",
        "## Chi tiết theo số địa điểm",
        "",
        "U, T, gap và thời gian giải đều là trung vị riêng của từng cột. P95 tính trên toàn bộ lượt trong nhóm. "
        "Thời gian giải của Greedy chỉ tính bước chọn và chèn địa điểm. Hai hàng CP-SAT chỉ tính bước tìm kiếm của bộ giải.",
        "",
        *_breakdown(s, SIZES),
        "",
        "## Kiểm tra trên 60 ca dành cho đánh giá cuối",
        "",
        f"Trên 60 ca này, CP-SAT gốc có **{ha['feasible_count']} lịch hợp lệ**, "
        f"CP-SAT + Greedy Hint có **{hb['feasible_count']}**. Số ca chứng minh được tối ưu lần lượt là "
        f"{ha['optimal_count']} và {hb['optimal_count']}.",
        "",
        _comparison_text([p for p in pairs if p["split"] == "holdout"], "hint_vs_baseline"),
        "",
        *_breakdown(s, ("tuning", "holdout")),
        "",
        "## Điều kiện đo và dữ liệu đối chiếu",
        "",
        "Cả ba phương pháp dùng bộ `b5-v1`, xuất phát và quay về Ga Đà Nẵng, cùng thứ tự ca và ma trận OSRM. "
        "Hai lượt CP-SAT dùng cùng mã nguồn, một luồng, seed 0 và tối đa 10 giây giải mỗi ca. "
        "Đợt đo giữ nguyên đầu vào B5 nên không gọi dự báo mưa hoặc đo thời gian tải bản đồ trên giao diện.",
        "",
        "Mỗi phương pháp chạy một lần trên mỗi yêu cầu. "
        f"CP-SAT gốc chạy ngày {info['baseline']['started_at_utc'][:10]}, "
        f"bản có gợi ý chạy ngày {info['hint']['started_at_utc'][:10]}, "
        f"với Python {info['baseline']['python']} và OR-Tools {info['baseline']['ortools']}. "
        "Chênh lệch nhỏ về thời gian có thể do tải máy. Kết quả theo giới hạn thời gian cũng có thể thay đổi khi chạy lại.",
        "",
        "- [300 ca ghép theo mã yêu cầu](paired.csv) có điểm, trạng thái và thời gian của từng phương pháp.",
        "- [900 lượt chạy](trials.csv) có cả danh sách địa điểm theo thứ tự ghé.",
        "- [Bảng tổng hợp](summary.csv) chia theo quy mô, kịch bản, tập tinh chỉnh và tập đánh giá cuối.",
        "- [Thông tin từng đợt chạy và SHA-256](runs.json) · [Cách chạy lại](../../README.md#so-sánh-greedy-và-cp-sat-trên-300-ca).",
        "",
    ])


def write_comparison(baseline_dir, hint_dir, greedy_dir, output_dir):
    if output_dir.exists():
        raise ValueError(f"Thư mục xuất đã tồn tại. Hãy dùng thư mục mới thay cho {output_dir}.")
    runs, info, pairs = load_comparison(baseline_dir, hint_dir, greedy_dir)
    summaries = method_summary(runs)
    trials = []
    for method, group in runs.items():
        for t in group:
            row = {k: v for k, v in t.items() if k != "initial_route"}
            row["method"] = method
            row["hint_seconds"] = t.get("hint_seconds")
            if method == "greedy":
                row["optimal"] = None
            trials.append(row)
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output_dir.parent) as tmp:
        stage = Path(tmp) / "report"
        stage.mkdir()
        _write_csv(stage / "summary.csv", summaries)
        _write_csv(stage / "trials.csv", trials)
        _write_csv(stage / "paired.csv", pairs)
        # Keep provenance in the report without duplicating the entire order of 300 IDs.
        archive = {name: {k: v for k, v in data.items() if k != "run_order"} for name, data in info.items()}
        (stage / "runs.json").write_text(json.dumps(archive, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        figures = write_comparison_plots(stage, runs["baseline"], runs["hint"])
        (stage / "report.md").write_text(_markdown(summaries, pairs, info, figures), encoding="utf-8")
        stage.rename(output_dir)
    return summaries


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "hint", "greedy", "output"):
        parser.add_argument(f"--{name}-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        write_comparison(**vars(args))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    print(f"Đã xuất báo cáo so sánh tại {args.output_dir / 'report.md'}.")


if __name__ == "__main__":
    main()
