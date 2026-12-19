"""Locations of the bundled dataset and the reviewed rules used to build it."""

from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REGISTRY_RULES = DATA_DIR / "rules" / "registry"
ROUTING_RULES = DATA_DIR / "rules" / "routing"
VISIT_RULES = DATA_DIR / "rules" / "visit"
