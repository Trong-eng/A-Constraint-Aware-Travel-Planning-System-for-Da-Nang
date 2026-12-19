import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from data_pipeline.catalog.visit import CASE_FIELDS, _evidence, bind_catalog, build_catalog


CASE = {
    "visit_date": "2026-12-05", "checked_on": "2026-12-01",
    "timezone": "Asia/Ho_Chi_Minh", "ticket_type": "adult_standard",
}
EVIDENCE = [{
    "url": "https://example.org/admission", "checked_on": "2026-12-01",
    "source_type": "operator", "note": "Thông tin vé và giờ thăm.",
}]
TAXONOMY = {
    "tags": {"culture": "Văn hóa", "history": "Lịch sử"},
    "category_tags": {"Di tích": ["history"], "Phường Hải Vân": []},
    "source_tags": {"fantasticity:2": ["culture"]},
}


def place(pid, category, sid):
    return {"place_id": pid, "name": f" {pid} ", "area": " Đà Nẵng ", "categories": [category],
            "aliases": [f"Điểm {pid}"], "sources": [{"source": "fantasticity", "source_id": sid}]}


def decision(price, windows, *, price_evidence=EVIDENCE, hour_status="known"):
    return {
        "ticket": {
            "status": "known" if price is not None else "unknown", "amount_vnd": price,
            "condition": "Vé phổ thông hoặc chưa xác định.", "evidence": price_evidence,
        },
        "hours": {
            "status": hour_status, "windows": windows,
            "condition": "Thông tin giờ thứ Bảy.", "evidence": EVIDENCE,
        },
    }


class VisitTests(unittest.TestCase):
    def setUp(self):
        self.places = [place("A", "Di tích", "1"), place("B", "Phường Hải Vân", "2")]
        self.matrix = {
            "node_ids": ["origin", "A", "B"], "origin_id": "origin",
            "road_status": [["diagonal", "ok", "ok"], ["ok", "diagonal", "ok"], ["ok", "ok", "diagonal"]],
        }

    def build(self, a, b, case=CASE):
        return build_catalog(self.places, self.matrix, {"A": a, "B": b}, case, TAXONOMY)

    def test_explicit_free_is_eligible_and_end_of_day_is_preserved(self):
        result = self.build(decision(0, [["00:00", "24:00"]]), decision(50_000, [["09:00", "17:00"]]))
        first, second = result["solver_candidates"]
        self.assertEqual((first["ticket_vnd"], first["open"], first["close"]), (0, "00:00", "24:00"))
        self.assertEqual(first["tags"], ["history"])
        self.assertEqual(second["tags"], ["culture"])
        self.assertNotIn("visit_minutes", first)
        self.assertEqual(result["coverage"]["solver_eligible"], 2)

    def test_price_unknown_is_excluded_and_split_hours_are_exported(self):
        result = self.build(decision(None, [["08:00", "18:00"]]),
                            decision(20_000, [["07:30", "11:30"], ["13:30", "17:00"]]))
        self.assertEqual([p["id"] for p in result["solver_candidates"]], ["B"])
        self.assertEqual(result["places"][0]["exclusion_reasons"], ["ticket_unknown"])
        self.assertIsNone(result["places"][0]["ticket"]["amount_vnd"])
        self.assertEqual(result["solver_candidates"][0]["windows"], [["07:30", "11:30"], ["13:30", "17:00"]])
        self.assertEqual(result["coverage"]["places_with_round_trip"], 2)

    def test_both_directions_required_and_closed_is_distinct_from_unknown_hours(self):
        self.matrix["road_status"][1][0] = "no_car_route"
        result = self.build(decision(0, [["08:00", "18:00"]]), decision(None, [], hour_status="closed"))
        self.assertEqual(result["places"][0]["exclusion_reasons"], ["road_no_car_route"])
        self.assertEqual(result["places"][1]["exclusion_reasons"], ["ticket_unknown", "hours_closed"])
        self.assertEqual(result["coverage"]["places_with_round_trip"], 1)

    def test_known_free_requires_admission_evidence(self):
        with self.assertRaisesRegex(ValueError, "căn cứ"):
            self.build(decision(0, [["08:00", "18:00"]], price_evidence=[]),
                       decision(23_000, [["09:00", "17:00"]]))

    def test_price_and_hours_must_be_valid_and_from_case_date_scope(self):
        with self.assertRaisesRegex(ValueError, "VND"):
            self.build(decision(True, [["08:00", "18:00"]]), decision(23_000, [["09:00", "17:00"]]))
        with self.assertRaisesRegex(ValueError, "khung giờ"):
            self.build(decision(0, [["22:00", "02:00"]]), decision(23_000, [["09:00", "17:00"]]))
        with self.assertRaisesRegex(ValueError, "ngày"):
            self.build(decision(0, [["08:00", "18:00"]], price_evidence=[{**EVIDENCE[0], "checked_on": "2026-12-06"}]),
                       decision(23_000, [["09:00", "17:00"]]))

    def test_missing_evidence_row_is_a_coverage_error(self):
        with self.assertRaisesRegex(ValueError, "phủ"):
            build_catalog(self.places, self.matrix, {"A": decision(0, [["08:00", "18:00"]])}, CASE, TAXONOMY)

    def test_bind_catalog_uses_selected_places_with_the_original_snapshot_checksum(self):
        with TemporaryDirectory() as folder:
            snapshot = Path(folder)
            original = json.dumps(self.places).encode()
            (snapshot / "places.json").write_bytes(original)
            checksum = hashlib.sha256(original).hexdigest()
            manifest = {"outputs_sha256": {"places.json": checksum}}
            matrix = {**self.matrix, "snapshot_id": snapshot.name, "places_sha256": checksum,
                      "node_ids": ["origin", "B"], "road_status": [["diagonal", "ok"], ["ok", "diagonal"]]}
            evidence = {"B": decision(0, [["08:00", "18:00"]])}
            matrix_bytes = json.dumps(matrix).encode()

            result = bind_catalog(snapshot, manifest, matrix_bytes, evidence, CASE, TAXONOMY,
                                  selected_ids=["B"])

            self.assertEqual([row["place_id"] for row in result["places"]], ["B"])
            with self.assertRaisesRegex(ValueError, "ma trận"):
                bind_catalog(snapshot, manifest, matrix_bytes, evidence, CASE, TAXONOMY,
                             selected_ids=["A"])

    def test_back_to_back_shows_are_distinct_and_midnight_only_window_remains_excluded(self):
        show = decision(20_000, [["17:00", "18:00"], ["18:00", "18:30"]])
        show["hours"]["access_mode"] = "fixed_start"
        result = self.build(show, decision(0, [["23:59", "24:00"]]))
        candidate, = result["solver_candidates"]
        self.assertEqual(candidate["windows"], [["17:00", "18:00"], ["18:00", "18:30"]])
        self.assertEqual(candidate["access_mode"], "fixed_start")
        self.assertEqual(result["places"][1]["exclusion_reasons"], ["hours_window_outside_solver_day"])

    def test_shared_admission_retains_price_and_groups_primary_and_child(self):
        included = decision(40_000, [["08:00", "17:00"]])
        included["ticket"]["included_in"] = "A"
        result = self.build(decision(40_000, [["08:00", "17:00"]]), included)
        self.assertEqual([(p["id"], p["ticket_group"], p["ticket_vnd"]) for p in result["solver_candidates"]],
                         [("A", "A", 40_000), ("B", "A", 40_000)])
        with self.assertRaisesRegex(ValueError, "giá vé chung"):
            self.build(decision(50_000, [["08:00", "17:00"]]), included)

    def test_evidence_is_bound_to_date_and_ticket_audience(self):
        case = {**CASE, "nationality": "VN", "resident_danang": False}
        scope = {key: case[key] for key in CASE_FIELDS}
        rows = {"A": decision(25_000, [["08:00", "17:00"]])}
        with TemporaryDirectory() as folder:
            bundle = Path(folder) / "evidence.json"
            bundle.write_text(json.dumps({"case": scope, "places": rows}))
            self.assertEqual(_evidence([bundle], case), rows)
            for change in ({"visit_date": "2026-12-06"}, {"resident_danang": True}):
                with self.assertRaisesRegex(ValueError, "không khớp ca"):
                    _evidence([bundle], {**case, **change})


if __name__ == "__main__":
    unittest.main()
