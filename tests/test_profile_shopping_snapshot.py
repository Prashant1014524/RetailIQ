import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.profile_shopping_snapshot import HEADERS, profile

ROW = [
    "1", "30", "Female", "Shirt", "Clothing", "55", "California", "M", "Blue",
    "Fall", "3.5", "Yes", "Standard", "No", "No", "3", "Cash", "Monthly",
]


class ShoppingSnapshotAuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name) / "snapshot.csv"

    def write_csv(self, rows, columns=HEADERS):
        with self.source.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(columns)
            writer.writerows(rows)

    def test_counts_missing_duplicates_and_flag_agreement(self):
        unrated = ROW.copy()
        unrated[0] = "2"
        unrated[10] = ""
        unrated[14] = "Yes"
        repeated_customer = ROW.copy()
        repeated_customer[5] = "10"
        self.write_csv([ROW, ROW, unrated, repeated_customer])
        before = self.source.read_bytes()
        result = profile(self.source)

        self.assertEqual(result["rows"], 4)
        self.assertEqual(result["exact_duplicate_rows"], 1)
        self.assertEqual(result["repeated_customer_id_rows"], 2)
        self.assertEqual(result["unique_valid_customer_ids"], 2)
        self.assertEqual(result["missing_by_column"]["Review Rating"]["percentage"], 25)
        self.assertEqual(result["missing_ratings_by_category"], {"Clothing": 1})
        self.assertEqual(result["invalid_rows"], 0)
        self.assertEqual(result["discount_promo_match"], {"matched_rows": 3, "compared_rows": 4})
        self.assertEqual(result["total_valid_purchase_amount_usd"], 175)
        self.assertEqual(self.source.read_bytes(), before)

    def test_counts_invalid_values_and_width(self):
        invalid = ROW.copy()
        invalid[1], invalid[2], invalid[5], invalid[10], invalid[13] = (
            "121", "", "NaN", "5.5", "?"
        )
        self.write_csv([invalid, ROW[:-1]])
        result = profile(self.source)

        self.assertEqual(result["invalid_rows"], 2)
        self.assertEqual(result["malformed_rows"], 1)
        self.assertEqual(result["invalid_or_missing_required_by_column"], {
            "Age": 1, "Gender": 1, "Purchase Amount (USD)": 1,
            "Review Rating": 1, "Discount Applied": 1,
        })
        self.assertEqual(result["numeric_statistics"]["Purchase Amount (USD)"], {"count": 0})
        self.assertEqual(result["discount_promo_match"]["compared_rows"], 0)

    def test_rejects_unrelated_schema(self):
        self.write_csv([], columns=["Customer ID"])
        with self.assertRaisesRegex(ValueError, "18 named"):
            profile(self.source)

    def test_accepts_reordered_headers_and_single_record(self):
        self.write_csv([ROW[::-1]], columns=HEADERS[::-1])
        result = profile(self.source)
        self.assertEqual(result["numeric_statistics"]["Age"]["q1"], 30)
        self.assertEqual(result["numeric_statistics"]["Age"]["iqr_flags"], 0)

    def test_cli_refuses_to_write_over_input(self):
        self.write_csv([ROW])
        before = self.source.read_bytes()
        script = Path(__file__).resolve().parents[1] / "scripts" / "profile_shopping_snapshot.py"
        result = subprocess.run(
            [sys.executable, script, self.source, "--output", self.source],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("output must differ", result.stderr)
        self.assertEqual(self.source.read_bytes(), before)
