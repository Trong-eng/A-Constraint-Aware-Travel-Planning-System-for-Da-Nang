import unittest

from data_pipeline.registry import build_registry


def record(source_id, name, *, address=None, area="Đà Nẵng", **fields):
    return {
        "source_id": source_id, "name": name, "address": address,
        "area": area, **fields,
    }


class RegistryTests(unittest.TestCase):
    def test_matches_name_alias_and_address_and_carries_source_evidence(self):
        sources = {
            "fantasticity": [
                record("m", "Bảo tàng Điêu khắc Chăm", address="02 Đường 2 Tháng 9", latitude=16.06, longitude=108.22),
            ],
            "local_attractions": [
                record("l", "Bảo tàng Chăm", aliases=["Bao tang Dieu khac Cham"], address="02 Đường 2 Tháng 9"),
            ],
        }
        result = build_registry(sources)
        self.assertEqual(len(result["places"]), 1)
        self.assertEqual([r["status"] for r in result["reconciliation"]], ["kept", "merged"])
        place = result["places"][0]
        self.assertIn("Bảo tàng Chăm", place["aliases"])
        self.assertEqual((place["latitude"], place["longitude"]), (16.06, 108.22))
        self.assertEqual([r["source_id"] for r in place["sources"]], ["m", "l"])

    def test_same_name_different_addresses_is_two_places_even_with_close_coordinates(self):
        sources = {
            "fantasticity": [record("m", "Nhà cổ", address="12 Bạch Đằng", latitude=16.05, longitude=108.20)],
            "local_attractions": [record("l", "Nhà cổ", address="14 Bạch Đằng", latitude=16.0501, longitude=108.20)],
        }
        places = build_registry(sources)["places"]
        self.assertEqual(len(places), 2)
        self.assertEqual(len({p["place_id"] for p in places}), 2)

    def test_keeps_former_quang_nam_and_accounts_for_outside_and_venue_review(self):
        sources = {
            "fantasticity": [],
            "local_attractions": [
                record("old", "Nhà cổ Hội An", area="Hội An, Quảng Nam"),
                record("hue", "Đại Nội", area="Huế"),
                record("event", "Lễ hội mùa xuân", record_kind="event"),
                record("venue", "Đêm trình diễn", record_kind="experience", address="1A Trần Văn Đán"),
                record("route", "Đèo Hải Vân", area="Đà Nẵng-Huế"),
            ],
        }
        rows = {r["source_id"]: r for r in build_registry(sources)["reconciliation"]}
        self.assertEqual({k: v["status"] for k, v in rows.items()}, {
            "old": "kept", "hue": "out_of_scope", "event": "needs_review",
            "venue": "kept", "route": "needs_review",
        })

    def test_name_only_match_is_held_for_review_and_does_not_drop_source_row(self):
        sources = {
            "local_attractions": [record("l", "Làng nghề")],
            "fantasticity": [record("m", "Làng nghề")],
        }
        result = build_registry(sources)
        self.assertEqual([r["status"] for r in result["reconciliation"]], ["kept", "needs_review"])
        self.assertEqual(result["reconciliation"][1]["candidates"], ["fantasticity:m"])

    def test_identity_is_stable_across_reordering_and_source_disappearance(self):
        sources = {
            "fantasticity": [record("m", "Chùa", address="2 Trần Phú")],
            "local_attractions": [record("l", "Chùa", address="2 Trần Phú")],
        }
        result = build_registry(sources)
        self.assertEqual(result, build_registry(dict(reversed(list(sources.items())))))
        missing = {**sources, "fantasticity": []}
        new = build_registry(missing, previous_ids=result["identities"])
        self.assertEqual(new["places"][0]["place_id"], result["places"][0]["place_id"])

    def test_explicit_merge_preserves_conflicting_coordinate_claims(self):
        sources = {
            "fantasticity": [record("m", "Bảo tàng", latitude=16.05, longitude=108.22)],
            "local_attractions": [record("l", "Nhà trưng bày", latitude=16.1, longitude=108.25)],
        }
        decisions = {"merges": [{
            "members": ["fantasticity:m", "local_attractions:l"],
            "reason": "Đã xác minh tên khác của cùng công trình.",
            "evidence": ["https://example.com/venue"],
        }]}
        places = build_registry(sources, decisions)["places"]
        self.assertEqual(len(places), 1)
        self.assertIsNone(places[0]["latitude"])
        self.assertEqual(places[0]["coordinate_status"], "disputed")
        self.assertEqual([r["latitude"] for r in places[0]["sources"]], [16.05, 16.1])

    def test_flagged_pin_is_only_kept_in_the_source_record(self):
        sources = {"fantasticity": [record("m", "Cầu Rồng", latitude=16.1, longitude=108.1)]}
        decisions = {"scope": {"fantasticity:m": {
            "status": "in_scope", "reason": "Cầu trên sông Hàn.",
            "evidence": ["https://example.com/bridge"], "coordinate_note": "Ghim đặt sai khu vực.",
        }}}
        result = build_registry(sources, decisions)
        place, = result["places"]
        self.assertEqual(place["coordinate_status"], "needs_review")
        self.assertIsNone(place["latitude"])
        self.assertEqual(place["sources"][0]["latitude"], 16.1)
        self.assertEqual(result["reconciliation"][0]["coordinate_note"], "Ghim đặt sai khu vực.")

    def test_hue_is_excluded_with_corroborating_structured_and_text_location(self):
        rows = [
            record("vac", "Vạc Đồng", area=None, address="Trong di sản kinh đô Huế; xác nhận tuyến.",
                   conversation_region="hue", categories=["hue-heritage-local-life"]),
            record("other", "Chợ Hàn", conversation_region="other"),
        ]
        result = build_registry({"local_attractions": rows})
        by_id = {row["source_id"]: row["status"] for row in result["reconciliation"]}
        self.assertEqual(by_id, {"vac": "out_of_scope", "other": "kept"})

    def test_rejects_duplicate_source_identity(self):
        with self.assertRaisesRegex(ValueError, "source_id"):
            build_registry({"fantasticity": [record("x", "A"), record("x", "B")]})
