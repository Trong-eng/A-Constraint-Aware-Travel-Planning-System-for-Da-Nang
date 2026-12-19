"""Bốn hình tổng hợp từ kết quả đánh giá B5 đã kiểm tra."""

import os
from pathlib import Path
import tempfile


_SIZES = {"small": "Small\n5–10 điểm", "medium": "Medium\n11–30 điểm", "large": "Large\n31–100 điểm"}
_PROFILES = {
    "relaxed": ("Ít ràng buộc", "#35668a", "o"),
    "time_windows": ("Khung giờ hẹp", "#008573", "^"),
    "budget_travel": ("Giới hạn vé và đi đường", "#bc6336", "s"),
    "combined": ("Ràng buộc kết hợp", "#785c98", "D"),
}
_BLUE, _TEAL, _RUST = "#35668a", "#008573", "#ad522c"


def _group_axis(ax, groups, ylabel, title):
    ax.set_xticks(range(len(groups)), [_SIZES[row["value"]] for row in groups])
    ax.set_ylabel(ylabel)
    ax.set_title(title)


def _bars(ax, groups, values, labels, color, *, percentage=False):
    maximum = 100 if percentage else max((v for v in values if v is not None), default=0)
    ax.set_ylim(0, max(1, maximum) * 1.32)
    if percentage:
        ax.set_yticks(range(0, 101, 20))
    elif maximum == 0:
        ax.set_yticks([0, 1])
    for x, (value, label) in enumerate(zip(values, labels, strict=True)):
        if value is not None:
            ax.bar(x, value, width=.58, color=color, zorder=2)
            if value == 0:
                ax.plot(x, 0, "_", markersize=15, color=color, clip_on=False)
        ax.annotate(label, (x, value or 0), xytext=(0, 6), textcoords="offset points",
                    ha="center", va="bottom", fontsize=10, linespacing=1.35)
    ax.set_xlim(-.65, len(groups) - .35)


def _rate_bars(ax, groups, count_key, rate_key, color, denominator="runs"):
    values = [row[rate_key] * 100 if row[rate_key] is not None else None for row in groups]
    labels = [f"{value:.1f}%\n{row[count_key]}/{row[denominator]} lượt" if value is not None else "Chưa có lượt"
              for row, value in zip(groups, values, strict=True)]
    _bars(ax, groups, values, labels, color, percentage=True)


def _scatter_axes(ax, ylabel, title):
    ax.set_xlabel("Số địa điểm trong ca")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.set_xlim(2, 103)
    ax.set_xticks([5, 10, 30, 50, 75, 100])
    ax.set_ylim(bottom=0)


def _feasibility(fig, axes, groups):
    from matplotlib.colors import LinearSegmentedColormap

    left, right = axes
    fig.suptitle("Tính khả thi và vi phạm ràng buộc theo quy mô")
    _group_axis(left, groups, "Tỷ lệ lượt chạy (%)", "Lịch hợp lệ có ít nhất một điểm ghé")
    _rate_bars(left, groups, "feasible_count", "feasibility_rate", _TEAL, "known_count")
    types = {"Giờ ghé": {"start", "last_admission", "duration", "closing"},
             "Ngân sách": {"budget"}, "Di chuyển": {"travel_limit", "arrival"},
             "Giờ về": {"deadline", "return_time"}}
    counts, labels = [], []
    for row in groups:
        codes = row["violation_counts"]
        known = [sum(codes.get(code, 0) for code in family) for family in types.values()]
        counts.append([*known, row["violations"] - sum(known)] if row["checked_count"] else [float("nan")] * 5)
        labels.append(f"{row['value'].title()}\nĐã kiểm {row['checked_count']}/{row['runs']}"
                      f"\n{row['affected_count']} lịch có lỗi")
    colors = LinearSegmentedColormap.from_list("violations", ["#eef5f3", "#bad8ce", "#266c5d"])
    colors.set_bad("#e8e8e8")
    maximum = max(1, max(row["violations"] for row in groups))
    right.imshow(counts, cmap=colors, vmin=0, vmax=maximum, aspect="auto", interpolation="nearest")
    right.grid(False)
    right.set_title("Số lần vi phạm theo loại")
    right.set_xticks(range(5), [*types, "Khác"], fontsize=9)
    right.set_yticks(range(len(groups)), labels, fontsize=9)
    right.set_xticks([i + .5 for i in range(4)], minor=True)
    right.set_yticks([i + .5 for i in range(len(groups) - 1)], minor=True)
    right.grid(which="minor", axis="both", color="white", linewidth=2)
    right.tick_params(which="minor", length=0)
    for y, values in enumerate(counts):
        for x, count in enumerate(values):
            label = str(count) if groups[y]["checked_count"] else "—"
            right.text(x, y, label, ha="center", va="center", fontsize=13,
                       color="white" if count > .72 * maximum else "#233a35")
    if any(row["checked_count"] == 0 for row in groups):
        right.set_xlabel("Dấu gạch biểu thị nhóm chưa có lịch được kiểm", fontsize=9)


def _objective(fig, axes, trials):
    fig.suptitle("Điểm thưởng và thời gian di chuyển của từng lịch hợp lệ")
    for ax, key, ylabel, title in [
        (axes[0], "U", "Tổng điểm thưởng U (điểm)", "Điểm thưởng theo số địa điểm"),
        (axes[1], "T", "Tổng di chuyển T (phút)", "Thời gian đi đường, gồm chiều về"),
    ]:
        _scatter_axes(ax, ylabel, title)
        for profile, (name, color, marker) in _PROFILES.items():
            subset = [t for t in trials if t["profile"] == profile]
            observed = [t for t in subset if t["quality_valid"] and t[key] is not None]
            ax.scatter([t["n"] for t in observed], [t[key] for t in observed], s=25, alpha=.7,
                       linewidths=.4, edgecolors="white", color=color, marker=marker,
                       label=f"{name} ({len(observed)}/{len(subset)})")
        if not any(t["quality_valid"] and t[key] is not None for t in trials):
            ax.text(.5, .55, "Chưa có lịch hợp lệ", transform=ax.transAxes, ha="center")
        ax.autoscale(axis="y")
        ax.set_ylim(bottom=0)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside lower center", ncols=2, frameon=False,
               title="Hồ sơ ràng buộc (lượt có số liệu / tổng lượt)")


def _gap_optimality(fig, axes, groups):
    left, right = axes
    fig.suptitle("Khoảng cách đến cận trên và tỷ lệ chứng minh tối ưu")
    _group_axis(left, groups, "Khoảng cách tương đối (%)", "Trung vị khoảng cách đến cận trên")
    values = [row["gap_percent_median"] for row in groups]
    labels = []
    for row, value in zip(groups, values, strict=True):
        gap = f"{value:.1f}%" if value is not None else "Chưa có số liệu"
        labels.append(f"{gap}\n{row['gap_count']}/{row['runs']} lượt")
    _bars(left, groups, values, labels, _BLUE)
    _group_axis(right, groups, "Tỷ lệ lượt chạy (%)", "Lượt có chứng nhận tối ưu hợp lệ")
    _rate_bars(right, groups, "optimal_count", "optimality_rate", _TEAL)


def _scalability(fig, axes, groups, trials):
    from matplotlib.patches import Patch

    left, right = axes
    fig.suptitle("Thời gian xử lý khi tăng số địa điểm")
    _scatter_axes(left, "Thời gian giải (giây)", "Từng lượt chạy")
    measured = [t for t in trials if t["solve_seconds"] is not None]
    left.scatter([t["n"] for t in measured], [t["solve_seconds"] for t in measured],
                 color=_BLUE, s=23, alpha=.6, edgecolors="white", linewidths=.4)
    left.autoscale(axis="y")
    left.set_ylim(bottom=0)
    left.set_xlabel(f"Số địa điểm trong ca\nCó thời gian giải ở {len(measured)}/{len(trials)} lượt")
    _group_axis(right, groups, "Thời gian (giây)", "Thời gian giải và độ trễ toàn lượt")
    legend_handles = []
    for key, count_key, label, color, offset in [
        ("solve_median_seconds", "solve_count", "Trung vị giải", _BLUE, -.19),
        ("p95_total_seconds", "latency_count", "P95 toàn lượt", _RUST, .19),
    ]:
        legend_handles.append(Patch(facecolor=color, label=label))
        for x, row in enumerate(groups):
            value = row[key]
            if value is not None:
                right.bar(x + offset, value, width=.32, color=color)
            note = f"{row[count_key]}/{row['runs']}" if value is not None else "Thiếu"
            right.annotate(note, (x + offset, value or 0), xytext=(0, 5), textcoords="offset points",
                           ha="center", fontsize=9)
    right.set_xlim(-.6, len(groups) - .4)
    right.set_ylim(bottom=0, top=max(.001, right.get_ylim()[1]) * 1.18)
    right.legend(handles=legend_handles, loc="upper left", frameon=False)
    right.set_xlabel("Nhãn trên cột ghi số lượt có số liệu / tổng lượt")


def write_plots(output_dir, trials, summaries) -> list[str]:
    """Save four PNG figures; missing measurements remain visible in their denominators."""
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cp-sat-matplotlib"))
    os.environ.setdefault("XDG_CACHE_HOME", str(Path(tempfile.gettempdir()) / "cp-sat-cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    by_size = {row["value"]: row for row in summaries if row["dimension"] == "group"}
    groups = [by_size[key] for key in _SIZES if key in by_size]
    settings = {"font.family": "DejaVu Sans", "font.size": 11, "axes.titlesize": 13,
                "axes.titlepad": 12, "axes.spines.top": False, "axes.spines.right": False,
                "axes.edgecolor": "#87949b", "axes.grid": True, "axes.grid.axis": "y",
                "axes.axisbelow": True, "grid.color": "#dfe5e8", "figure.titlesize": 17}
    figures = [
        ("feasibility-violations.png", _feasibility, (groups,)),
        ("objective.png", _objective, (trials,)),
        ("gap-optimality.png", _gap_optimality, (groups,)),
        ("scalability.png", _scalability, (groups, trials)),
    ]
    with plt.rc_context(settings):
        for name, draw, data in figures:
            fig, axes = plt.subplots(1, 2, figsize=(12, 5.1), layout="constrained")
            try:
                draw(fig, axes, *data)
                fig.savefig(Path(output_dir) / name, dpi=160)
            finally:
                plt.close(fig)
    return [name for name, _, _ in figures]
