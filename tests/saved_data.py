from pathlib import Path
import shutil


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SNAPSHOT = "b4-8e2fba578efd72824581fe19"


def copy_saved_data(destination):
    """Copy the replay inputs without any precomputed date projections."""
    shutil.copytree(DATA / "snapshots" / SNAPSHOT, destination / "snapshots" / SNAPSHOT)
    shutil.copyfile(DATA / "LATEST", destination / "LATEST")
    (destination / "enriched").mkdir()
    for name in ("matrix.json", "research.json"):
        shutil.copyfile(DATA / "enriched" / name, destination / "enriched" / name)
    return destination
