import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from data_pipeline import snapshot


def capture(total, ids):
    return json.dumps({
        "reported_total": total,
        "records": [
            {"source_id": source_id, "name": f"Điểm {source_id}", "area": "Đà Nẵng"}
            for source_id in ids
        ],
    }).encode()


def decode(source, raw):
    payload = json.loads(raw)
    return {"reported_total": payload["reported_total"]}, payload["records"]


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.inputs = {"fantasticity": capture(2, ["1", "2"]), "local_attractions": capture(1, ["3"])}
        decoder = patch.object(snapshot, "_decode_source", side_effect=decode)
        decoder.start()
        self.addCleanup(decoder.stop)

    def test_partial_refresh_preserves_previous_complete_snapshot(self):
        original = snapshot.publish(self.root, self.inputs, {})
        incomplete = {**self.inputs, "fantasticity": capture(2, ["1"])}
        with self.assertRaisesRegex(ValueError, "fantasticity.*1.*2"):
            snapshot.publish(self.root, incomplete, {})

        self.assertEqual(snapshot.replay(self.root, "latest"), original)
        self.assertEqual([p.name for p in (self.root / "snapshots").iterdir()], [original["snapshot_id"]])

    def test_replay_rebuilds_snapshot_with_original_source_bytes(self):
        manifest = snapshot.publish(self.root, self.inputs, {})
        folder = self.root / "snapshots" / manifest["snapshot_id"]
        self.assertEqual((folder / "raw/local-attractions.json").read_bytes(), self.inputs["local_attractions"])
        self.assertEqual(snapshot.replay(self.root, manifest["snapshot_id"]), manifest)
        self.assertEqual(manifest["places"], 3)
        self.assertEqual(manifest["sources"]["fantasticity"]["records"], 2)

    def test_replay_detects_modification_of_saved_data(self):
        manifest = snapshot.publish(self.root, self.inputs, {})
        folder = self.root / "snapshots" / manifest["snapshot_id"]
        (folder / "places.json").write_text("[]\n")
        with self.assertRaisesRegex(ValueError, "places.json"):
            snapshot.replay(self.root, manifest["snapshot_id"])

    def test_repeated_publication_reuses_identical_bundle(self):
        first = snapshot.publish(self.root, self.inputs, {})
        self.assertEqual(snapshot.publish(self.root, self.inputs, {}), first)

    def test_preparation_failure_keeps_previous_current_release(self):
        first = snapshot.publish(self.root, self.inputs, {})
        updated = {**self.inputs, "fantasticity": capture(2, ["1", "4"])}

        def prepare(manifest):
            self.assertEqual(snapshot.replay(self.root, manifest["snapshot_id"]), manifest)
            raise RuntimeError("OSRM failed")

        with self.assertRaisesRegex(RuntimeError, "OSRM failed"):
            snapshot.publish(self.root, updated, {}, prepare=prepare)
        self.assertEqual(snapshot.replay(self.root, "latest"), first)

    def test_invalid_snapshot_identifier_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "snapshot"):
            snapshot.replay(self.root, "../private")
