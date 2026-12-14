import concurrent.futures
import os
from pathlib import Path
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import park

NOW = 1_750_000_000


class ParkTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "park.db"
        self.db = park.connect(self.path)
        self.addCleanup(self.db.close)
        park.initialize(self.db)

    def admit(self, code, request="R", ride=1, operator=1, height=120, at=NOW):
        return park.admit(self.db, request, ride, operator, code, height, at)

    def test_exact_height_and_consumption(self):
        self.assertEqual(self.admit("OK"), "ADMITTED")
        self.assertEqual(self.db.execute("SELECT status FROM ticket WHERE code='OK'").fetchone(),
                         ("USED",))
        self.assertEqual(self.admit("OK", request="R2"), "INVALID_TICKET")

    def test_height_below_limit(self):
        self.assertEqual(self.admit("LOW", height=119), "HEIGHT_TOO_LOW")
        self.assertEqual(self.db.execute("SELECT status FROM ticket WHERE code='LOW'").fetchone(),
                         ("PAID",))

    def test_unavailable_attraction(self):
        self.assertEqual(self.admit("WRONG", ride=2), "NOT_OPEN")

    def test_expired_qualification(self):
        self.assertEqual(self.admit("OK", operator=2), "NOT_QUALIFIED")

    def test_wrong_missing_refunded_and_expired_ticket(self):
        for code in ("WRONG", "UNKNOWN", "REFUND", "EXPIRED"):
            with self.subTest(code=code):
                self.assertEqual(self.admit(code, request=code), "INVALID_TICKET")

    def test_replay_and_conflicting_replay(self):
        self.assertEqual(self.admit("OK"), "ADMITTED")
        self.assertEqual(self.admit("OK"), "ADMITTED")
        with self.assertRaises(ValueError):
            self.admit("OK", height=121)
        self.assertEqual(self.db.execute("SELECT count(*) FROM admission_log").fetchone(), (1,))

    def test_rollback_on_failed_journal_write(self):
        self.db.executescript(
            "CREATE TRIGGER test_failure BEFORE INSERT ON admission_log BEGIN"
            " SELECT RAISE(ABORT,'test failure'); END;"
        )
        with self.assertRaises(sqlite3.IntegrityError):
            self.admit("ROLL")
        self.assertEqual(self.db.execute("SELECT status FROM ticket WHERE code='ROLL'").fetchone(),
                         ("PAID",))

    def test_parallel_admission_of_one_ticket(self):
        def work(id_):
            connection = park.connect(self.path)
            try:
                return park.admit(connection, id_, 1, 1, "RACE", 120, NOW)
            finally:
                connection.close()
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            result = list(pool.map(work, ["A", "B"]))
        self.assertCountEqual(result, ["ADMITTED", "INVALID_TICKET"])

    def test_status_event_and_noop(self):
        self.assertTrue(park.change_status(self.db, 1, "MAINTENANCE", NOW))
        self.assertFalse(park.change_status(self.db, 1, "MAINTENANCE", NOW))
        self.assertEqual(self.admit("OK"), "NOT_OPEN")
        self.assertEqual(self.db.execute("SELECT old_status,new_status FROM status_event").fetchall(),
                         [("OPEN", "MAINTENANCE")])

    def test_summary_excludes_end(self):
        self.assertEqual(self.admit("LOW", at=NOW+1), "ADMITTED")
        self.assertEqual(self.admit("OK", at=NOW+2, request="R2", height=119), "HEIGHT_TOO_LOW")
        self.assertEqual(park.summarize(self.db, 1, NOW, NOW+2), {"ADMITTED": 1, "REFUSED": 0})
        self.assertEqual(park.summarize(self.db, 1, NOW, NOW+3), {"ADMITTED": 1, "REFUSED": 1})

    def test_integrity_and_invalid_input(self):
        with self.assertRaises(ValueError):
            self.admit("OK", height=0)
        with self.assertRaises(ValueError):
            self.admit("OK", operator=99)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute("INSERT INTO qualification VALUES (99,1,1900000000)")
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(), [])
        self.assertEqual(self.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))

    @unittest.skipUnless(os.environ.get("PARK_JAVA"), "PARK_JAVA is not configured")
    def test_java_sqlite_interoperability(self):
        prefix = shlex.split(os.environ["PARK_JAVA"])
        def call(*args, expected=0):
            run = subprocess.run([*prefix, str(self.path), *map(str, args)],
                                 text=True, capture_output=True, check=False)
            self.assertEqual(run.returncode, expected, run.stderr)
            return run.stdout.strip()

        self.assertEqual(self.admit("OK", request="shared"), "ADMITTED")
        self.assertEqual(call("admit", "shared", 1, 1, "OK", 120, NOW), "ADMITTED")
        self.assertEqual(call("admit", "java-low", 1, 1, "LOW", 119, NOW), "HEIGHT_TOO_LOW")
        self.assertEqual(call("admit", "expired", 1, 1, "EXPIRED", 120, NOW), "INVALID_TICKET")
        self.assertEqual(call("admit", "qual", 1, 2, "LOW", 120, NOW), "NOT_QUALIFIED")
        self.assertEqual(call("admit", "java-ok", 1, 1, "LOW", 120, NOW), "ADMITTED")
        self.assertEqual(self.admit("LOW", request="java-ok"), "ADMITTED")
        self.assertEqual(call("status", 1, "CLOSED", NOW), "true")
        self.assertEqual(call("status", 1, "CLOSED", NOW), "false")
        self.assertEqual(call("admit", "closed", 1, 1, "ROLL", 120, NOW), "NOT_OPEN")
        self.assertEqual(call("summary", 1, NOW, NOW+1), "ADMITTED=2 REFUSED=4")
        self.assertEqual(park.summarize(self.db, 1, NOW, NOW+1), {"ADMITTED": 2, "REFUSED": 4})


if __name__ == "__main__":
    unittest.main()
