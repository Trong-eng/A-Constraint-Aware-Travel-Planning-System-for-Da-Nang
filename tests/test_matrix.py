import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from data_pipeline.routing.coordinates import load_points
from data_pipeline.routing.matrix import build_matrix, export_solver, haversine_km
from data_pipeline.routing.osrm import RoutingError


def point(place_id, lat, lon, **kwargs):
    return {"place_id": place_id, "name": place_id, "latitude": lat, "longitude": lon, **kwargs}


class FakeOSRM:
    def __init__(self):
        self.snap_calls = []
        self.table_calls = []
        self.islands = set()
        self.no_segment = set()
        self.unavailable = False

    def nearest(self, coordinate, radius):
        self.snap_calls.append(coordinate)
        if self.unavailable:
            raise RoutingError("offline")
        if coordinate in self.no_segment:
            return {"status": "no_segment"}
        return {"status": "snapped", "longitude": coordinate[0], "latitude": coordinate[1],
                "distance_m": 1, "street": "Đường thử"}

    def table(self, origins, destinations, radius, hints=None):
        self.table_calls.extend((a, b) for a in origins for b in destinations)
        if self.unavailable:
            raise RoutingError("offline")
        return [
            [
                ((None, None) if (a in self.islands) != (b in self.islands)
                 else (0, 0) if a == b
                 else (1200.3, 121.2) if a[0] < b[0] else (950.4, 59.7))
                for b in destinations
            ]
            for a in origins
        ]


class MatrixTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.cache = Path(scratch.name) / "route.sqlite3"
        self.graph = {"graph": "test"}
        self.osrm = FakeOSRM()
        self.points = [
            point("origin", 16, 108), point("map", 16, 108.1),
            point("island", 16, 108.5), point("missing", None, None),
        ]
        self.osrm.islands.add((108.5, 16))

    def build(self, points=None, **kwargs):
        return build_matrix(points or self.points, self.osrm, self.graph, self.cache, **kwargs)

    def test_full_order_distances_and_directions(self):
        result = self.build()
        self.assertEqual(result["node_ids"], ["origin", "map", "island", "missing"])
        self.assertEqual(result["osrm_distance_m"][0][1], 1200.3)
        self.assertEqual(result["osrm_duration_s"][1][0], 59.7)
        self.assertEqual(result["road_status"][0][2], "no_car_route")
        self.assertEqual(result["road_status"][0][3], "missing_coordinates")
        self.assertIsNone(result["estimated_minutes"][0][3])
        self.assertGreater(result["estimated_minutes"][0][2], 0)
        for i in range(4):
            self.assertEqual(result["road_status"][i][i], "diagonal")
            self.assertEqual(result["osrm_duration_s"][i][i], 0)
            self.assertEqual(result["haversine_km"][i][i], 0)
        self.assertEqual(sum(result["coverage"]["road_cells"].values()), 16)

    def test_haversine_and_estimated_minutes(self):
        self.assertAlmostEqual(haversine_km((0, 0), (1, 0)), 111.19508, places=4)
        result = self.build()
        self.assertEqual(result["estimated_minutes"][0][1], 65)
        self.assertEqual(result["haversine_km"][0][1], result["haversine_km"][1][0])

    def test_only_changed_coordinate_is_recomputed(self):
        original = self.build()
        self.osrm.table_calls.clear()
        self.osrm.snap_calls.clear()
        self.assertEqual(self.build(), original)
        self.assertEqual(self.osrm.table_calls, [])
        self.assertEqual(self.osrm.snap_calls, [])
        changed = [self.points[0], point("map", 16.1, 108.1), *self.points[2:]]
        self.build(changed)
        coordinate = (108.1, 16.1)
        self.assertEqual(self.osrm.snap_calls, [coordinate])
        self.assertTrue(self.osrm.table_calls)
        self.assertTrue(all(coordinate in pair for pair in self.osrm.table_calls))

    def test_integer_osrm_measurements_serialize_identically_after_cache_replay(self):
        def table(origins, destinations, radius, hints=None):
            return [[(0, 0) if origin == dest else (3000, 120) for dest in destinations]
                    for origin in origins]

        self.osrm.table = table
        fresh = json.dumps(self.build(), sort_keys=True)
        cached = json.dumps(self.build(), sort_keys=True)
        self.assertEqual(fresh, cached)

    def test_service_failure_does_not_become_unreachable_or_get_cached(self):
        self.osrm.unavailable = True
        failed = self.build()
        self.assertEqual(failed["road_status"][0][1], "service_error")
        self.assertEqual(failed["road_status"][3][1], "missing_coordinates")
        with self.assertRaisesRegex(ValueError, "service_error"):
            export_solver(failed, 60, ["origin", "map"])
        self.osrm.unavailable = False
        resumed = self.build()
        self.assertEqual(resumed["road_status"][0][1], "ok")

    def test_no_segment_and_evidence_based_no_car_access(self):
        self.osrm.no_segment.add((108.5, 16))
        result = self.build([*self.points[:3], point("restricted", 16, 108.4, road_access="no_car")])
        self.assertEqual(result["snaps"]["island"]["status"], "no_segment")
        self.assertEqual(result["snaps"]["restricted"]["status"], "no_car_access")
        self.assertEqual(result["road_status"][0][2:], ["snap_unresolved", "no_car_route"])
        self.assertNotIn((108.4, 16), self.osrm.snap_calls)
        with self.assertRaisesRegex(ValueError, "snap_unresolved"):
            export_solver(result, 60, ["origin", "island"])

    def test_solver_view_has_equal_arc_mask_and_ceil_osrm_seconds(self):
        view = export_solver(self.build(), 120, ["origin", "map", "island"])
        self.assertEqual(view["osrm_minutes"]["origin"]["map"], 3)
        self.assertEqual(view["osrm_minutes"]["map"]["origin"], 1)
        self.assertEqual(view["osrm_minutes"]["origin"]["island"], 121)
        self.assertEqual(view["estimated_minutes"]["origin"]["island"], 121)
        self.assertEqual(view["estimated_minutes"]["island"]["origin"], 121)
        with self.assertRaisesRegex(ValueError, "missing_coordinates"):
            export_solver(self.build(), 120, ["origin", "missing"])

    def test_coordinate_decision_retains_unresolved_node_in_order(self):
        places = [point("first", 16.1, 108.1), point("second", None, None)]
        override = {
            "second": {"status": "needs_review", "latitude": None, "longitude": None,
                       "reason": "Địa chỉ còn mơ hồ.", "kind": "unknown", "checked_at": "2026-12-01",
                       "evidence": ["https://example.com"]},
        }
        origin = point("origin", 16, 108, status="verified", checked_at="2026-12-01",
                       kind="access", evidence=["https://example.com"], reason="Cổng.")
        points = load_points(places, override, origin, "test-snapshot")
        self.assertEqual([p["place_id"] for p in points], ["origin", "first", "second"])
        self.assertIsNone(points[2]["longitude"])
        self.assertEqual(points[2]["status"], "needs_review")


if __name__ == "__main__":
    unittest.main()
