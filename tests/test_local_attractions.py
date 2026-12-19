import json
import unittest
from unittest.mock import patch

from data_pipeline.sources import local_attractions


def feed(*records, total=None):
    return json.dumps({
        "date_updated": "2026-11-11",
        "statistics": {"current_record_count": len(records) if total is None else total},
        "places": records,
    }, ensure_ascii=False).encode()


class LocalAttractionsTest(unittest.TestCase):
    def test_keeps_full_array_and_source_fields(self):
        raw = feed({
            "id": "experience-dad-ao-dai-show",
            "name": "Áo Dài Show Đà Nẵng",
            "source_url": "https://mytour.danang.vn/lich-dien#ao-dai-show",
            "description": "Chương trình biểu diễn.",
            "record_kind": "experience",
            "place_type": "cultural-performance",
            "category_id": "entertainment-resorts",
            "location": {"description": "1A Trần Văn Đán", "region_label_in_source": "Da Nang"},
            "alternate_names": ["Áo Dài Show"],
            "search_aliases": ["Áo Dài Show", "Show Áo Dài", "Áo Dài Show Đà Nẵng"],
            "conversation_region": "da_nang",
        }, {
            "id": "place-hue-ngo-mon",
            "name": "Ngọ Môn",
            "location": {"city": "Huế", "latitude": 16.47, "longitude": 107.58},
            "conversation_region": "hue",
        })

        metadata, records = local_attractions.decode(raw)

        self.assertEqual(metadata["source_updated"], "2026-11-11")
        self.assertEqual(metadata["reported_total"], 2)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["source_id"], "experience-dad-ao-dai-show")
        self.assertEqual(records[0]["url"], "https://mytour.danang.vn/lich-dien#ao-dai-show")
        self.assertEqual(records[0]["categories"], ["entertainment-resorts", "cultural-performance"])
        self.assertEqual(records[0]["address"], "1A Trần Văn Đán")
        self.assertEqual(records[0]["record_kind"], "experience")
        self.assertEqual(records[0]["aliases"], ["Áo Dài Show", "Show Áo Dài"])
        self.assertIsNone(records[0]["latitude"])
        self.assertIsNone(records[0]["longitude"])
        self.assertEqual(records[1]["area"], "Huế")
        self.assertEqual(records[1]["latitude"], 16.47)
        self.assertEqual(records[1]["longitude"], 107.58)

    def test_rejects_truncated_collection(self):
        raw = feed({"id": "place-a", "name": "A"}, total=2)
        with self.assertRaisesRegex(ValueError, "1/2"):
            local_attractions.decode(raw)

    def test_rejects_conflicting_current_published_totals(self):
        data = json.loads(feed({"id": "place-a", "name": "A"}))
        data["statistics"].update(total_places=2)
        with self.assertRaisesRegex(ValueError, "total_places"):
            local_attractions.decode(json.dumps(data).encode())

    def test_distinguishes_current_total_from_original_primary_count(self):
        data = json.loads(feed({"id": "place-a", "name": "A"}, {"id": "place-b", "name": "B"}))
        data["statistics"].update(total_places=2, primary_records=1)
        metadata, records = local_attractions.decode(json.dumps(data).encode())
        self.assertEqual(len(records), 2)
        self.assertEqual(metadata["reported_total"], 2)
        self.assertEqual(metadata["published_counts"], data["statistics"])

    def test_rejects_duplicate_source_ids(self):
        raw = feed({"id": "place-a", "name": "A"}, {"id": "place-a", "name": "A2"})
        with self.assertRaisesRegex(ValueError, "place-a"):
            local_attractions.decode(raw)

    def test_returns_original_http_response_bytes(self):
        raw = feed({"id": "place-a", "name": "A"}) + b"\n"
        with patch.object(local_attractions, "_fetch_http", return_value=raw):
            self.assertEqual(local_attractions.capture(), raw)

    def test_falls_back_to_browser_for_interstitial(self):
        raw = feed({"id": "place-a", "name": "A"}) + b"\n"
        with (
            patch.object(local_attractions, "_fetch_http", return_value=b"<html>One moment</html>"),
            patch.object(local_attractions, "_fetch_browser", return_value=raw),
        ):
            self.assertEqual(local_attractions.capture(), raw)
