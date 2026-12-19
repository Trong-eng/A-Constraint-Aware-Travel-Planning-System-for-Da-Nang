"""Compare baseline and Greedy-assisted CP-SAT on the same B5 requests."""

import os
from pathlib import Path
import tempfile

from evaluation.b5_metrics import summarize


_SIZES = {"small": "Small\n5–10 điểm", "medium": "Medium\n11–30 điểm", "large": "Large\n31–100 điểm"}
_BASE, _HINT = "#436484", "#007E71"
_INK, _MUTED, _RULE = "#182D44", "#52657B", "#DDE5ED"


def _paired_scores(baseline, hint):
    """Count higher, equal and lower hinted Z only on comparable pairs."""
    counts = {size: [0, 0, 0] for size in _SIZES}
    for a, b in zip(baseline, hint, strict=True):
        if any(a[key] != b[key] for key in ("case_id", "seed", "group")):
            raise ValueError("Hai lượt chạy phải cùng mã ca, seed và nhóm.")
        if all(t["feasible"] and t["quality_valid"] and t["Z"] is not None for t in (a, b)):
            index = 0 if b["Z"] > a["Z"] else 1 if b["Z"] == a["Z"] else 2
            counts[a["group"]][index] += 1
    return [*counts.values(), [sum(column) for column in zip(*counts.values())]]


def _heading(ax, title, description):
    ax.text(0, 1.145, title, transform=ax.transAxes, fontsize=14, weight="bold")
    ax.text(0, 1.045, description, transform=ax.transAxes, fontsize=11, color=_MUTED)


def _bars(ax, groups, field):
    seconds = field == "p95_total_seconds"
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=_RULE)
    ax.set_xticks(range(len(_SIZES)), _SIZES.values(), linespacing=1.45)
    ax.set_xlim(-.56, len(_SIZES) - .44)
    ax.spines["bottom"].set_color(_RULE)
    ax.tick_params(length=0, pad=8, colors=_MUTED)
    top = 0
    for results, offset, color in zip(groups, (-.18, .18), (_BASE, _HINT)):
        for i, size in enumerate(_SIZES):
            value = results.get(size, {}).get(field)
            label = "—"
            if value is not None:
                top = max(top, value if seconds else results[size]["runs"])
                label = f"{value:.3f}".replace(".", ",") if seconds else str(value)
                ax.bar(i + offset, value, width=.315, color=color)
            ax.annotate(label, (i + offset, value or 0), xytext=(0, 5), textcoords="offset points",
                        ha="center", va="bottom", color=color, weight="bold", fontsize=10.5)
    ax.set_ylim(0, 1.15 * (top or 1))
    if not seconds:
        from matplotlib.ticker import MaxNLocator
        ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))


def _score_matrix(ax, counts):
    """Print counts even for small changes that a stacked bar would hide."""
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    _heading(ax, "Điểm Z khi thêm Greedy", "Mỗi cặp gồm hai lịch hợp lệ cho cùng một yêu cầu.")
    positions = (.03, .31, .50, .69, .88)
    for i, label in enumerate(("Nhóm", "Số cặp", "Cao hơn", "Bằng", "Thấp hơn")):
        ax.text(positions[i], .92, label, ha="center" if i else "left", va="center",
                weight="bold", fontsize=11, color=_MUTED)
    ax.axhline(.83, color=_RULE)
    for i, (label, values) in enumerate(zip(("Small", "Medium", "Large", "Tổng"), counts, strict=True)):
        y = .73 - .20 * i
        n = sum(values)
        if i == 3:
            ax.axhspan(y - .1, y + .1, color="#EEF3F8")
        ax.text(positions[0], y, label, va="center", weight="bold" if i == 3 else "normal", fontsize=12)
        cells = (n, *values) if n else (0, "—", "—", "—")
        for x, value, color in zip(positions[1:], cells, (_INK, _HINT, _MUTED, "#AE4F2B")):
            ax.text(x, y, str(value), ha="center", va="center",
                    fontsize=13, weight="bold", color=color)
        ax.axhline(y - .1, color=_RULE)


def write_comparison_plots(output_dir, baseline, hint) -> list[str]:
    """Save two figures for matched B5 trials. The caller supplies the output directory."""
    os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "cp-sat-matplotlib"))
    os.environ.setdefault("XDG_CACHE_HOME", str(Path(tempfile.gettempdir()) / "cp-sat-cache"))
    import matplotlib
    matplotlib.use("Agg")
    from matplotlib import pyplot as plt
    from matplotlib.patches import Patch

    counts = _paired_scores(baseline, hint)
    groups = [{r["value"]: r for r in summarize(trials) if r["dimension"] == "group"}
              for trials in (baseline, hint)]
    names = ["coverage-optimality.png", "quality-latency.png"]
    legend = [Patch(color=_BASE, label="CP-SAT gốc"), Patch(color=_HINT, label="CP-SAT + Greedy Hint")]
    settings = {"font.family": "DejaVu Sans", "font.size": 11, "text.color": _INK,
                "axes.spines.top": False, "axes.spines.left": False, "axes.spines.right": False}
    with plt.rc_context(settings):
        for name, heading in zip(names, ("Số ca có lịch và số ca tối ưu", "Điểm xếp lịch và thời gian xử lý")):
            fig, (left, right) = plt.subplots(1, 2, figsize=(13, 5.3))
            try:
                fig.subplots_adjust(left=.055, right=.975, top=.705, bottom=.145, wspace=.17)
                fig.text(.055, .92, heading, size=19, weight="bold", va="center")
                fig.legend(handles=legend, frameon=False, ncols=2, loc="center right", bbox_to_anchor=(.985, .92))
                if name == names[0]:
                    _heading(left, "Có lịch hợp lệ", "Lịch ghé ít nhất một điểm và thỏa mọi ràng buộc.")
                    _heading(right, "Đã chứng minh tối ưu", "CP-SAT chứng minh không có lịch nào đạt điểm Z cao hơn.")
                    _bars(left, groups, "feasible_count")
                    _bars(right, groups, "optimal_count")
                else:
                    _score_matrix(left, counts)
                    _heading(right, "Thời gian xử lý P95 (giây)", "95% số lượt hoàn tất trong thời gian này.")
                    _bars(right, groups, "p95_total_seconds")
                fig.savefig(Path(output_dir) / name, dpi=150)
            finally:
                plt.close(fig)
    return names
