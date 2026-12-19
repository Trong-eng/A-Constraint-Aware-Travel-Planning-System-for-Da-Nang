"""Check local-time mapping and failure paths using a captured Open-Meteo reply."""

from collections import Counter
from datetime import date, timedelta
import gzip
from importlib.util import find_spec
import json
from pathlib import Path
import unittest
from unittest.mock import patch

if not all(find_spec(module) for module in ("fastapi", "httpx")):
    raise unittest.SkipTest("Install demo/requirements.txt for forecast integration tests.")

import httpx
from demo import forecast
from demo.api import app, catalog
from demo.planning import REFERENCE_DATE, catalog_for_demo
from tests.weather_reference import recorded_weather


class ForecastTests(unittest.TestCase):
    def setUp(self):
        self.day = date.fromisoformat(REFERENCE_DATE)
        self.catalog = catalog_for_demo()
        self.locations = [(p["id"], p["lat"], p["lng"]) for p in self.catalog["places"][1:]]
        path = Path(__file__).with_name("fixtures") / "open-meteo-2026-12-05.json.gz"
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            self.rows = json.load(stream)

    def test_all_attractions_classified_once_and_station_separate(self):
        station, *visits = self.catalog["places"]
        self.assertNotIn("environment", station)
        self.assertEqual(Counter(p["environment"] for p in visits), {"indoor": 22, "mixed": 32, "outdoor": 46})
        by_name = {p["name"]: p["environment"] for p in visits}
        self.assertEqual(by_name["Chợ Cồn"], "mixed")
        self.assertEqual(by_name["Chợ Hàn"], "indoor")
        self.assertEqual(by_name["Biển Mỹ Khê"], "outdoor")
        self.assertEqual(by_name["Nghệ thuật Bài chòi Trung Bộ Việt Nam"], "outdoor")

    def test_end_of_hour_label_and_following_midnight(self):
        values = forecast._decode(self.rows, self.locations, self.day)
        self.assertEqual(len(values), 100)
        for (pid, _, _), row in zip(self.locations, self.rows, strict=True):
            self.assertEqual(row["hourly"]["time"][24], "2026-12-06T00:00")
            self.assertEqual(values[pid], tuple(row["hourly"]["precipitation_probability"][1:25]))

    def test_no_guesses_for_missing_hour_bad_location_or_missing_probability(self):
        with self.assertRaises(forecast.ForecastError):
            forecast._decode(self.rows[1:], self.locations, self.day)
        first, *rest = self.rows
        for replacement in ({"location_id": 1}, {"utc_offset_seconds": 0}, {"latitude": 0}):
            with self.subTest(replacement=replacement), self.assertRaises(forecast.ForecastError):
                forecast._decode([{**first, **replacement}, *rest], self.locations, self.day)
        with self.assertRaises(forecast.ForecastError):
            forecast._decode(self.rows, self.locations, self.day + timedelta(days=1))
        for value in (None, -1, 101, True):
            first["hourly"]["precipitation_probability"][24] = value
            with self.subTest(value=value), self.assertRaises(forecast.ForecastError):
                forecast._decode(self.rows, self.locations, self.day)

    def test_day_cache_expires_and_does_not_hide_unavailability(self):
        saved = recorded_weather(REFERENCE_DATE, self.catalog)
        with patch.object(forecast, "_cache", {}), patch.object(forecast, "local_today", return_value=self.day), \
                patch.object(forecast, "monotonic", side_effect=[0, 1, 2, forecast.CACHE_SECONDS + 1]), \
                patch.object(forecast, "_download", side_effect=[saved, forecast.ForecastError("Mất kết nối")]) as load:
            self.assertIs(forecast.get_weather(REFERENCE_DATE, self.catalog), saved)
            self.assertIs(forecast.get_weather(REFERENCE_DATE, self.catalog), saved)
            with self.assertRaises(forecast.ForecastError):
                forecast.get_weather(REFERENCE_DATE, self.catalog)
            self.assertEqual(load.call_count, 2)


class ForecastApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_refuses_to_skip_weather_or_accept_injected_rain(self):
        facts = catalog()
        body = {"origin_id": "origin-ga-da-nang", "visit_date": facts["default_date"],
                "start": "08:00", "end": "10:00", "budget_vnd": 100000, "visit_minutes": 45, "interests": []}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with patch("demo.planning.plan_trip") as solve:
                for update in ({"weather": {}}, {"threshold": 100}, {"use_weather": False},
                               {"visit_date": (date.fromisoformat(facts["max_date"]) + timedelta(days=1)).isoformat()}):
                    response = await client.post("/api/plan", json={**body, **update})
                    self.assertEqual(response.status_code, 422, response.text)
                with patch("demo.planning.get_weather", side_effect=forecast.ForecastError("Thiếu dữ liệu mưa")):
                    response = await client.post("/api/plan", json=body)
                self.assertEqual(response.status_code, 503)
                self.assertIn("Thiếu dữ liệu mưa", response.json()["detail"])
                solve.assert_not_called()
