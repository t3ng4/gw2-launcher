import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtGui import QColor, QImage
from PyQt6.QtWidgets import QApplication

from gw2_launcher import core, marks

app = QApplication.instance() or QApplication([])


class MarksTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for target, value in (("CONFIG_DIR", self.root / "config"), ("save_config", mock.Mock())):
            patch = mock.patch.object(core, target, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.account = {"name": "Main"}

    def test_own_picture_is_copied_small_and_removed_again(self):
        source = self.root / "big.png"
        image = QImage(600, 300, QImage.Format.Format_ARGB32)
        image.fill(QColor("red"))
        image.save(str(source))

        marks.set_picture({}, self.account, str(source))
        stored = Path(self.account["icon"])
        self.assertEqual(stored.parent, marks.picture_dir())
        self.assertEqual(QImage(str(stored)).width(), marks.STORED_SIZE)

        marks.set_picture({}, self.account, "class:Guardian")
        self.assertFalse(stored.exists())
        self.assertTrue(source.exists())

    def test_badges_and_unreadable_files(self):
        self.assertEqual(len(marks.CLASSES), 9)
        self.assertFalse(marks.picture("class:Guardian").isNull())
        self.assertTrue(marks.picture("class:Unknown").isNull())
        self.assertFalse(marks.row_icon(self.account).isNull())
        with self.assertRaises(core.LauncherError):
            marks.set_picture({}, self.account, str(self.root / "missing.png"))


if __name__ == "__main__":
    unittest.main()
