import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_price_pipeline import DEC13_PUBLISHED, RATES, read
from disney_rate_converter import process_prices

ROOT = Path(__file__).resolve().parents[1]
# Freeze the reference feeds: the live main-branch snapshots change every week.
RAW = "archive/2026/12/disneyplus_prices_20261220_103956.json"
PROCESSED = "archive/2026/12/disneyplus_prices_processed_20261220_103956.json"


class PublishGuardTests(unittest.TestCase):
    def run_guard(self, stage, previous, candidate):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            base = tmp / "baseline.json"
            current = tmp / "current.json"
            summary = tmp / "summary.md"
            base.write_text(json.dumps(previous), encoding="utf-8")
            if candidate is not None:
                current.write_text(json.dumps(candidate), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(ROOT / "disney_publish_guard.py"), stage, str(base), str(current)],
                env={**os.environ, "GITHUB_STEP_SUMMARY": str(summary)},
                text=True, encoding="utf-8", capture_output=True,
            )
            self.assertTrue(result.stdout, result.stderr)
            self.assertIn(result.stdout.strip(), summary.read_text(encoding="utf-8"))
            return result.returncode, result.stdout

    def test_complete_archive_passes_both_stages_even_after_reprocessing(self):
        raw = read("archive/2026/12/disneyplus_prices_20261206_081534.json")
        for stage, old, candidate, count in [
            ("raw", read(RAW), raw, 101),
            ("processed", read(PROCESSED), process_prices(raw, RATES), 101),
        ]:
            with self.subTest(stage=stage):
                rc, report = self.run_guard(stage, old, candidate)
                self.assertEqual(rc, 0, report)
                self.assertIn(f"保留 {count}/{count}", report)

    def test_taiwan_only_is_blocked_at_either_stage(self):
        for stage, name, count in [("raw", RAW, 101), ("processed", PROCESSED, 101)]:
            with self.subTest(stage=stage):
                old = read(name)
                rc, report = self.run_guard(stage, old, {"TW": old["TW"]})
                self.assertEqual(rc, 1)
                self.assertIn(f"保留 1/{count}", report)
                missing = next(line for line in report.splitlines() if line.startswith("缺失市场："))
                self.assertEqual(set(missing.removeprefix("缺失市场：").split(", ")),
                                 {code for code in old if len(code) == 2} - {"TW"})

    def test_old_processed_archive_cannot_replace_restored_market_coverage(self):
        rc, report = self.run_guard("processed", read(PROCESSED), read(DEC13_PUBLISHED))
        self.assertEqual(rc, 1, report)
        self.assertIn("保留 81/101", report)

    def test_new_markets_cannot_replace_missing_ones(self):
        row = [{"plan": "Disney+ Standard", "price": "Monthly: USD 1.99"}]
        old = dict.fromkeys(["AA", "AB", "AC", "AD", "AE", "AF", "AG", "AH", "AI", "AJ"], row)
        boundary = {code: rows for code, rows in old.items() if code != "AJ"}
        rc, report = self.run_guard("raw", old, {**boundary, "BA": row})
        self.assertEqual(rc, 0, report)
        del boundary["AI"]
        rc, report = self.run_guard("raw", old, {**boundary, "BA": row, "BB": row})
        self.assertEqual(rc, 1)
        self.assertIn("缺失市场：AI, AJ", report)

    def test_invalid_quotes_and_metadata_do_not_count(self):
        good = {"plans": [{"plan_name": "Disney+ Standard", "annual_price_cny": "CNY 10.50"}]}
        old = dict.fromkeys(["CA", "JP", "TW"], good)
        candidate = {"CA": good, "JP": {"plans": []},
                     "TW": {"plans": [{"plan_name": "Disney+ Standard", "monthly_price_cny": "CNY 0",
                                       "annual_price_cny": "CNY NaN"}]}, "_metadata": good}
        rc, report = self.run_guard("processed", old, candidate)
        self.assertEqual(rc, 1)
        self.assertIn("缺失市场：JP, TW", report)

    def test_missing_candidate_and_empty_baseline_fail_closed(self):
        old = {"TW": [{"plan": "Disney+ Standard", "price": "NTD 285/month"}]}
        for previous, candidate in [(old, None), ({}, old)]:
            rc, report = self.run_guard("raw", previous, candidate)
            self.assertEqual(rc, 1, report)
