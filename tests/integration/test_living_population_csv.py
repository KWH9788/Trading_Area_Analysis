import csv
import io
import unittest

from scripts.load_living_population_2025 import COMMON_COLUMNS, read_header, write_rows


class LivingPopulationCsvTest(unittest.TestCase):
    def test_reads_both_archived_header_encodings(self):
        header = ','.join(f'"{name}"' for name in COMMON_COLUMNS) + '\r\n'
        for raw in (header.encode('utf-8-sig'), ('?' + header).encode('cp949')):
            self.assertEqual(read_header(raw), COMMON_COLUMNS)

    def test_keeps_named_field_values_and_discards_empty_suffix(self):
        source = io.StringIO('"20250101","00","00123456","18.1200","*","",\r\n')
        destination = io.StringIO()
        write_rows(source, destination, 6, 'test.csv')
        self.assertEqual(list(csv.reader(io.StringIO(destination.getvalue()))), [
            ['20250101', '00', '00123456', '18.1200', '*', ''],
        ])

    def test_rejects_short_rows_and_nonempty_unnamed_fields(self):
        for raw in ('1\n', '1,2,unexpected\n'):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'row 2'):
                write_rows(io.StringIO(raw), io.StringIO(), 2, 'test.csv')
