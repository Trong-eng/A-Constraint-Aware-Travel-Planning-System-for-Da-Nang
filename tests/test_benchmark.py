import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from tests.saved_data import ROOT, SNAPSHOT, copy_saved_data


class BenchmarkCorpusTests(unittest.TestCase):
    def test_builds_matching_cases_for_both_methods_and_durations(self):
        with TemporaryDirectory() as parent:
            data = copy_saved_data(Path(parent) / "data")
            inputs = set(data.rglob("*"))
            output = Path(parent) / "inputs"
            result = subprocess.run(
                [sys.executable, "-m", "evaluation.cases", "--snapshot", SNAPSHOT,
                 "--data-dir", str(data), "--output-dir", str(output)],
                cwd=ROOT, capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(set(data.rglob("*")), inputs)
            full = json.loads((output / "corpus.json").read_bytes())
            small = json.loads((output / "oracle-corpus.json").read_bytes())

        keys = {(method, duration) for method in ("osrm", "estimated") for duration in (45, 90)}
        full_cases = {(case["method"], case["request"]["visit_minutes"]): case for case in full["cases"]}
        small_cases = {(case["method"], case["request"]["visit_minutes"]): case for case in small["cases"]}
        self.assertEqual(set(full_cases), keys)
        self.assertEqual(set(small_cases), keys)
        ids = [p["id"] for p in small_cases["osrm", 45]["places"]]
        self.assertEqual(len(set(ids)), 7)
        for (method, duration), case in full_cases.items():
            selected = small_cases[method, duration]
            self.assertEqual(len(case["places"]), 100)
            self.assertEqual(case["data"]["snapshot_id"], SNAPSHOT)
            self.assertEqual(case["data"], selected["data"])
            self.assertEqual(case["request"], selected["request"])
            self.assertEqual([p["id"] for p in selected["places"]], ids)
            shows = [p for p in case["places"] if p.get("access_mode") == "fixed_start"]
            continuous = [p for p in case["places"] if p.get("access_mode") != "fixed_start"]
            self.assertEqual(len(shows), 6)
            self.assertTrue(all("visit_minutes" not in p and p["windows"] for p in shows))
            self.assertEqual({p["visit_minutes"] for p in continuous}, {duration})
            self.assertEqual(sum(len(p.get("windows", [])) > 1 for p in continuous), 7)
            mountain = next(p for p in case["places"] if p["name"] == "Danh thắng Ngũ Hành Sơn")
            group = [p for p in case["places"] if p.get("ticket_group") == mountain["ticket_group"]]
            self.assertEqual(len(group), 4)
            self.assertEqual({p["ticket_vnd"] for p in group}, {40_000})
            nodes = [case["request"]["origin_id"], *ids]
            self.assertEqual(selected["travel_minutes"], {
                a: {b: case["travel_minutes"][a][b] for b in nodes} for a in nodes
            })


if __name__ == "__main__":
    unittest.main()
