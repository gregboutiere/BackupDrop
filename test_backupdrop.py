"""Run against temporary folders only: python -m unittest -v."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
import app as bd

qt = QApplication.instance() or QApplication([])
qt.setStyle("Fusion")


class BackupTests(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        root = Path(self.scratch.name)
        self.src, self.dst = root / "source", root / "destination"
        self.src.mkdir()
        self.dst.mkdir()

    def run_worker(self, src=None, dst=None, mirror=False):
        worker = bd.SyncWorker(str(src or self.src), str(dst or self.dst), mirror)
        worker.run()
        return worker.stats

    def test_copy_update_and_normal_mode_never_prunes(self):
        f = self.src / "photos" / "été.txt"
        f.parent.mkdir()
        f.write_bytes(b"one")
        (self.dst / "older.txt").write_bytes(b"keep")
        self.assertEqual(self.run_worker().copied, 1)
        self.assertEqual(self.run_worker().skipped, 1)
        f.write_bytes(b"updated")
        self.assertEqual(self.run_worker().updated, 1)
        self.assertEqual((self.dst / "photos" / "été.txt").read_bytes(), b"updated")
        self.assertEqual((self.dst / "older.txt").read_bytes(), b"keep")

    def test_mirror_only_prunes_destination_and_only_after_success(self):
        (self.src / "live.txt").write_bytes(b"hello")
        extra = self.dst / "extra.txt"
        extra.write_bytes(b"safe")
        with patch.object(bd.shutil, "copy2", side_effect=OSError("simulated copy failure")):
            self.assertEqual(self.run_worker(mirror=True).errors, 1)
        self.assertTrue(extra.exists())
        self.assertEqual(self.run_worker(mirror=True).copied, 1)
        self.assertFalse(extra.exists())
        self.assertTrue((self.src / "live.txt").exists())

    def test_nested_paths_rejected_in_both_directions(self):
        nested = self.src / "nested"
        nested.mkdir()
        sentinel = self.src / "outside.txt"
        sentinel.write_bytes(b"keep")
        self.assertEqual(self.run_worker(src=nested, dst=self.src, mirror=True).errors, 1)
        self.assertEqual(self.run_worker(dst=nested, mirror=True).errors, 1)
        self.assertEqual(sentinel.read_bytes(), b"keep")

    def test_window_and_threaded_backup(self):
        fake_config = self.src.parent / "test-config.json"
        (self.src / "document.txt").write_text("hello")
        with patch.object(bd, "CONFIG_FILE", fake_config):
            win = bd.BackupDropApp()
            try:
                win.show()
                qt.processEvents()
                win.source_zone.set_path(str(self.src))
                win.destination_zone.set_path(str(self.dst))
                QTest.mouseClick(win.options_button, Qt.LeftButton)
                self.assertTrue(win.options_panel.isVisible())
                self.assertFalse(win.mirror_checkbox.isChecked())
                win.mirror_checkbox.setChecked(True)
                self.assertTrue(win.mirror_warning.isVisible())
                win.mirror_checkbox.setChecked(False)
                win.auto_unit.setCurrentText("jours")
                win.auto_interval.setValue(365)
                win.auto_checkbox.setChecked(True)
                self.assertTrue(win.auto_timer.isActive())
                self.assertGreater(win.auto_due-time.monotonic(), 364*86400)
                win.auto_checkbox.setChecked(False)
                QTest.mouseClick(win.sync_button, Qt.LeftButton)
                deadline = time.monotonic()+6
                while win.status.text() != "Terminé" and time.monotonic()<deadline:
                    qt.processEvents()
                    QTest.qWait(15)
                self.assertEqual(win.status.text(), "Terminé")
                self.assertTrue(win.worker.wait(1000))
                self.assertEqual(win.percent.text(), "100 %")
                self.assertIn("document.txt", win.log_box.toPlainText())
                self.assertEqual((self.dst / "document.txt").read_text(), "hello")
            finally:
                if win.worker:
                    win.worker.wait(1000)
                win.close()


if __name__ == "__main__":
    unittest.main()
