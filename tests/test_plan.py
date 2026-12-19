import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tests.saved_data import ROOT, SNAPSHOT, copy_saved_data


class PlanCommandTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.data = copy_saved_data(self.folder / "data")
        self.request_path = self.folder / "request.json"
        self.request = {
            "visit_date": "2026-12-05", "origin_id": "origin-ga-da-nang",
            "start": "08:00", "end": "12:30", "budget_vnd": 100000,
            "interests": ["history"], "visit_minutes": 45,
        }

    def run_plan(self, *args):
        self.request_path.write_text(json.dumps(self.request), encoding="utf-8")
        return subprocess.run(
            [sys.executable, "-m", "travel_planner", "--request", str(self.request_path),
             "--data-dir", str(self.data), *args],
            cwd=ROOT, capture_output=True, text=True, timeout=30,
        )

    def test_replay_exports_validated_itinerary_and_native_inputs(self):
        output = self.folder / "export"
        result = self.run_plan("--snapshot", SNAPSHOT, "--method", "osrm", "--output-dir", str(output))
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload, json.loads((output / "plan.json").read_bytes()))
        self.assertEqual(payload["data"]["snapshot_id"], SNAPSHOT)
        self.assertEqual((payload["method"], payload["coverage"]["solver_eligible"]), ("osrm", 100))
        self.assertEqual({p["name"] for p in payload["excluded_places"]}, {
            "Cầu Vàng", "Chùa Cầu Hội An", "Miếu Tổ Nghề Yến", "Cầu Nguyễn Văn Trỗi",
        })
        self.assertTrue(all("road_no_car_route" in p["reasons"] for p in payload["excluded_places"]))
        self.assertTrue(payload["validation"]["valid"])
        self.assertGreater(len(payload["stops"]), 1)
        from travel_planner.native_cli import load_inputs
        from travel_planner.models import parse_time
        request, places, routes = load_inputs(output)
        self.assertEqual((request.visit_minutes, len(places), len(routes)), (45, 100, 101))
        by_id = {place.id: place for place in places}
        for stop in payload["stops"]:
            place = by_id[stop["place_id"]]
            start, end = parse_time(stop["start"]), parse_time(stop["end"])
            if place.access_mode == "fixed_start":
                self.assertIn((start, end), place.windows)
            else:
                self.assertEqual(end - start, 45)
        case = json.loads((output / "corpus.json").read_bytes())["cases"][0]
        self.assertEqual(case["request"]["visit_minutes"], 45)
        self.assertEqual(case["travel_minutes"], routes)
        self.assertEqual(case["data"]["catalog_sha256"], payload["data"]["catalog_sha256"])

    def test_each_new_candidate_can_be_scheduled_and_marble_mountains_share_one_ticket(self):
        from travel_planner.models import Place, TripRequest, parse_time
        from travel_planner.plan import load_saved_dataset
        from travel_planner.solver import plan_trip
        from travel_planner.solver_input import prepare_solver_input
        from travel_planner.validator import validate_plan

        # Includes evening performances and the highest admission price among the 16.
        raw = {**self.request, "end": "23:30", "budget_vnd": 700_000, "visit_minutes": 90}
        manifest = json.loads((self.data / "snapshots" / SNAPSHOT / "manifest.json").read_bytes())
        matrix, catalog, _, _ = load_saved_dataset(self.data, manifest, raw)
        _, candidates, travel = prepare_solver_input(raw, catalog, matrix, "osrm")
        request = TripRequest.from_dict(raw)
        places = {p["id"]: Place.from_dict(p) for p in candidates}
        newly_eligible = [row for row in catalog["places"] if row["solver_eligible"] and (
            len(row["hours"]["windows"]) > 1 or row["hours"].get("access_mode") == "fixed_start"
            or row["ticket"].get("included_in")
        )]
        self.assertEqual(len(newly_eligible), 16)
        for row in newly_eligible:
            place = places[row["place_id"]]
            with self.subTest(place=place.name):
                plan = plan_trip(request, [place], travel)
                self.assertEqual([stop.place_id for stop in plan.stops], [place.id])
                self.assertEqual(validate_plan(request, [place], travel, plan), [])
                stop = plan.stops[0]
                self.assertEqual(stop.ticket_vnd, row["ticket"]["amount_vnd"])
                if row["hours"].get("access_mode") == "fixed_start":
                    slots = [(parse_time(a), parse_time(b)) for a, b in row["hours"]["windows"]]
                    self.assertIn((stop.start_minutes, stop.end_minutes), slots)
                else:
                    self.assertEqual(stop.end_minutes - stop.start_minutes, 90)

        group_names = {"Danh thắng Ngũ Hành Sơn", "Chùa Tam Thai", "Chùa Linh Ứng Non Nước", "Động Huyền Không"}
        group = [p for p in places.values() if p.name in group_names]
        request = TripRequest.from_dict({**raw, "budget_vnd": 40_000})
        plan = plan_trip(request, group, travel)
        self.assertEqual({stop.name for stop in plan.stops}, group_names)
        self.assertEqual([stop.ticket_vnd for stop in plan.stops], [40_000, 0, 0, 0])
        self.assertEqual(plan.total_cost_vnd, 40_000)
        expected_utility = sum(1 + len(set(request.interests).intersection(p.tags)) for p in group)
        self.assertEqual(plan.solver.total_utility, expected_utility)
        self.assertEqual(validate_plan(request, group, travel, plan), [])

    def test_refresh_rejects_date_without_reviewed_evidence(self):
        self.request["visit_date"] = "2026-12-06"
        result = self.run_plan("--refresh")
        self.assertEqual(result.returncode, 2)
        self.assertIn("2026-12-05", result.stderr)

    def materialize_dataset(self):
        from data_pipeline.catalog.enrichment import enriched_paths

        manifest = json.loads((self.data / "snapshots" / SNAPSHOT / "manifest.json").read_bytes())
        return enriched_paths(self.data, manifest, self.request)

    def test_enriched_replay_preserves_inputs_and_identifies_the_projected_catalog(self):
        def contents():
            return {
                path.relative_to(self.data): hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
                for path in self.data.rglob("*")
            }

        self.request["end"] = "08:15"
        before = contents()
        result = self.run_plan("--snapshot", "latest", "--enriched")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(contents(), before)

        data = json.loads(result.stdout)["data"]
        self.assertEqual(data["snapshot_id"], SNAPSHOT)
        self.assertEqual(data["visit_case"]["visit_date"], self.request["visit_date"])
        self.assertIsNone(data["catalog_path"])
        self.assertEqual(data["matrix_sha256"], before[Path(data["matrix_path"])])
        _, catalog_path = self.materialize_dataset()
        self.assertEqual(data["catalog_sha256"], hashlib.sha256(catalog_path.read_bytes()).hexdigest())

        replay = self.run_plan("--snapshot", "latest", "--enriched")
        self.assertEqual(replay.returncode, 0, replay.stderr)
        self.assertEqual(json.loads(replay.stdout)["data"], {
            **data, "catalog_path": str(catalog_path.relative_to(self.data)),
        })

    def test_rejects_wrong_matrix_even_if_snapshot_id_is_unchanged(self):
        matrix_path, catalog_path = self.materialize_dataset()
        matrix = matrix_path.read_bytes()
        catalog = catalog_path.read_bytes()
        (self.folder / "matrix.json").write_bytes(matrix + b"\n")
        (self.folder / "catalog.json").write_bytes(catalog)
        result = self.run_plan("--snapshot", SNAPSHOT, "--dataset-dir", str(self.folder))
        self.assertEqual(result.returncode, 2)
        self.assertIn("SHA-256", result.stderr)

    def test_checks_hash_of_a_catalog_in_the_refresh_archive(self):
        folder = self.folder / "planning-datasets" / SNAPSHOT / ("0" * 64)
        folder.mkdir(parents=True)
        for source in self.materialize_dataset():
            shutil.copyfile(source, folder / source.name)
        result = self.run_plan("--snapshot", SNAPSHOT, "--dataset-dir", str(folder))
        self.assertEqual(result.returncode, 2)
        self.assertIn("SHA-256", result.stderr)

    def test_invalid_time_limit_is_rejected_before_refresh(self):
        result = self.run_plan("--refresh", "--time-limit", "0")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--time-limit", result.stderr)

    def test_output_below_regular_file_is_rejected_before_refresh(self):
        from travel_planner.plan import main

        self.request_path.write_text(json.dumps(self.request), encoding="utf-8")
        with patch("travel_planner.plan.capture_sources") as capture, patch("sys.stderr"):
            status = main(["--refresh", "--request", str(self.request_path),
                           "--output-dir", str(self.request_path / "result")])
        self.assertEqual(status, 2)
        capture.assert_not_called()


if __name__ == "__main__":
    unittest.main()
