import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from travel_planner.solver_input import parse_request, prepare_solver_input
from data_pipeline.catalog.visit import build_catalog
from travel_planner.native_cli import load_inputs
from travel_planner.models import InputError


CASE = {
    "visit_date": "2026-12-05",
    "checked_on": "2026-12-01",
    "timezone": "Asia/Ho_Chi_Minh",
    "ticket_type": "adult_standard",
}
SOURCE = {
    "checked_on": "2026-12-01",
    "url": "https://example.org/admission",
    "source_type": "operator",
    "note": "Thông tin áp dụng cho thứ Bảy.",
}
TAXONOMY = {
    "tags": {"culture": "Văn hóa"},
    "category_tags": {"Di tích": ["culture"]},
    "source_tags": {},
}


class SolverInputTests(unittest.TestCase):
    def setUp(self):
        self.request = {
            "visit_date": "2026-12-05", "origin_id": "station",
            "start": "09:00", "end": "11:00", "budget_vnd": 70000,
            "interests": ["culture"], "visit_minutes": 45, "max_travel_minutes": 70,
        }
        self.matrix = {
            "origin_id": "station",
            "node_ids": ["station", "A", "B", "C"],
            "road_status": [
                ["diagonal", "ok", "ok", "ok"],
                ["ok", "diagonal", "no_car_route", "ok"],
                ["ok", "ok", "diagonal", "ok"],
                ["ok", "ok", "ok", "diagonal"],
            ],
            "osrm_duration_s": [
                [0, 1800, 1021, 60], [1800, 0, None, 60],
                [1210, 120, 0, 60], [60, 60, 60, 0],
            ],
            "estimated_minutes": [[0, 14, 12, 7], [14, 0, 6, 7], [12, 6, 0, 7], [7, 7, 7, 0]],
        }
        self.places = [
            {"place_id": pid, "name": pid, "categories": ["Di tích"], "sources": []}
            for pid in ("A", "B", "C")
        ]
        self.evidence = {
            pid: {
                "ticket": {
                    "status": "known" if amount is not None else "unknown",
                    "amount_vnd": amount, "condition": "Giá phổ thông.", "evidence": [SOURCE],
                },
                "hours": {
                    "status": "known", "windows": [["09:00", "17:00"]],
                    "condition": "Giờ đón khách thứ Bảy.", "evidence": [SOURCE],
                },
            }
            for pid, amount in (("A", 0), ("B", 20000), ("C", None))
        }
        self.evidence["A"]["hours"]["last_admission"] = "16:30"
        self.catalog = build_catalog(self.places, self.matrix, self.evidence, CASE, TAXONOMY)

    def test_native_fixtures_keep_one_order_and_vehicle_mask_for_both_methods(self):
        request, places, osrm = prepare_solver_input(self.request, self.catalog, self.matrix, "osrm")
        _, estimated_places, estimated = prepare_solver_input(self.request, self.catalog, self.matrix, "estimated")

        self.assertEqual(request, self.request)
        self.assertEqual(places, [
            {"id": "A", "name": "A", "tags": ["culture"], "ticket_vnd": 0,
             "open": "09:00", "close": "17:00", "last_admission": "16:30", "visit_minutes": 45},
            {"id": "B", "name": "B", "tags": ["culture"], "ticket_vnd": 20000,
             "open": "09:00", "close": "17:00", "visit_minutes": 45},
        ])
        self.assertEqual(places, estimated_places)
        self.assertEqual(list(osrm), ["station", "A", "B"])
        self.assertEqual(list(estimated), list(osrm))
        self.assertEqual(osrm, {
            "station": {"station": 0, "A": 30, "B": 18},
            "A": {"station": 30, "A": 0, "B": 121},
            "B": {"station": 21, "A": 2, "B": 0},
        })
        self.assertEqual(estimated, {
            "station": {"station": 0, "A": 14, "B": 12},
            "A": {"station": 14, "A": 0, "B": 121},
            "B": {"station": 12, "A": 6, "B": 0},
        })
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name, value in (("request.json", request), ("places.json", places), ("travel_minutes.json", osrm)):
                (root / name).write_text(json.dumps(value), encoding="utf-8")
            parsed_request, parsed_places, parsed_matrix = load_inputs(root)
        self.assertEqual(parsed_request.max_travel_minutes, 70)
        self.assertEqual([p.visit_minutes for p in parsed_places], [45, 45])
        self.assertEqual(parsed_matrix, osrm)

    def test_rejects_missing_invalid_and_mismatched_trip_fields(self):
        missing_duration = {key: value for key, value in self.request.items() if key != "visit_minutes"}
        bad_requests = [
            missing_duration,
            {**self.request, "visit_minutes": True},
            {**self.request, "visit_minutes": 0},
            {**self.request, "visit_minutes": 45.5},
            {**self.request, "visit_date": "2026-12-06"},
            {**self.request, "origin_id": "hotel"},
            {**self.request, "end": "08:00"},
        ]
        for data in bad_requests:
            with self.subTest(request=data), self.assertRaises(InputError):
                prepare_solver_input(data, self.catalog, self.matrix, "osrm")

    def test_parse_request_rejects_invalid_dates_without_loading_a_catalog(self):
        self.assertEqual(parse_request(self.request).origin_id, "station")
        for date in (None, "20261205", "2026-02-30"):
            with self.subTest(date=date), self.assertRaises(InputError):
                parse_request({**self.request, "visit_date": date})

    def test_zero_candidates_still_write_a_native_origin_diagonal(self):
        for claim in self.evidence.values():
            claim["ticket"].update(status="unknown", amount_vnd=None)
        catalog = build_catalog(self.places, self.matrix, self.evidence, CASE, TAXONOMY)
        _, places, routes = prepare_solver_input(self.request, catalog, self.matrix, "osrm")
        self.assertEqual(places, [])
        self.assertEqual(routes, {"station": {"station": 0}})

    def test_service_failure_between_candidates_does_not_become_a_blocked_arc(self):
        self.matrix["road_status"][1][2] = "service_error"
        for method in ("osrm", "estimated"):
            with self.subTest(method=method), self.assertRaisesRegex(InputError, "service_error"):
                prepare_solver_input(self.request, self.catalog, self.matrix, method)

    def test_catalog_projection_must_match_verified_cost_and_windows(self):
        first, second = self.catalog["solver_candidates"]
        for change in ({"ticket_vnd": 50000}, {"open": "08:00"}, {"last_admission": None}):
            self.catalog["solver_candidates"] = [{**first, **change}, second]
            with self.subTest(change=change), self.assertRaises(InputError):
                prepare_solver_input(self.request, self.catalog, self.matrix, "osrm")

    def test_show_slots_and_shared_ticket_match_the_reviewed_rows(self):
        self.evidence["A"]["ticket"].update(amount_vnd=20000, included_in="B")
        hours = self.evidence["A"]["hours"]
        hours.pop("last_admission")
        hours.update(access_mode="fixed_start", windows=[["09:30", "10:00"], ["11:00", "12:00"]])
        catalog = build_catalog(self.places, self.matrix, self.evidence, CASE, TAXONOMY)
        _, places, _ = prepare_solver_input(self.request, catalog, self.matrix, "osrm")
        self.assertEqual([p["ticket_group"] for p in places], ["B", "B"])
        self.assertEqual((places[0]["access_mode"], places[0]["windows"]), ("fixed_start", hours["windows"]))
        self.assertNotIn("visit_minutes", places[0])
        for field in ("access_mode", "windows", "ticket_group"):
            candidate = catalog["solver_candidates"][0]
            value = candidate.pop(field)
            with self.subTest(missing=field), self.assertRaises(InputError):
                prepare_solver_input(self.request, catalog, self.matrix, "osrm")
            candidate[field] = value

    def test_replay_of_format_one_catalog_keeps_its_legacy_candidates_and_closing_time(self):
        self.evidence["A"]["hours"]["windows"] = [["00:00", "24:00"]]
        self.evidence["B"]["ticket"].update(amount_vnd=0, included_in="A")
        catalog = build_catalog(self.places, self.matrix, self.evidence, CASE, TAXONOMY)
        catalog["format"] = 1
        catalog["places"][1]["solver_eligible"] = False
        primary = catalog["solver_candidates"][0]
        primary.pop("ticket_group")
        primary["close"] = "23:59"
        catalog["solver_candidates"] = [primary]
        _, places, _ = prepare_solver_input(self.request, catalog, self.matrix, "osrm")
        self.assertEqual(places, [{**primary, "visit_minutes": 45}])


if __name__ == "__main__":
    unittest.main()
