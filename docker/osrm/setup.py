"""Build and serve the pinned B4 road graph with Docker."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit


HERE = Path(__file__).resolve().parent
METADATA = HERE / "road-graph.json"
OSMIUM = "danang-b4-osmium:1.18.0"
CONTAINER = "danang-b4-osrm"
GRAPH = "danang-car-mld"
BASE = "danang"
THREADS = "4"


def run(*args, capture=False):
    return subprocess.run(args, check=True, capture_output=capture, text=True)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_sha256(path, expected):
    observed = sha256(path)
    if observed != expected:
        raise ValueError(f"{path.name} SHA-256 mismatch (expected {expected}, received {observed})")


def mount(source, target, *, readonly=False):
    suffix = ",readonly" if readonly else ""
    return f"type=bind,source={source},target={target}{suffix}"


def source_pbf(cache, metadata):
    url = metadata["source_url"]
    destination = cache / Path(urlsplit(url).path).name
    if destination.exists():
        verify_sha256(destination, metadata["source_sha256"])
        return destination

    with TemporaryDirectory(prefix=".download-", dir=cache) as temporary:
        downloaded = Path(temporary) / destination.name
        run("curl", "--fail", "--show-error", "--location", "--retry", "3", "--output", str(downloaded), url)
        verify_sha256(downloaded, metadata["source_sha256"])
        downloaded.replace(destination)
    return destination


def graph_ready(graph, metadata):
    if not graph.exists():
        return False
    marker = graph / METADATA.name
    if not marker.is_file() or json.loads(marker.read_text()) != metadata:
        raise ValueError(f"{graph} belongs to a different or incomplete build. Choose a fresh --cache.")
    if not (graph / f"{BASE}.osrm.mldgr").is_file():
        raise ValueError(f"{graph} is missing its MLD graph. Choose a fresh --cache.")
    verify_sha256(graph / f"{BASE}.osm.pbf", metadata["extract_sha256"])
    return True


def prepare(cache, metadata):
    graph = cache / GRAPH
    if graph_ready(graph, metadata):
        print(f"Using {graph}")
        return
    pbf = source_pbf(cache, metadata)
    image = metadata["osrm_image"]
    run("docker", "build", "--tag", OSMIUM, "--file", str(HERE / "Dockerfile.osmium"), str(HERE))
    version = run(
        "docker", "run", "--rm", "--network", "none", image, "osrm-routed", "--version", capture=True
    ).stdout.strip()
    profile_path = metadata["routing_profile_path"]
    profile_hash = run(
        "docker", "run", "--rm", "--network", "none", image, "sha256sum", profile_path, capture=True
    ).stdout.split()[0]
    if version != metadata["osrm_version"] or profile_hash != metadata["routing_profile_sha256"]:
        raise ValueError("OSRM image version or car profile hash differs from road-graph.json")

    with TemporaryDirectory(prefix=".graph-", dir=cache) as temporary:
        staging = Path(temporary)
        data_mount = mount(staging, "/data")
        bbox = ",".join(map(str, metadata["bbox"]))
        run(
            "docker", "run", "--rm", "--network", "none",
            "--mount", mount(pbf, "/source.osm.pbf", readonly=True), "--mount", data_mount, OSMIUM,
            "extract", "--strategy", metadata["clip_strategy"], "--bbox", bbox, "--set-bounds",
            "--output", f"/data/{BASE}.osm.pbf", "/source.osm.pbf",
        )
        verify_sha256(staging / f"{BASE}.osm.pbf", metadata["extract_sha256"])
        command = ("docker", "run", "--rm", "--network", "none", "--mount", data_mount, image)
        run(
            *command, "osrm-extract", "--threads", THREADS, "--profile", profile_path,
            "--data_version", metadata["osm_timestamp"], f"/data/{BASE}.osm.pbf",
        )
        run(*command, "osrm-partition", "--threads", THREADS, f"/data/{BASE}.osrm")
        run(*command, "osrm-customize", "--threads", THREADS, f"/data/{BASE}.osrm")
        (staging / METADATA.name).write_bytes(METADATA.read_bytes())
        staging.rename(graph)
    print(f"Prepared {graph}")


def serve(cache, metadata):
    graph = cache / GRAPH
    if not graph_ready(graph, metadata):
        raise ValueError(f"Run prepare with the same cache first ({cache})")
    run(
        "docker", "run", "--rm", "--detach", "--name", CONTAINER,
        "--publish", "127.0.0.1:5000:5000", "--mount", mount(graph, "/data", readonly=True),
        metadata["osrm_image"], "osrm-routed", "--algorithm", metadata["algorithm"], "--threads", THREADS,
        "--max-table-size", "512", "--default-radius", "300", f"/data/{BASE}.osrm",
    )
    print("OSRM started at http://127.0.0.1:5000")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "serve"))
    parser.add_argument("--cache", type=Path, default=os.environ.get("B4_OSRM_CACHE", "/tmp/b4-osrm"))
    args = parser.parse_args()
    cache = args.cache.resolve()
    try:
        metadata = json.loads(METADATA.read_text())
        cache.mkdir(parents=True, exist_ok=True)
        (prepare if args.action == "prepare" else serve)(cache, metadata)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"OSRM {args.action} failed: {error}\n")


if __name__ == "__main__":
    main()
