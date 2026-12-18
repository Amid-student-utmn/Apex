"""Проверки для свежей учебной базы. Никаких записей и сбросов данных."""

import unittest

from app import connect
from forms import milliseconds, parse_field, seconds
from queries import HISTORY, PROTOCOL, RECORDS, USAGE


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.db = connect()
        self.addCleanup(self.db.close)
        self.db.execute("SET TRANSACTION READ ONLY")

    def test_counts(self):
        row = self.db.execute("""
            SELECT (SELECT COUNT(*) FROM drivers) AS drivers,
                   (SELECT COUNT(*) FROM tracks) AS tracks,
                   (SELECT COUNT(*) FROM kart_models) AS models,
                   (SELECT COUNT(*) FROM karts) AS karts,
                   (SELECT COUNT(*) FROM heats) AS heats,
                   (SELECT COUNT(*) FROM results) AS results
        """).fetchone()
        self.assertEqual(list(row.values()), [20, 3, 4, 12, 20, 120])

    def test_protocol(self):
        last = self.db.execute("SELECT id FROM heats ORDER BY started_at DESC, id DESC LIMIT 1")
        self.assertEqual(last.fetchone()["id"], 104)
        rows = self.db.execute(PROTOCOL, (104,)).fetchall()
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["full_name"], "Илья Орлов")
        self.assertEqual(rows[0]["kart_no"], 7)
        self.assertEqual(rows[0]["best_lap_ms"], 42318)
        self.assertEqual(rows[1]["full_name"], "Вера Соколова")
        self.assertEqual(rows[1]["kart_no"], 12)
        self.assertEqual(rows[1]["best_lap_ms"], 42604)
        self.assertEqual(rows[1]["gap_ms"], 286)

    def test_shared_places(self):
        rows = self.db.execute(PROTOCOL, (101,)).fetchall()
        self.assertEqual([r["place"] for r in rows[:3]], [1, 1, 3])

    def test_track_records(self):
        rows = self.db.execute(RECORDS).fetchall()
        self.assertEqual([r["ms"] for r in rows], [42167, 61007, 35120, 35120])
        self.assertEqual(rows[0]["full_name"], "Лев Бородин")
        self.assertEqual(rows[0]["heat_id"], 102)
        self.assertEqual({r["driver_id"] for r in rows if r["track_id"] == 3}, {9, 11})

    def test_history_and_unused_kart(self):
        rows = self.db.execute(HISTORY, (8,)).fetchall()
        self.assertEqual([r["kart_no"] for r in rows[:2]], [7, 12])
        self.assertEqual(self.db.execute(HISTORY, (20,)).fetchall(), [])
        usage = self.db.execute(USAGE).fetchall()
        self.assertEqual([k["kart_no"] for k in usage if k["starts"] == 0], [19])
        self.assertEqual(sum(k["starts"] for k in usage), 120)

    def test_seconds(self):
        for value in ("42.318", "42,318"):
            self.assertEqual(milliseconds(value), 42318)
        self.assertEqual(seconds(42100), "42,100")
        self.assertEqual(seconds(61007), "61,007")
        for value in ("0", "-1", "42.0001", "1e3", "", "2147483.648"):
            with self.assertRaises(ValueError):
                milliseconds(value)

    def test_local_start(self):
        for time in ("00:00", "18:30", "23:59:59"):
            value = "2026-12-14T" + time
            start = parse_field("started_at", value)
            self.assertEqual(start.isoformat(), value if len(time) == 8 else value + ":00")
        for time in ("24:00", "18", "18:30:10.001", "18:30:00.0000009", "18:30+05:00"):
            with self.assertRaises(ValueError):
                parse_field("started_at", "2026-12-14T" + time)
