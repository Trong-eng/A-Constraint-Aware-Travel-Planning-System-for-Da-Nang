"""Collect public tourism records or replay a saved snapshot."""

import argparse
import json
from pathlib import Path
import sys

from .paths import DATA_DIR, REGISTRY_RULES
from .snapshot import capture_sources, publish, replay


def _decisions(path):
    if path:
        return json.loads(path.read_bytes())
    decisions = {}
    for key, filename in (("scope", "scope_decisions.json"), ("merges", "merge_decisions.json")):
        source = REGISTRY_RULES / filename
        if source.exists():
            decisions[key] = json.loads(source.read_bytes())
    return decisions


def main(argv=None):
    parser = argparse.ArgumentParser(description="Thu thập, đối chiếu và tái lập dữ liệu địa điểm Đà Nẵng.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--refresh", action="store_true", help="Thu lại cả hai nguồn công khai.")
    mode.add_argument("--snapshot", metavar="ID", help="Tái lập và kiểm tra snapshot đã lưu, hoặc dùng latest.")
    mode.add_argument("--from-raw", nargs=2, type=Path, metavar=("FANTASTICITY_JSON", "LOCAL_JSON"),
                      help="Công bố từ hai bản gốc thu riêng.")
    parser.add_argument("--output-dir", type=Path, default=DATA_DIR, help="Thư mục chứa các snapshot.")
    parser.add_argument("--decisions", type=Path, help="Thay bảng quyết định mặc định bằng JSON đã rà soát.")
    args = parser.parse_args(argv)
    if args.snapshot and args.decisions:
        parser.error("--snapshot dùng quyết định đã lưu trong snapshot.")
    try:
        if args.snapshot:
            manifest = replay(args.output_dir, args.snapshot)
        else:
            decisions = _decisions(args.decisions)
            if args.from_raw:
                map_raw, local_raw = args.from_raw
                sources = {"fantasticity": map_raw.read_bytes(), "local_attractions": local_raw.read_bytes()}
            else:
                sources = capture_sources()
            manifest = publish(args.output_dir, sources, decisions)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Snapshot: {error}", file=sys.stderr)
        return 1

    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
