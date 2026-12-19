"""Publish complete acquisitions atomically and replay saved snapshots offline."""

from collections import Counter
import csv
import fcntl
import hashlib
from importlib import import_module
from io import StringIO
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from .registry import build_registry


RAW_PATHS = {
    "fantasticity": "raw/fantasticity.json",
    "local_attractions": "raw/local-attractions.json",
}
ID_PATTERN = r"b4-[a-f0-9]{24}"
FORMAT_VERSION = 1


def _digest(content):
    return hashlib.sha256(content).hexdigest()


def _json(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _decode_source(source, raw):
    return import_module(f".sources.{source}", __package__).decode(raw)


def capture_sources():
    captures = {}
    for source in reversed(RAW_PATHS):
        adapter = import_module(f".sources.{source}", __package__)
        try:
            captures[source] = adapter.capture()
        except (OSError, RuntimeError, ValueError) as error:
            raise ValueError(f"{source}: {error}") from error
    return captures


def _table(rows):
    text = StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=[
        "source", "source_id", "name", "url", "area", "address",
        "status", "place_id", "reason", "evidence", "candidates", "coordinate_note",
    ])
    writer.writeheader()
    for row in rows:
        writer.writerow({
            **row, "evidence": json.dumps(row["evidence"], ensure_ascii=False),
            "candidates": json.dumps(row["candidates"], ensure_ascii=False),
        })
    return text.getvalue().encode("utf-8")


def _build(sources, decisions, identity_input):
    records = {}
    metadata = {}
    input_files = {
        RAW_PATHS[source]: sources[source] for source in RAW_PATHS
    }
    input_files["review.json"] = _json(decisions)
    input_files["identities-before.json"] = _json(identity_input)
    for source in RAW_PATHS:
        try:
            meta, rows = _decode_source(source, sources[source])
            total = meta.get("reported_total")
            if type(total) is not int or total <= 0 or len(rows) != total:
                raise ValueError(f"đã thu {len(rows)}/{total} bản ghi nguồn báo.")
        except (KeyError, TypeError, RuntimeError, ValueError) as error:
            raise ValueError(f"{source}: {error}") from error
        records[source] = rows
        metadata[source] = {**meta, "records": len(rows), "raw_file": RAW_PATHS[source]}

    result = build_registry(records, decisions, identity_input)
    reconciliation = result["reconciliation"]
    if len(reconciliation) != sum(len(rows) for rows in records.values()):
        raise ValueError("Bảng đối chiếu không có đủ bản ghi nguồn.")
    input_hashes = {path: _digest(content) for path, content in input_files.items()}
    snapshot_id = "b4-" + _digest(_json({"format": FORMAT_VERSION, "inputs": input_hashes}))[:24]
    outputs = {
        "places.json": _json(result["places"]),
        "reconciliation.csv": _table(reconciliation),
        "identities.json": _json(result["identities"]),
    }
    counts = Counter(row["status"] for row in reconciliation)
    if counts["kept"] != len(result["places"]):
        raise ValueError("Danh sách hợp nhất không khớp số mục giữ trong bảng đối chiếu.")
    statuses = ("kept", "merged", "out_of_scope", "needs_review")
    for source, meta in metadata.items():
        source_counts = Counter(row["status"] for row in reconciliation if row["source"] == source)
        meta["reconciliation"] = {status: source_counts[status] for status in statuses}
    manifest = {
        "snapshot_id": snapshot_id,
        "format": FORMAT_VERSION,
        "sources": metadata,
        "source_records": len(reconciliation),
        "places": len(result["places"]),
        "reconciliation": {status: counts[status] for status in statuses},
        "inputs_sha256": input_hashes,
        "outputs_sha256": {path: _digest(content) for path, content in outputs.items()},
    }
    return manifest, {**input_files, **outputs, "manifest.json": _json(manifest)}


def _snapshot_dir(root, snapshot_id):
    if snapshot_id == "latest":
        snapshot_id = (root / "LATEST").read_text(encoding="utf-8").strip()
    if not re.fullmatch(ID_PATTERN, snapshot_id):
        raise ValueError(f"Mã snapshot không hợp lệ: {snapshot_id!r}")
    return root / "snapshots" / snapshot_id


def replay(root, snapshot_id):
    """Rebuild and compare all saved outputs without reaching the network."""
    folder = _snapshot_dir(root, snapshot_id)
    saved_manifest = json.loads((folder / "manifest.json").read_bytes())
    if saved_manifest.get("format") != FORMAT_VERSION:
        raise ValueError(f"Phiên bản snapshot chưa được hỗ trợ: {saved_manifest.get('format')!r}")
    sources = {source: (folder / path).read_bytes() for source, path in RAW_PATHS.items()}
    manifest, expected = _build(
        sources,
        json.loads((folder / "review.json").read_bytes()),
        json.loads((folder / "identities-before.json").read_bytes()),
    )
    if manifest["snapshot_id"] != folder.name:
        raise ValueError("Mã snapshot không khớp dữ liệu gốc hoặc quyết định đã lưu.")
    for path, content in expected.items():
        if (folder / path).read_bytes() != content:
            raise ValueError(f"Nội dung tái lập không khớp {path}.")
    return manifest


def publish(root, sources, decisions, *, prepare=None):
    """Make a complete snapshot current after any caller preparation succeeds."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / ".publish.lock").open("a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        identities = {}
        if (root / "LATEST").exists():
            previous = _snapshot_dir(root, "latest")
            previous_manifest = json.loads((previous / "manifest.json").read_bytes())
            previous_hashes = previous_manifest["inputs_sha256"]
            same_sources = all(previous_hashes[path] == _digest(sources[src]) for src, path in RAW_PATHS.items())
            if (previous_manifest.get("format") == FORMAT_VERSION and same_sources
                    and previous_hashes["review.json"] == _digest(_json(decisions))):
                manifest = replay(root, previous.name)
                if prepare is not None:
                    prepare(manifest)
                return manifest
            previous_ids = (previous / "identities.json").read_bytes()
            if _digest(previous_ids) != previous_manifest["outputs_sha256"]["identities.json"]:
                raise ValueError("Tệp danh tính của snapshot gần nhất đã thay đổi.")
            identities = json.loads(previous_ids)

        manifest, files = _build(sources, decisions, identities)
        snapshot_id = manifest["snapshot_id"]
        destination = _snapshot_dir(root, snapshot_id)
        destination.parent.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=root, prefix=".publish-") as staging_path:
            folder = Path(staging_path)
            staged = folder / "snapshot"
            for path, content in files.items():
                target = staged / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
            if destination.exists():
                replay(root, snapshot_id)
            else:
                os.rename(staged, destination)
            if prepare is not None:
                prepare(manifest)
            pointer = folder / "LATEST"
            pointer.write_text(snapshot_id + "\n", encoding="utf-8")
            os.replace(pointer, root / "LATEST")
        return manifest
