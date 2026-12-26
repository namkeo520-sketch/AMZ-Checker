import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path

from keyword_tracker.tracker import compare, generate_report, validate_snapshot

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class TrackerTests(unittest.TestCase):
    def setUp(self):
        self.old = json.loads((EXAMPLES / "previous.json").read_text())
        self.new = json.loads((EXAMPLES / "current.json").read_text())

    def test_rank_across_variable_page_sizes(self):
        result = validate_snapshot(self.new)["rows"]
        self.assertEqual([(r["page"], r["observed_position"]) for r in result],
                         [(1, 1), (1, 2), (2, 3), (3, 4), (3, 5)])
        self.assertEqual([r["placement_rank"] for r in result], [1, 2, 3, 1, 4])

    def test_comparison_has_improved_declined_and_new(self):
        changes = compare(validate_snapshot(self.old), validate_snapshot(self.new))
        by = {(r["asin"], r["placement"]): r for r in changes}
        self.assertEqual(by["DEMO000001", "organic"]["status"], "declined")
        self.assertEqual(by["DEMO000002", "sponsored"]["status"], "not_observed")
        self.assertEqual(by["DEMO000005", "organic"]["status"], "newly_observed")
        self.assertEqual(by["DEMO000004", "organic"]["status"], "not_observed")
        self.assertEqual(by["DEMO000003", "sponsored"]["status"], "newly_observed")
        reordered = copy.deepcopy(self.new)
        reordered["pages"][0]["results"].reverse()
        reordered["pages"][0]["results"][0]["position"] = 1
        reordered["pages"][0]["results"][1]["position"] = 2
        improved = compare(validate_snapshot(self.old), validate_snapshot(reordered))
        self.assertTrue(any(r["status"] == "improved" for r in improved))

    def test_missing_and_incomplete_pages(self):
        for remove in (True, False):
            bad = copy.deepcopy(self.new)
            if remove:
                bad["pages"].pop()
            else:
                bad["pages"][1]["status"] = "failed"
            with self.assertRaises(ValueError):
                validate_snapshot(bad)

    def test_duplicate_slot(self):
        self.new["pages"][0]["results"][1]["position"] = 1
        with self.assertRaises(ValueError):
            validate_snapshot(self.new)

    def test_optional_fields_and_unknown_rank(self):
        self.new["pages"][0]["results"][0]["placement"] = "unknown"
        first = validate_snapshot(self.new)["rows"][0]
        self.assertIsNone(first["placement_rank"])
        self.assertIsNone(first["price"])

    def test_comparison_context_must_match(self):
        self.new["market_context"] = "different ZIP"
        with self.assertRaises(ValueError):
            compare(validate_snapshot(self.old), validate_snapshot(self.new))

    def test_comparison_time_must_increase(self):
        with self.assertRaises(ValueError):
            compare(validate_snapshot(self.new), validate_snapshot(self.old))

    def test_bsr_requires_category(self):
        self.new["pages"][1]["results"][0]["bsr_category"] = None
        with self.assertRaises(ValueError):
            validate_snapshot(self.new)

    def test_report_and_formula_escape(self):
        self.new["pages"][0]["results"][0]["title"] = "=1+1"
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "report"
            summary = generate_report(validate_snapshot(self.new), validate_snapshot(self.old), base)
            self.assertEqual(summary["pages"], {"1": 2, "2": 1, "3": 2})
            self.assertTrue(summary["demo"])
            self.assertEqual(summary["newly_observed_asins"], 1)
            self.assertEqual(summary["not_observed_asins"], 1)
            with (base / "results.csv").open(encoding="utf-8-sig") as file:
                rows = list(csv.DictReader(file))
            self.assertEqual(len(rows), 5)
            self.assertEqual(rows[0]["title"], "'=1+1")
            self.assertTrue((base / "changes.csv").exists())
            with self.assertRaises(ValueError):
                generate_report(validate_snapshot(self.new), None, base)


if __name__ == "__main__":
    unittest.main()
