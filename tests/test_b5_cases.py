import copy
import hashlib
import json
from collections import Counter
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from evaluation.b5_cases import load_references
from evaluation.b5_validation import input_digest, verify_corpus
from tests.saved_data import ROOT
from travel_planner.models import Place, TripRequest


GROUPS = {"small": (5, 10), "medium": (11, 30), "large": (31, 100)}
PROFILES = ("relaxed", "time_windows", "budget_travel", "combined")
SEED = 17


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "evaluation.b5_cases", *map(str, args)],
        cwd=ROOT, capture_output=True, text=True, timeout=120,
    )


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def can_visit_alone(case, raw):
    request = TripRequest.from_dict(case["request"])
    place = Place.from_dict(raw, default_visit_minutes=request.visit_minutes)
    travel = case["travel_minutes"]
    outward = travel[request.origin_id][place.id]
    home = travel[place.id][request.origin_id]
    if place.ticket_vnd > request.budget_vnd:
        return False
    if request.max_travel_minutes is not None and outward + home > request.max_travel_minutes:
        return False
    arrival = request.start_minutes + outward
    for slot, (opens, closes) in enumerate(place.windows):
        start = opens if place.access_mode == "fixed_start" else max(arrival, opens)
        end = start + request.duration_for(place, slot)
        if (start >= arrival and end <= closes and end + home <= request.end_minutes
                and (place.last_admission_minutes is None or start <= place.last_admission_minutes)):
            return True
    return False


class B5CorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.output = Path(directory.name) / "generated"
        result = run_cli("--seed", SEED, "--output-dir", cls.output)
        if result.returncode:
            raise RuntimeError(result.stderr or result.stdout)
        corpus = json.loads((cls.output / "corpus.json").read_bytes())
        cls.schema = corpus["schema_version"]
        cls.cases = corpus["cases"]
        cls.manifest = json.loads((cls.output / "manifest.json").read_bytes())
        cls.references, cls.source = load_references()

    def assert_rejected_case(self, original, edited):
        cases = [edited if case is original else case for case in self.cases]
        with self.assertRaises(ValueError):
            verify_corpus(cases, self.references)

    def test_design_counts_native_inputs_and_witnesses(self):
        self.assertEqual(self.schema, 1)
        self.assertEqual(len({case["id"] for case in self.cases}), 300)
        self.assertEqual(Counter(case["group"] for case in self.cases), dict.fromkeys(GROUPS, 100))

        for group, (minimum, maximum) in GROUPS.items():
            group_cases = [case for case in self.cases if case["group"] == group]
            sizes = [case["n"] for case in group_cases]
            self.assertEqual((min(sizes), max(sizes)), (minimum, maximum))
            for profile in PROFILES:
                with self.subTest(group=group, profile=profile):
                    subset = [case for case in group_cases if case["profile"] == profile]
                    self.assertEqual(Counter(case["split"] for case in subset), {"tuning": 20, "holdout": 5})
                    counts = Counter(case["reward_mode"] for case in subset)
                    self.assertEqual(set(counts), {"uniform", "common", "rare"})
                    self.assertEqual(sorted(counts.values()), [8, 8, 9])

        for case in self.cases:
            with self.subTest(case=case["id"]):
                ids = {place["id"] for place in case["places"]}
                self.assertEqual(len(case["places"]), case["n"])
                self.assertEqual(len(ids), case["n"])
                self.assertNotIn(case["request"]["origin_id"], ids)
                nodes = ids | {case["request"]["origin_id"]}
                self.assertEqual(set(case["travel_minutes"]), nodes)
                self.assertEqual(case["method"], "osrm")
                travel = self.references[case["profile"]][2]
                for start, row in case["travel_minutes"].items():
                    self.assertEqual(row, {end: travel[start][end] for end in nodes})
                witness = case["witness_route"]
                self.assertEqual(len(witness), 1)
                place = next(p for p in case["places"] if p["id"] == witness[0])
                self.assertTrue(can_visit_alone(case, place))

    def test_manifest_pins_corpus_and_has_smoke_coverage(self):
        self.assertEqual(self.manifest["seed"], SEED)
        self.assertEqual(self.manifest["source"], self.source)
        self.assertEqual(self.manifest["corpus_sha256"], digest(self.output / "corpus.json"))
        cases = {case["id"]: case for case in self.cases}
        rows = self.manifest["cases"]
        self.assertEqual(len(rows), len(cases))
        self.assertEqual({row["id"] for row in rows}, set(cases))
        for row in rows:
            case = cases[row["id"]]
            interests = set(case["request"]["interests"])
            expected = Counter(str(1 + len(interests.intersection(p["tags"]))) for p in case["places"])
            self.assertEqual(row["reward_histogram"], expected, case["id"])
        smoke_ids = self.manifest["smoke_case_ids"]
        self.assertEqual(len(smoke_ids), 12)
        self.assertTrue(all(cases[i]["split"] == "tuning" for i in smoke_ids))
        self.assertEqual(
            {(cases[i]["group"], cases[i]["profile"]) for i in smoke_ids},
            {(group, profile) for group in GROUPS for profile in PROFILES},
        )

    def test_rejects_reverse_duration_substituted_on_one_arc(self):
        case = next(case for case in self.cases if case["group"] == "large")
        edited = copy.deepcopy(case)
        travel = edited["travel_minutes"]
        a, b = next((a, b) for a in travel for b in travel if travel[a][b] != travel[b][a])
        travel[a][b] = travel[b][a]
        self.assert_rejected_case(case, edited)

    def test_rejects_real_but_infeasible_witness(self):
        for case in self.cases:
            for place in case["places"]:
                pid = place["id"]
                if not can_visit_alone(case, place):
                    self.assert_rejected_case(case, {**case, "witness_route": [pid]})
                    return
        self.fail("No infeasible single-stop candidate in the generated corpus")

    def test_rejects_undoing_a_declared_window_overlay(self):
        case = next(case for case in self.cases if case["narrowed_ids"])
        pid = case["narrowed_ids"][0]
        source_places = self.references[case["profile"]][1]
        source = next(place for place in source_places if place["id"] == pid)
        places = [source if place["id"] == pid else place for place in case["places"]]
        self.assertNotEqual(places, case["places"])
        self.assert_rejected_case(case, {**case, "places": places})

    def test_rejects_source_place_price_edit(self):
        case = self.cases[0]
        edited = copy.deepcopy(case)
        place = next(place for place in edited["places"] if not place.get("ticket_group"))
        place["ticket_vnd"] += 1
        self.assert_rejected_case(case, edited)

    def test_rejects_reordered_duplicate_with_new_id(self):
        first, other = self.cases[:2]
        duplicate = {**first, "id": other["id"], "places": list(reversed(first["places"]))}
        self.assertEqual(input_digest(duplicate), input_digest(first))
        with self.assertRaisesRegex(ValueError, "duplicate solver inputs"):
            verify_corpus([first, duplicate, *self.cases[2:]], self.references)

    def test_default_cli_recreates_checked_in_manifest(self):
        lock = ROOT / "evaluation" / "fixtures" / "b5-v1-manifest.json"
        with TemporaryDirectory() as directory:
            result = run_cli("--output-dir", directory)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((Path(directory) / "manifest.json").read_bytes(), lock.read_bytes())
            self.assertEqual(digest(Path(directory) / "corpus.json"),
                             json.loads(lock.read_bytes())["corpus_sha256"])

    def test_reproducible_files_verification_and_output_protection(self):
        with TemporaryDirectory() as directory:
            target = Path(directory) / "replay"
            result = run_cli("--output-dir", target, "--seed", SEED)
            self.assertEqual(result.returncode, 0, result.stderr)
            for filename in ("corpus.json", "manifest.json"):
                self.assertEqual(digest(target / filename), digest(self.output / filename))
            verified = run_cli("--verify-dir", target)
            self.assertEqual(verified.returncode, 0, verified.stderr)

            sentinel = target / "keep.txt"
            sentinel.write_text("existing results", encoding="utf-8")
            refused = run_cli("--output-dir", target, "--seed", SEED + 1)
            self.assertNotEqual(refused.returncode, 0)
            self.assertEqual(sentinel.read_text(encoding="utf-8"), "existing results")
            for filename in ("corpus.json", "manifest.json"):
                self.assertEqual(digest(target / filename), digest(self.output / filename))
            sentinel.unlink()

            edited = copy.deepcopy(self.manifest)
            edited["cases"][0]["reward_histogram"] = {"99": 1}
            (target / "manifest.json").write_text(json.dumps(edited), encoding="utf-8")
            rejected = run_cli("--verify-dir", target)
            self.assertNotEqual(rejected.returncode, 0)


if __name__ == "__main__":
    unittest.main()
