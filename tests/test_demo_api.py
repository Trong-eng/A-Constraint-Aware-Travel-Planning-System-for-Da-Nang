"""End-to-end checks against the saved matrix and the in-process ASGI app."""

from importlib.util import find_spec
from math import ceil
import json
from pathlib import Path
from urllib.parse import urlsplit
import unittest
from unittest.mock import patch

if not all(find_spec(module) for module in ("fastapi", "httpx")):
    raise unittest.SkipTest("Install demo/requirements.txt for the web demo tests.")

import httpx

from demo.api import app
from tests.weather_reference import reference_day
from demo.planning import REFERENCE_DATE, _dataset, catalog_for_demo, prepare_trip
from travel_planner.models import SolverInfo, TripPlan, parse_time
from travel_planner.solver import plan_trip


class DemoTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.landmarks = {p["name"]: p["id"] for p in catalog_for_demo()["places"]}
        cls.body = {
            "visit_date": REFERENCE_DATE, "origin_id": cls.landmarks["Cầu Rồng"],
            "start": "08:00", "end": "09:00", "visit_minutes": 45,
            "budget_vnd": 0, "max_travel_minutes": 15, "interests": ["culture"],
        }

    async def asyncSetUp(self):
        self.enterContext(reference_day())
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")
        self.addAsyncCleanup(self.client.aclose)

    async def test_catalog_starts_with_station_then_100_attractions(self):
        response = await self.client.get("/api/catalog")
        self.assertEqual(response.status_code, 200)
        catalog = response.json()
        self.assertEqual(catalog["visit_date"], REFERENCE_DATE)
        self.assertEqual(len(catalog["places"]), 101)
        self.assertEqual(len(set(self.landmarks.values())), 101)
        station, *attractions = catalog["places"]
        self.assertEqual(station["id"], "origin-ga-da-nang")
        self.assertEqual(station["name"], "Ga Đà Nẵng")
        self.assertIs(station["origin_only"], True)
        self.assertTrue(all(p["origin_only"] is False for p in attractions))
        for p in catalog["places"]:
            self.assertTrue(p["lat"] and p["lng"] and p["name"])
            self.assertTrue(set(p["tags"]) <= catalog["tags"].keys())

    async def test_guides_cover_only_the_100_visits_and_do_not_change_solver_inputs(self):
        raw_catalog = catalog_for_demo()
        path = Path(__file__).resolve().parents[1] / "demo" / "guides.json"
        guides = json.loads(path.read_text(encoding="utf-8"))
        response = await self.client.get("/api/catalog")
        station, *visits = response.json()["places"]
        self.assertNotIn("guide", station)
        self.assertEqual(set(guides), {place["id"] for place in visits})
        self.assertEqual(len({g["url"] for g in guides.values()}), 100)
        self.assertEqual(len({g["description"] for g in guides.values()}), 100)
        for place in visits:
            with self.subTest(place=place["name"]):
                saved = guides[place["id"]]
                self.assertEqual(saved["name"], place["name"])
                self.assertTrue(saved["match"].strip() and saved["context"].strip())
                self.assertEqual(place["guide"], {k: saved[k] for k in ("description", "url")})
                self.assertGreater(len(saved["description"].split()), 12)
                url = urlsplit(saved["url"])
                self.assertEqual(url.scheme, "https")
                self.assertTrue(url.hostname and url.path.strip("/"))
                self.assertFalse(url.username or url.password)
        self.assertTrue(all("guide" not in p for p in raw_catalog["places"]))

    def test_each_origin_preserves_directional_matrix_and_station_is_never_a_visit(self):
        matrix, _ = _dataset(REFERENCE_DATE)
        ids = set(self.landmarks.values())
        attractions = ids - {matrix["origin_id"]}
        for origin in ids:
            request, places, travel = prepare_trip({**self.body, "origin_id": origin})
            self.assertEqual(request.origin_id, origin)
            self.assertEqual({p.id for p in places}, attractions - {origin})
            self.assertEqual(set(travel), attractions | {origin})
            i = matrix["node_ids"].index(origin)
            for pid in travel:
                j = matrix["node_ids"].index(pid)
                self.assertEqual(travel[origin][pid], ceil(matrix["osrm_duration_s"][i][j] / 60))
                self.assertEqual(travel[pid][origin], ceil(matrix["osrm_duration_s"][j][i] / 60))

    def test_day_changes_eligibility_but_origin_need_not_be_open(self):
        origin = self.landmarks["SKY36"]
        _, places, travel = prepare_trip({**self.body, "visit_date": "2026-12-04", "origin_id": origin})
        self.assertEqual(len(places), 80)
        self.assertNotIn(origin, {p.id for p in places})
        self.assertIn(origin, travel)

    async def test_real_solver_returns_to_the_selected_landmark_with_zero_budget(self):
        response = await self.client.post("/api/plan", json=self.body)
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["request"], self.body)
        self.assertEqual(result["weather"]["original_count"], 99)
        self.assertEqual(result["validation"], {"valid": True, "errors": []})
        self.assertEqual(result["total_cost_vnd"], 0)
        self.assertEqual(result["solver"]["gap_percent"], 0)
        self.assertEqual(result["solver"]["status"], "OPTIMAL")
        self.assertEqual(len(result["stops"]), 1)
        stop = result["stops"][0]
        self.assertNotEqual(stop["place_id"], self.body["origin_id"])
        self.assertEqual(stop["reward"], result["solver"]["total_utility"])
        self.assertEqual(stop["travel_minutes"], parse_time(stop["arrival"]) - parse_time(self.body["start"]))
        self.assertEqual(result["return_travel_minutes"], parse_time(result["return_time"]) - parse_time(stop["end"]))
        self.assertEqual(result["total_travel_minutes"], stop["travel_minutes"] + result["return_travel_minutes"])

    async def test_solver_time_limit_is_per_request_and_defaults_to_ten_seconds(self):
        for options, expected in (({"time_limit_seconds": 2}, 2), ({"time_limit_seconds": 60}, 60), ({}, 10)):
            body = {**self.body, **options}
            with self.subTest(options=options), patch("demo.planning.plan_trip", wraps=plan_trip) as solve:
                response = await self.client.post("/api/plan", json=body)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["request"], body)
                self.assertEqual(solve.call_args.kwargs["time_limit_seconds"], expected)

    async def test_solver_time_limit_requires_integer_seconds_above_one(self):
        for value in (-1, 0, 1, 2.5, 2.0, True, "2", "", None):
            with self.subTest(value=value):
                response = await self.client.post("/api/plan", json={**self.body, "time_limit_seconds": value})
                self.assertEqual(response.status_code, 422)
                self.assertIn("giây", response.json()["detail"])

    async def test_real_station_trip_allows_all_100_attractions(self):
        station = self.landmarks["Ga Đà Nẵng"]
        response = await self.client.post("/api/plan", json={**self.body, "origin_id": station})
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(result["request"]["origin_id"], station)
        self.assertEqual(result["weather"]["original_count"], 100)
        self.assertEqual(result["status"], "ok")
        self.assertTrue(result["validation"]["valid"])
        self.assertTrue(result["stops"])
        self.assertNotIn(station, [stop["place_id"] for stop in result["stops"]])
        _, _, travel = prepare_trip(result["request"])
        self.assertEqual(result["stops"][0]["travel_minutes"], travel[station][result["stops"][0]["place_id"]])
        self.assertEqual(result["return_travel_minutes"], travel[result["stops"][-1]["place_id"]][station])

    async def test_empty_optimum_and_unknown_are_not_claimed_as_valid_trips(self):
        response = await self.client.post("/api/plan", json={**self.body, "end": "08:01", "max_travel_minutes": None})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "no_feasible_plan")
        self.assertIsNone(response.json()["validation"]["valid"])
        unknown = TripPlan("unknown", (), 480, 0, 0, "Hết giờ", SolverInfo("UNKNOWN", None, None, 61, 10))
        with patch("demo.planning.plan_trip", return_value=unknown):
            response = await self.client.post("/api/plan", json=self.body)
        self.assertEqual(response.json()["status"], "unknown")
        self.assertIsNone(response.json()["validation"]["valid"])
        self.assertIsNone(response.json()["solver"]["gap_percent"])

    async def test_bad_requests_rejected_before_solve(self):
        with patch("demo.planning.plan_trip") as solve:
            for updates in (
                {"origin_id": ""}, {"origin_id": "unknown"}, {"visit_date": "2026-12-02"},
                {"visit_date": "2026-02-30"}, {"start": "09:00"}, {"end": "24:00"}, {"budget_vnd": -1},
                {"visit_minutes": 0}, {"max_travel_minutes": -1}, {"budget_vnd": True}, {"interests": ["random"]},
            ):
                with self.subTest(updates=updates):
                    response = await self.client.post("/api/plan", json={**self.body, **updates})
                    self.assertEqual(response.status_code, 422)
                    self.assertIsInstance(response.json()["detail"], str)
            solve.assert_not_called()
