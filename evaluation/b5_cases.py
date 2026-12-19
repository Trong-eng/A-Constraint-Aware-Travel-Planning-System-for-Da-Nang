"""Generate and verify the frozen B5 benchmark from the saved Đà Nẵng OSRM data."""

import argparse
import hashlib
import json
from pathlib import Path
import random
import sys

from data_pipeline.paths import DATA_DIR
from data_pipeline.snapshot import replay
from evaluation.b5_scenarios import PROFILES, REWARD_TAGS, make_inputs, reward_histogram
from evaluation.b5_validation import find_witness, input_digest, verify_corpus
from travel_planner.plan import _load_dataset, _require_empty_directory, _save_directory
from travel_planner.solver_input import prepare_solver_input


VERSION = "b5-v1"
DEFAULT_SEED = 20261205
SNAPSHOT = "b4-8e2fba578efd72824581fe19"
VISIT_DATE = "2026-12-05"
ORIGIN = "origin-ga-da-nang"
CATALOG_SHA = "8bc4b49c9c4d0c0abafbf06c0a40e6f731d8d45ee287fe8482752734dbc99ddf"
LOCK = Path(__file__).parent / "fixtures" / "b5-v1-manifest.json"
GROUPS = {"small": (5, 10), "medium": (11, 30), "large": (31, 100)}


def load_references():
    """Replay the pinned snapshot and export directed travel times for each trip horizon."""
    manifest = replay(DATA_DIR, SNAPSHOT)
    enriched = DATA_DIR / "enriched"
    paths = enriched / "matrix.json", enriched / "dated" / VISIT_DATE / CATALOG_SHA / "catalog.json"
    matrix, catalog, version = _load_dataset(DATA_DIR, manifest, paths)
    if version["catalog_sha256"] != CATALOG_SHA:
        raise ValueError("SHA-256 của danh mục khác phiên bản B5 đã khóa.")
    references = {}
    for profile, settings in PROFILES.items():
        request = {"visit_date": VISIT_DATE, "origin_id": ORIGIN, "interests": [], **settings}
        references[profile] = prepare_solver_input(request, catalog, matrix, "osrm")
    source = {key: version[key] for key in
              ("snapshot_id", "places_sha256", "matrix_sha256", "catalog_sha256", "visit_data_sha256",
               "routing_graph")}
    return references, {**source, "visit_date": VISIT_DATE, "origin_id": ORIGIN, "method": "osrm"}


def _make_case(rng, reference, spec, used_hashes):
    template, population, travel = reference
    for _ in range(250):
        chosen = make_inputs(rng, population, spec["n"], spec["profile"], spec["reward_mode"])
        if chosen is None:
            break  # This population cannot satisfy the requested reward distribution.
        places, interests, narrowed = chosen
        nodes = [template["origin_id"], *(p["id"] for p in places)]
        case = {
            **spec, "method": "osrm", "request": {**template, "interests": interests}, "places": places,
            "travel_minutes": {src: {dst: travel[src][dst] for dst in nodes} for src in nodes},
            "narrowed_ids": narrowed, "reward_histogram": reward_histogram(places, interests),
        }
        digest = input_digest(case)
        if digest in used_hashes:
            continue
        witness = find_witness(case)
        if witness:
            used_hashes.add(digest)
            return {**case, "witness_route": witness}
    raise ValueError(f"{spec['id']}: không tạo được ca duy nhất có lịch minh chứng.")


def build_corpus(references, seed):
    rng = random.Random(seed)
    cases, input_hashes = [], set()
    profiles, modes = list(PROFILES), list(REWARD_TAGS)
    for group_index, (group, (lo, hi)) in enumerate(GROUPS.items()):
        for index in range(100):
            # Interleave scenarios while walking through all sizes in ascending order.
            rep, profile_index = divmod(index, len(profiles))
            n = lo + index * (hi - lo + 1) // 100
            profile = profiles[profile_index]
            mode = modes[(rep + profile_index + group_index) % len(modes)]
            split = "holdout" if (rep + profile_index + group_index) % 5 == 0 else "tuning"
            spec = {"id": f"B5-{group}-{index + 1:03}", "group": group, "n": n,
                    "profile": profile, "reward_mode": mode, "split": split}
            cases.append(_make_case(rng, references[profile], spec, input_hashes))
    return {"schema_version": 1, "version": VERSION, "seed": seed, "cases": cases}


def _corpus_bytes(corpus):
    return (json.dumps(corpus, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode()


def _make_manifest(corpus, raw, source):
    cases = corpus["cases"]
    smoke = []
    for group in GROUPS:
        for profile in PROFILES:
            tuning = sorted((c for c in cases if c["group"] == group and c["profile"] == profile
                             and c["split"] == "tuning"), key=lambda c: (c["n"], c["id"]))
            smoke.append(tuning[len(tuning) // 2]["id"])
    fields = ("id", "group", "n", "profile", "reward_mode", "split", "reward_histogram")
    return {
        "version": VERSION, "schema_version": 1, "seed": corpus["seed"], "source": source,
        "corpus_sha256": hashlib.sha256(raw).hexdigest(), "smoke_case_ids": smoke,
        "cases": [{key: c[key] for key in fields} for c in cases],
    }


def _checked_manifest(corpus, raw, references, source):
    if (corpus["schema_version"] != 1 or corpus["version"] != VERSION
            or type(corpus["seed"]) is not int):
        raise ValueError("Phiên bản hoặc seed của corpus B5 không hợp lệ.")
    verify_corpus(corpus["cases"], references)
    manifest = _make_manifest(corpus, raw, source)
    if corpus["seed"] == DEFAULT_SEED and manifest != json.loads(LOCK.read_bytes()):
        raise ValueError("Bộ ca khác manifest chuẩn b5-v1 đã khóa trong repo.")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--output-dir", type=Path, help="Thư mục mới hoặc trống để xuất bộ ca.")
    mode.add_argument("--verify-dir", type=Path, help="Đọc lại và kiểm chứng corpus cùng manifest đã xuất.")
    parser.add_argument("--seed", type=int, help=f"Seed sinh ca, mặc định {DEFAULT_SEED}.")
    args = parser.parse_args(argv)
    if args.verify_dir and args.seed is not None:
        parser.error("--verify-dir đọc seed từ corpus đã lưu.")
    try:
        if args.output_dir:
            _require_empty_directory(args.output_dir)
        references, source = load_references()
        if args.verify_dir:
            raw = (args.verify_dir / "corpus.json").read_bytes()
            manifest = _checked_manifest(json.loads(raw), raw, references, source)
            if manifest != json.loads((args.verify_dir / "manifest.json").read_bytes()):
                raise ValueError("Manifest không khớp corpus hoặc nguồn OSRM.")
        else:
            seed = DEFAULT_SEED if args.seed is None else args.seed
            corpus = build_corpus(references, seed)
            raw = _corpus_bytes(corpus)
            manifest = _checked_manifest(corpus, raw, references, source)
            encoded = json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
            _save_directory(args.output_dir, {"corpus.json": raw, "manifest.json": encoded.encode()})
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"Lỗi bộ ca B5: {error}", file=sys.stderr)
        return 1
    print(f"{VERSION} · 300/300 lịch minh chứng hợp lệ · SHA-256 {manifest['corpus_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
