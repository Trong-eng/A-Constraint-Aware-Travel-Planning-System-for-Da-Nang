"""Vẽ báo cáo benchmark đã lưu; cần matplotlib trong Python chạy script này."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path,
                        default=Path(__file__).resolve().parent / 'docs/experiments/benchmark')
    args = parser.parse_args()
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    summary = json.loads((args.data_dir / 'summary.json').read_text(encoding='utf-8'))
    groups = summary['by_size']
    positions = list(range(len(groups)))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), layout='constrained')
    axes[0].plot(positions, [g['median_elapsed_seconds'] for g in groups],
                 marker='o', color='#145DA0', label='Median planner call')
    axes[0].plot(positions, [g['median_solver_seconds'] for g in groups],
                 marker='s', linestyle='--', color='#E07A20', label='Median solver time')
    axes[0].set_yscale('log')
    axes[0].set_ylabel('Seconds (log scale)')
    axes[0].set_title('Runtime — one run per instance')
    axes[0].legend(fontsize=9)
    axes[0].grid(axis='y', alpha=0.2)
    bottom = [0] * len(groups)
    for status, color in [('OPTIMAL', '#228A75'), ('FEASIBLE', '#E0A526'), ('UNKNOWN', '#B84F54')]:
        counts = [g['solver_status_counts'].get(status, 0) for g in groups]
        axes[1].bar(positions, counts, bottom=bottom, color=color, label=status, width=0.65)
        bottom = [a + b for a, b in zip(bottom, counts)]
    axes[1].set_ylabel('Number of instances')
    axes[1].set_title('Solver proof status')
    axes[1].set_ylim(0, max(g['cases'] for g in groups) * 1.25)
    axes[1].legend(fontsize=9)
    for axis in axes:
        axis.set_xticks(positions, [str(g['size']) for g in groups])
        axis.set_xlabel('Number of candidate places')
    fig.suptitle(f"CP-SAT | 1 worker | {summary['metadata']['time_limit_seconds']:g}s limit | synthetic data",
                 fontsize=12)
    for suffix in ['png', 'svg']:
        fig.savefig(args.data_dir / f'benchmark.{suffix}', dpi=170)
    plt.close(fig)
    print(args.data_dir / 'benchmark.png')


if __name__ == '__main__':
    main()
