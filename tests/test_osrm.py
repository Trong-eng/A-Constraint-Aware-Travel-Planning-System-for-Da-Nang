from http.client import IncompleteRead
from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from data_pipeline.routing.osrm import OSRM, RoutingError


P = (108, 16)
Q = (108.1, 16.1)
VERSION = "2026-11-30T21:26:17Z"


def body(payload):
    return BytesIO(json.dumps(payload).encode())


class OSRMTests(unittest.TestCase):
    def setUp(self):
        self.client = OSRM("http://127.0.0.1:5000", data_version=VERSION)
        timeout = patch("data_pipeline.routing.osrm.time.sleep")
        timeout.start()
        self.addCleanup(timeout.stop)

    def test_table_requests_no_ferry_and_preserves_null_for_a_single_arc(self):
        response = {"code": "Ok", "data_version": VERSION, "distances": [[None, 0], [0, 7100.8]],
                    "durations": [[None, 0], [0, 89.2]]}
        with patch("data_pipeline.routing.osrm.urlopen", return_value=body(response)) as request:
            result = self.client.table([P, Q], [Q, P], 300)
        self.assertEqual(result, [[(None, None), (0, 0)], [(0, 0), (7100.8, 89.2)]])
        parameters = parse_qs(urlsplit(request.call_args.args[0]).query)
        self.assertEqual(parameters["exclude"], ["ferry"])
        self.assertEqual(parameters["destinations"], ["1;0"])
        self.assertEqual(parameters["annotations"], ["distance,duration"])

    def test_warm_cache_cannot_assume_a_different_map_version(self):
        def old_graph(*args, **kwargs):
            return body({"code": "Ok", "data_version": "2025-01-01"})

        with patch("data_pipeline.routing.osrm.urlopen", side_effect=old_graph) as request:
            with self.assertRaisesRegex(RoutingError, "2025-01-01"):
                self.client.nearest(P, 300)
        self.assertEqual(request.call_count, 3)

    def test_truncated_http_response_is_retried(self):
        class BrokenResponse(BytesIO):
            def read(self, *args):
                raise IncompleteRead(b"some data", 14)

        good = {"code": "Ok", "data_version": VERSION,
                "waypoints": [{"location": P, "distance": 5.8, "name": "Đường A"}]}
        with patch("data_pipeline.routing.osrm.urlopen", side_effect=[BrokenResponse(), body(good)]) as request:
            self.assertEqual(self.client.nearest(P, 300)["distance_m"], 5.8)
        self.assertEqual(request.call_count, 2)

    def test_block_error_never_turns_into_no_route_cells(self):
        with patch("data_pipeline.routing.osrm.urlopen", side_effect=lambda *a, **k: body({"code": "NoTable"})) as request:
            with self.assertRaisesRegex(RoutingError, "NoTable"):
                self.client.table([P], [Q], 300)
        self.assertEqual(request.call_count, 3)


if __name__ == "__main__":
    unittest.main()
