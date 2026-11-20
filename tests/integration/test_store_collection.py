import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg
from shapely.geometry import Polygon

from scripts import collect_store_list as collector


def page(number, total, items, month="202609"):
    return json.dumps({
        "header": {"resultCode": "00", "stdrYm": month},
        "body": {"pageNo": number, "numOfRows": "2", "totalCount": total, "items": items},
    }).encode()


def item(identifier, longitude=127.0, latitude=37.5):
    return {"bizesId": identifier, "bizesNm": "Test store", "lon": longitude, "lat": latitude}


class StoreCollectionTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.archive = Path(directory.name)
        self.boundary = Polygon([(127, 37.5), (127.01, 37.5), (127, 37.51), (127, 37.5)])

    def test_joins_pages_and_accounts_for_edge_outside_and_missing_coordinate(self):
        payloads = {
            1: page(1, 4, [item("edge"), item("inside", 127.003, 37.503)]),
            2: page(2, 4, [item("outside", 127.009, 37.509), item("unmapped", "nan")]),
        }
        month, total, unmapped, outside, stores = collector.collect(
            self.boundary, lambda number, _: payloads[number], self.archive)
        self.assertEqual((month, total, unmapped, outside), ("202609", 4, 1, 1))
        self.assertEqual([row[0] for row in stores], ["edge", "inside"])
        self.assertEqual((self.archive / "page-002.json").read_bytes(), payloads[2])

    def test_rejects_repeated_rows_or_a_changing_reference_month(self):
        initial = page(1, 3, [item("one"), item("two")])
        for next_page, reason in (
            (page(2, 3, [item("one")]), "duplicate_source_id"),
            (page(2, 3, [item("three")], "202607"), "inconsistent_pagination"),
        ):
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(collector.CollectionError, reason):
                    collector.collect(self.boundary, lambda number, _: (initial, next_page)[number - 1], self.archive)

    def test_accepts_explicit_zero_and_refuses_unbounded_collection(self):
        _, total, _, _, stores = collector.collect(
            self.boundary, lambda number, _: page(number, 0, []), self.archive)
        self.assertEqual((total, stores), (0, []))
        with patch.object(collector, "MAX_PAGES", 1):
            with self.assertRaisesRegex(collector.CollectionError, "page_budget_exceeded"):
                collector.collect(self.boundary, lambda number, _: page(number, 3, [item("one"), item("two")]), self.archive)


@unittest.skipUnless(os.environ.get("D12_TEST_DSN"), "requires an isolated PostgreSQL test DB")
class StorePostgresTest(unittest.TestCase):
    def test_replay_and_interruption_keep_one_row_per_business(self):
        area = str(9_000_000 + uuid4().int % 1_000_000)
        source = "semas_store:" + area
        polygon = Polygon([(127, 37.5), (127.01, 37.5), (127, 37.51), (127, 37.5)])
        with tempfile.TemporaryDirectory() as directory, psycopg.connect(
                os.environ["D12_TEST_DSN"], autocommit=True, connect_timeout=10) as connection:
            def sync(request):
                return collector.synchronize(connection, area, polygon, "0" * 64, request, Path(directory))

            def interrupted(number, _):
                if number == 2:
                    raise collector.CollectionError("source_connection_error")
                return page(1, 3, [item("A"), item("B")])

            try:
                initial = sync(lambda number, _: page(number, 1, [item("A")]))
                replay = sync(lambda number, _: page(number, 1, [item("A")]))
                self.assertNotEqual(initial["runId"], replay["runId"])
                with self.assertRaisesRegex(collector.CollectionError, "source_connection_error"):
                    sync(interrupted)
                rows = connection.execute(
                    "SELECT business_id, run_id FROM store_listing WHERE area_code=%s", (area,)).fetchall()
                self.assertEqual([(row[0], str(row[1])) for row in rows], [("A", replay["runId"])])
                active = connection.execute(
                    "SELECT run_id, store_count FROM store_snapshot WHERE area_code=%s", (area,)).fetchone()
                self.assertEqual((str(active[0]), active[1]), (replay["runId"], 1))
                failure = connection.execute("""
                    SELECT status, failure_reason FROM collection_run WHERE source=%s
                    ORDER BY started_at DESC, id DESC LIMIT 1
                    """, (source,)).fetchone()
                self.assertEqual(failure, ("failed", "source_connection_error"))
            finally:
                connection.execute("DELETE FROM store_listing WHERE area_code=%s", (area,))
                connection.execute("DELETE FROM store_snapshot WHERE area_code=%s", (area,))
                connection.execute("DELETE FROM collection_run WHERE source=%s", (source,))
