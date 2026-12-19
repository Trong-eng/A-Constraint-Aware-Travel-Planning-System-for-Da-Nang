"""Reproduce the original 5 Dec 2026 catalogue regression tests with archived real probabilities.

The fixture is the complete, unmodified Open-Meteo /v1/forecast JSON response for the
100 reference coordinates (16 Dec 2026, 16:00 ICT), gzip-compressed. Only unit/regression
tests read it. Neither the server nor the live UI integration test imports this module.
"""

from datetime import date
import gzip
import json
from pathlib import Path
from unittest.mock import patch

from demo.forecast import Forecast, _decode
from demo.planning import REFERENCE_DATE


def recorded_weather(visit_date, catalog):
    assert visit_date == REFERENCE_DATE
    path = Path(__file__).with_name("fixtures") / "open-meteo-2026-12-05.json.gz"
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        rows = json.load(stream)
    locations = [(p["id"], p["lat"], p["lng"]) for p in catalog["places"] if not p["origin_only"]]
    return Forecast("2026-12-16T16:00:00+07:00", _decode(rows, locations, date.fromisoformat(visit_date)))


def reference_day():
    return patch("demo.planning.get_weather", recorded_weather)
