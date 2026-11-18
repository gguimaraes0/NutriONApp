import sqlite3
import tempfile
import unittest
from pathlib import Path

from antropo import services
from antropo.errorlog import log_exception
from antropo.settings import Settings


class BackupTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_rotate_keeps_newest(self):
        for n in range(1, 6):
            (self.dir / f"nutrihr-backup-2025010{n}-120000.db").write_bytes(b"x")
        (self.dir / "antropo-backup-20240101-000000.db").write_bytes(b"x")
        (self.dir / "outro.txt").write_text("não mexer")
        removed = services.rotate_backups(self.dir, 3)
        left = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(len(removed), 3)
        self.assertIn("outro.txt", left)
        self.assertIn("nutrihr-backup-20250105-120000.db", left)
        self.assertNotIn("antropo-backup-20240101-000000.db", left)

    def test_auto_backup_only_when_changed(self):
        conn = sqlite3.connect(":memory:")
        self.assertIsNone(services.auto_backup(conn, self.dir / "b", 5))       # nada mudou
        conn.execute("create table t(a)"); conn.execute("insert into t values (1)"); conn.commit()
        dest = services.auto_backup(conn, self.dir / "b", 5)
        self.assertTrue(dest and dest.exists())
        copy = sqlite3.connect(str(dest))
        self.assertEqual(copy.execute("select a from t").fetchone()[0], 1)
        copy.close()

    def test_auto_backup_never_raises(self):
        conn = sqlite3.connect(":memory:")
        conn.execute("create table t(a)"); conn.commit()
        blocker = self.dir / "arquivo"; blocker.write_text("x")          # pasta impossível de criar
        self.assertIsNone(services.auto_backup(conn, blocker / "sub", 5))

    def test_settings_backup_keep_validation(self):
        Settings(backup_keep=5).validate()
        for bad in (0, 101, True, "10"):
            with self.assertRaises(ValueError):
                Settings(backup_keep=bad).validate()


class LogTest(unittest.TestCase):
    def test_log_and_truncate(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "app.log"
            try:
                1 / 0
            except ZeroDivisionError as e:
                text = log_exception(path, type(e), e, e.__traceback__, "1.0.0")
            self.assertIn("ZeroDivisionError", text)
            self.assertIn("ZeroDivisionError", path.read_text(encoding="utf-8"))
            path.write_text("x" * 600_000, encoding="utf-8")
            log_exception(path, ValueError, ValueError("a"), None)
            self.assertLess(path.stat().st_size, 400_000)

    def test_unwritable_log_returns_none(self):
        with tempfile.TemporaryDirectory() as d:
            blocker = Path(d) / "f"; blocker.write_text("x")
            self.assertIsNone(log_exception(blocker / "x.log", ValueError, ValueError("a"), None))


if __name__ == "__main__":
    unittest.main()
