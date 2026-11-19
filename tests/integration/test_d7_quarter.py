import csv
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from evals.check_d7_quarter import SALES_COLUMNS, read_source


class D7QuarterFileTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.row = ("20251", "A", "3110002", "CS100010", "독립문역 1번", "0", "1")
        self.manifest = {
            "version": "test-input",
            "quarters": ["20251"],
            "areas": {"3110002": "독립문역 1번"},
            "area_type": "A",
            "industry": "CS100010",
            "sources": {"sales": {"archive": "sales.zip", "downloaded_at": "2026-11-19T05:00:00Z",
                                  "rows": {"20251": 1}}},
        }

    def write_archive(self, rows):
        payload = io.StringIO(newline="")
        writer = csv.writer(payload)
        writer.writerow(SALES_COLUMNS.values())
        writer.writerows(rows)
        archive = self.directory / "sales.zip"
        with ZipFile(archive, "w") as zipped:
            zipped.writestr("sales.csv", payload.getvalue().encode("cp949"))
        self.manifest["sources"]["sales"]["sha256"] = hashlib.sha256(archive.read_bytes()).hexdigest()

    def test_preserves_zero_in_selected_row(self):
        self.write_archive([self.row])
        rows, report = read_source(self.directory, self.manifest, "sales")
        row, *_ = rows[("sales", "20251", "3110002", "CS100010")]
        self.assertEqual(row["THSMON_SELNG_AMT"], 0)
        self.assertEqual(report["selected"], 1)

    def test_rejects_missing_duplicate_and_invalid_selected_rows(self):
        for rows, error in (
            ([], "coverage mismatch"),
            ([self.row, self.row], "duplicate candidate key"),
            ([(*self.row[:-2], "", "1")], "invalid THSMON_SELNG_AMT"),
        ):
            with self.subTest(error=error):
                self.write_archive(rows)
                with self.assertRaisesRegex(ValueError, error):
                    read_source(self.directory, self.manifest, "sales")

    def test_rejects_archive_when_hash_differs(self):
        self.write_archive([self.row])
        self.manifest["sources"]["sales"]["sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
            read_source(self.directory, self.manifest, "sales")
