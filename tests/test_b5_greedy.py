import copy
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from evaluation.b5_greedy import (
    _checked_trial, load_greedy, run_greedy, run_one, validate_stored_plan,
)
from tests.test_b5_report import hand_case
from travel_planner.greedy_hint import apply_greedy_hint
from travel_planner.models import Place, TripRequest
from travel_planner.solver import DayTripPlanner


class GreedyBenchmarkTests(unittest.TestCase):
    def test_standalone_matches_hint_without_building_or_solving_a_model(self):
        case = hand_case()
        with patch.object(DayTripPlanner, "build_model", side_effect=AssertionError), \
                patch.object(DayTripPlanner, "solve", side_effect=AssertionError):
            row = run_one(case)
            trial = _checked_trial(case, row)
        self.assertEqual((trial["U"], trial["T"], trial["Z"]), (5, 30, 870))
        self.assertTrue(trial["feasible"])
        self.assertFalse(trial["optimal"])
        for key in ("bound", "gap_percent", "gap_absolute"):
            self.assertIsNone(trial[key])
        self.assertLessEqual(trial["solve_seconds"], trial["total_seconds"])

        planner = DayTripPlanner(TripRequest.from_dict(case["request"]),
                                 [Place.from_dict(place) for place in case["places"]],
                                 case["travel_minutes"])
        planner.build_model()
        hint = apply_greedy_hint(planner)
        self.assertEqual(trial["route"], hint["route"])
        self.assertEqual(trial["Z"], hint["objective"])

    def test_bad_stops_scores_bounds_and_times_are_rejected_on_replay(self):
        case = hand_case()
        row = run_one(case)
        changed = copy.deepcopy(row)
        changed["plan"]["stops"][0]["arrival"] = "08:01"
        self.assertTrue(validate_stored_plan(case, changed["plan"]))
        for bad in (changed, {**row, "Z": 871}, {**row, "bound": 870},
                    {**row, "metrics": {"solve_seconds": 1, "total_seconds": 0.9}}):
            with self.assertRaises(ValueError):
                _checked_trial(case, bad)

    def test_locked_archive_roundtrip_preserves_case_order_and_rejects_tampering(self):
        cases = [{**hand_case(), "id": f"test-{n}"} for n in range(3)]
        with TemporaryDirectory() as directory:
            root = Path(directory)
            corpus, out, lock = root / "corpus.json", root / "run", root / "lock.json"
            corpus.write_text(json.dumps({"cases": cases}))
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                run_greedy(corpus, out)
            self.assertFalse(out.exists())
            lock.write_text(json.dumps({"cases": cases, "corpus_sha256": hashlib.sha256(corpus.read_bytes()).hexdigest()}))
            with patch("evaluation.b5_greedy.LOCK", lock):
                run_greedy(corpus, out)
                trials, info = load_greedy(out, corpus)
                self.assertEqual([t["case_id"] for t in trials], [c["id"] for c in cases])
                self.assertTrue(all(t["method"] == "greedy" for t in trials))
                self.assertEqual(info["trials"], len(cases))
                with self.assertRaises(ValueError):
                    run_greedy(corpus, out)
                rows = out / "rows.json"
                rows.write_bytes(rows.read_bytes() + b" ")
                with self.assertRaisesRegex(ValueError, "không khớp"):
                    load_greedy(out, corpus)


if __name__ == "__main__":
    unittest.main()
