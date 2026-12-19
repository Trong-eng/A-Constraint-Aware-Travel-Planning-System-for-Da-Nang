"""Tạo bảng và biểu đồ từ số liệu thô; không gọi lại solver hay sửa số liệu."""

import argparse
from collections import defaultdict
import csv
import hashlib
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import statistics
import tempfile


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _stats(values, prefix):
    values = [value for value in values if _finite(value)]
    return {
        f"{prefix}_observations": len(values),
        f"{prefix}_median": statistics.median(values) if values else None,
        f"{prefix}_min": min(values) if values else None,
        f"{prefix}_max": max(values) if values else None,
    }


def _bad_row(row):
    assessment = row.get("oracle_assessment", {})
    return bool(row.get("error") or row.get("validation_errors") or row.get("metadata_errors")
                or row.get("status") in ("ERROR", "MODEL_INVALID", "INFEASIBLE")
                or (assessment and assessment.get("conclusion") not in
                    ("optimal_match", "no_solution", "unresolved_empty", "suboptimal_feasible")))


def summarize(rows: list[dict]) -> list[dict]:
    groups = defaultdict(list)
    for row in rows:
        groups[row["config"]].append(row)
    summaries = []
    for config, runs in sorted(groups.items()):
        known = [row for row in runs if row.get("known_nonempty_feasible") is True]
        summary = {
            "config": config, "runs": len(runs),
            "validator_passes": sum(row.get("validator_valid") is True for row in runs),
            "exact_optimal": sum(row.get("exact_optimal") is True and not _bad_row(row) for row in runs),
            "feasible": sum(row.get("status") == "FEASIBLE" for row in runs),
            "unknown": sum(row.get("status") == "UNKNOWN" for row in runs),
            "errors": sum(_bad_row(row) for row in runs),
            "nonempty": sum(row.get("nonempty") is True for row in runs),
            "known_nonempty_runs": len(known),
            "known_empty_only_runs": sum(row.get("known_nonempty_feasible") is False for row in runs),
            "unknown_feasibility_runs": sum(row.get("known_nonempty_feasible") is None for row in runs),
            "first_nonempty_successes": sum(_finite(row.get("first_nonempty_seconds")) for row in known),
        }
        summary.update(_stats([row.get("metrics", {}).get("total_seconds") for row in runs], "total_seconds"))
        summary.update(_stats([row.get("metrics", {}).get("solve_seconds") for row in runs], "solve_seconds"))
        summary.update(_stats([row.get("first_nonempty_seconds") for row in known], "first_nonempty_seconds"))
        summary.update(_stats([row.get("first_nonempty_total_seconds") for row in known], "first_nonempty_total_seconds"))
        summary.update(_stats([row.get("proof_seconds") for row in runs
                               if row.get("exact_optimal") and not _bad_row(row)], "proof_seconds"))
        gap_stats = _stats([row.get("gap_absolute") for row in runs], "gap")
        summary.update(gap_stats)
        summaries.append(summary)
    return summaries


def event_series(row: dict, key: str) -> tuple[list[float], list[float]]:
    """Step samples; do not invent incumbent=0 before the first real solution.

    Bound-only events are retained. A gap exists only after both an incumbent
    and a finite upper bound have been observed. Curves end at the final event
    or at solve_seconds, whichever is later, without extrapolating to the limit.
    """
    times, values = [], []
    incumbent = bound = None
    incumbent_metrics = {"U": None, "T": None}
    for event in sorted(row.get("events", []), key=lambda e: e["time_seconds"]):
        time = event["time_seconds"]
        if _finite(event.get("Z")) and (incumbent is None or event["Z"] > incumbent):
            incumbent = event["Z"]
            incumbent_metrics = {name: event.get(name) for name in ("U", "T")}
        if _finite(event.get("bound")):
            bound = event["bound"] if bound is None else min(bound, event["bound"])
        if key == "gap_absolute":
            value = bound - incumbent if incumbent is not None and bound is not None else None
        elif key == "Z":
            value = incumbent if _finite(event.get("Z")) else None
        elif key == "bound":
            value = bound if _finite(event.get("bound")) else None
        elif key in ("U", "T"):
            value = incumbent_metrics[key] if _finite(event.get(key)) else None
        else:
            value = event.get(key)
        if _finite(time) and _finite(value):
            times.append(time)
            values.append(value)
    terminal = row.get("metrics", {}).get("solve_seconds")
    if times and _finite(terminal) and terminal > times[-1]:
        times.append(terminal)
        values.append(values[-1])
    return times, values


def _number(value):
    return "—" if value is None else f"{value:.4g}" if isinstance(value, float) else str(value)


def write_tables(run_dir: Path, rows: list[dict], summaries: list[dict]) -> None:
    with (run_dir / "summary.csv").open("w", newline="", encoding="utf-8") as stream:
        if summaries:
            writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
            writer.writeheader()
            writer.writerows(summaries)
    lines = ["# Tổng hợp thực nghiệm CP-SAT", "",
             "Bảng được tạo từ `rows.json`; giữ mọi lượt lỗi/hết hạn. Không lấy trung bình Z giữa các bài.", "",
             "| Cấu hình | Lượt | Validator | Exact OPTIMAL | FEASIBLE | UNKNOWN | Lỗi | Tổng giây median [min,max] | Lịch không rỗng đầu tiên: đạt/biết có lịch |",
             "|---|---:|---:|---:|---:|---:|---:|---|---:|"]
    for s in summaries:
        latency = f"{_number(s['total_seconds_median'])} [{_number(s['total_seconds_min'])}, {_number(s['total_seconds_max'])}]"
        lines.append(f"| {s['config']} | {s['runs']} | {s['validator_passes']} | {s['exact_optimal']} | "
                     f"{s['feasible']} | {s['unknown']} | {s['errors']} | {latency} | "
                     f"{s['first_nonempty_successes']}/{s['known_nonempty_runs']} |")
    lines += ["", "`Exact OPTIMAL` theo kiểm tra của runner. Thời gian chứng minh chỉ có ở các lượt chứng minh được; "
              "đọc cùng tỷ lệ thành công. `summary.csv` chứa số quan sát, median, min/max cho tổng thời gian, "
              "solve, lịch đầu tiên và proof. Chi phí tiền xử lý/hint nằm trong tổng thời gian; I/O kết quả và oracle không nằm trong đó.",
              "Gap tuyệt đối trong CSV là mô tả phân bố; không dùng nó làm thước xếp hạng chất lượng giữa các bài có H khác nhau. "
              "Muốn so cấu hình, đối chiếu U/T/Z và gap trên cùng bài ở bảng từng lượt.",
              "", "## Kết quả từng lượt", "",
              "| Bài | Cấu hình | Seed | Status | U | T | Z | B | Gap | Tổng giây |",
              "|---|---|---:|---|---:|---:|---:|---:|---:|---:|"]
    for row in sorted(rows, key=lambda r: (r["case_id"], r["config"], r["seed"])):
        lines.append("| " + " | ".join(map(_number, [row["case_id"], row["config"], row["seed"], row.get("status"),
                     row.get("U"), row.get("T"), row.get("Z"), row.get("bound"), row.get("gap_absolute"),
                     row.get("metrics", {}).get("total_seconds")])) + " |")
    lines += ["", "## Cách đọc biểu đồ", "",
              "Trong `curves/`, mỗi bài có PNG và SVG. Mỗi cấu hình dùng seed nhỏ nhất có trong lượt chạy, ghi trên chú giải. "
              "L là nghiệm tốt nhất, B là cận trên; phần chưa có nghiệm được để trống. Cận có thể đổi giữa hai nghiệm. "
              "Đồ thị dùng L=max nghiệm đã thấy và B=min cận đã thấy; U/T đi cùng incumbent đó. "
              "Callback trễ từ worker khác không làm đường best-so-far lùi lại; số liệu thô vẫn giữ nguyên. "
              "Trục thời gian tính từ trước lệnh solve; đây không phải thời gian từ lúc người dùng gửi yêu cầu. "
              "Đường dừng ở thời điểm solver kết thúc; không kéo dài giả tới time limit. "
              "U và T có trục riêng; không gộp hai đơn vị. Gap=(B−L), không tồn tại trước khi có cả hai.", ""]
    (run_dir / "summary.md").write_text("\n".join(lines), encoding="utf-8")


def plot_curves(run_dir: Path, rows: list[dict]) -> list[str]:
    # Avoid writing matplotlib caches outside the authorized workspace/tmpdir.
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cp-sat-matplotlib"))
    os.environ.setdefault("XDG_CACHE_HOME", str(Path(tempfile.gettempdir()) / "cp-sat-cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    curve_dir = run_dir / "curves"
    curve_dir.mkdir(exist_ok=True)
    by_case = defaultdict(dict)
    for row in rows:
        selected = by_case[row["case_id"]].get(row["config"])
        if selected is None or row["seed"] < selected["seed"]:
            by_case[row["case_id"]][row["config"]] = row
    outputs = []
    for case_id, configs in sorted(by_case.items()):
        fig, axes = plt.subplots(2, 2, figsize=(13, 8), sharex=True, constrained_layout=True)
        ax_z, ax_u, ax_t, ax_gap = axes.flat
        for index, (config, row) in enumerate(sorted(configs.items())):
            color = f"C{index % 10}"
            label = f"{config} (seed {row['seed']})"
            for ax, key, style, legend in [(ax_z, "Z", "-", label + " L"),
                                          (ax_z, "bound", "--", label + " B"),
                                          (ax_u, "U", "-", label),
                                          (ax_t, "T", "-", label),
                                          (ax_gap, "gap_absolute", "-", label)]:
                x, y = event_series(row, key)
                if x:
                    ax.step(x, y, where="post", color=color, linestyle=style,
                            linewidth=1.5, label=legend)
        for ax, title, ylabel in [(ax_z, "Nghiệm L và cận trên B", "Z"),
                                  (ax_u, "Tiện ích của incumbent", "U"),
                                  (ax_t, "Di chuyển của incumbent", "T (phút)"),
                                  (ax_gap, "Khoảng cách cận − nghiệm", "B − L")]:
            ax.set_title(title)
            ax.set_ylabel(ylabel)
            ax.set_xlabel("Giây từ trước solve")
            ax.grid(alpha=.25)
            ax.set_xlim(left=0)
            if not ax.lines:
                ax.text(.5, .5, "Chưa có quan sát phù hợp", transform=ax.transAxes, ha="center")
        handles, labels = ax_z.get_legend_handles_labels()
        if handles:
            fig.legend(handles, labels, loc="outside lower center", ncol=4, fontsize=8)
        fig.suptitle(f"{case_id} — dữ liệu thực nghiệm; seed nhỏ nhất mỗi cấu hình")
        for extension in ("png", "svg"):
            path = curve_dir / f"{case_id}.{extension}"
            fig.savefig(path, dpi=150)
            outputs.append(str(path.relative_to(run_dir)))
        plt.close(fig)
    return outputs


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = json.loads((args.run_dir / "manifest.json").read_text())
    rows = json.loads((args.run_dir / "rows.json").read_text())
    if not isinstance(rows, list):
        raise ValueError("rows.json must be a list")
    summaries = summarize(rows)
    write_tables(args.run_dir, rows, summaries)
    plots = plot_curves(args.run_dir, rows)
    (args.run_dir / "report_manifest.json").write_text(json.dumps({
        "source_run": manifest.get("run_id", args.run_dir.name), "rows": len(rows),
        "report_source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "rows_sha256": hashlib.sha256((args.run_dir / "rows.json").read_bytes()).hexdigest(),
        "matplotlib_version": version("matplotlib"),
        "plots": plots, "note": "Derived artifacts only; raw manifest and rows are unchanged.",
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.run_dir}: {len(rows)} lượt; {len(summaries)} cấu hình; {len(plots)} biểu đồ.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
