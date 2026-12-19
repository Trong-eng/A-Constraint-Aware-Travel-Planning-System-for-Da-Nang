import unittest

from data_pipeline.catalog.refresh_evidence import align_reviewed_data


def reviewed_place(place_id, address="10 Bạch Đằng", *, source_id=None):
    return {
        "place_id": place_id,
        "name": f"Địa điểm {place_id}",
        "area": "Đà Nẵng",
        "address": address,
        "latitude": 16.06,
        "longitude": 108.22,
        "coordinate_status": "sourced",
        "categories": ["heritage"],
        "sources": [
            {"source": "fantasticity", "source_id": source_id or place_id, "name": f"Địa điểm {place_id}",
             "address": address, "area": "Đà Nẵng", "latitude": 16.06, "longitude": 108.22,
             "url": f"https://example.com/{source_id or place_id}"}
        ],
    }


def decision(included_in=None):
    ticket = {"status": "known", "amount_vnd": 20_000, "evidence": ["vé gốc"]}
    if included_in:
        ticket["included_in"] = included_in
    return {"ticket": ticket, "hours": {"status": "known", "windows": [["08:00", "17:00"]]}}


class RefreshEvidenceTests(unittest.TestCase):
    def test_preserves_reviews_despite_source_order_or_index_changes(self):
        reference = reviewed_place("A")
        other = {**reference["sources"][0], "source": "local_attractions", "source_index": 1}
        reference["sources"].append(other)
        current = {**reference, "sources": [{**other, "source_index": 8}, reference["sources"][0]]}
        prior = {"A": decision()}
        coordinates = {"A": {"latitude": 16.0601, "longitude": 108.2201}}

        visits, pins = align_reviewed_data([current], [reference], prior, coordinates)

        self.assertEqual(visits, prior)
        self.assertEqual(pins, coordinates)

    def test_unknown_for_new_or_changed_physical_identity_and_drops_removed_rows(self):
        previous = [reviewed_place("A"), reviewed_place("B"), reviewed_place("D")]
        current = [reviewed_place("A", "13 Bạch Đằng"), reviewed_place("B", source_id="new-B"), reviewed_place("C")]
        earlier = {place["place_id"]: decision() for place in previous}
        old_pins = {place["place_id"]: {"latitude": 16.06} for place in previous}

        visits, pins = align_reviewed_data(current, previous, earlier, old_pins)

        self.assertEqual(set(visits), {"A", "B", "C"})
        self.assertEqual(pins, {})
        for value in visits.values():
            self.assertEqual(value["ticket"]["status"], "unknown")
            self.assertIsNone(value["ticket"]["amount_vnd"])
            self.assertEqual(value["ticket"]["evidence"], [])
            self.assertEqual(value["hours"]["status"], "unknown")
            self.assertEqual(value["hours"]["windows"], [])

    def test_shared_ticket_becomes_unknown_when_its_primary_place_changes(self):
        child = reviewed_place("C")
        old = {"P": decision(), "C": decision(included_in="P")}

        visits, _ = align_reviewed_data(
            [reviewed_place("P", "99 Trần Phú"), child],
            [reviewed_place("P"), child],
            old,
            {},
        )

        self.assertEqual(visits["C"]["ticket"]["status"], "unknown")
        self.assertNotIn("included_in", visits["C"]["ticket"])
        self.assertEqual(visits["C"]["hours"], old["C"]["hours"])
        self.assertEqual(old["C"]["ticket"]["included_in"], "P")
