import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gw2_launcher import core, extras

XML = ('<OPTION Name="shaders" Registered="True" Type="Enum" Value="high">\n'
       '<OPTION Name="gamma" Registered="True" Type="Float" Value="1">\n')


class ExtrasTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for target, value in (("LOG_DIR", self.root / "state"), ("save_config", mock.Mock()),
                              ("prefix_pids", mock.Mock(return_value=[]))):
            patch = mock.patch.object(core, target, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.accounts = [core.new_account(n, str(self.root / n)) for n in ("main", "alt")]
        self.config = {"accounts": self.accounts, "prefix_root": str(self.root)}
        for account, extra in zip(self.accounts, ("main", "alt")):
            path = Path(account["prefix"]) / extras.GRAPHICS_FILE
            path.parent.mkdir(parents=True)
            path.write_text(XML + extra)

    def test_marker_resets_with_the_next_day(self):
        alt = self.accounts[1]
        self.assertFalse(extras.played_today(alt))
        extras.mark_played(alt)
        self.assertTrue(extras.played_today(alt))
        with mock.patch.object(extras, "today", return_value="2999-01-01"):
            self.assertFalse(extras.played_today(alt))

    def test_groups_follow_rename_and_remove(self):
        main, alt = self.accounts
        extras.save_group(self.config, "dailies", [alt, main])
        core.rename_account(self.config, alt, "renamed")
        self.assertEqual(extras.group_accounts(self.config, "dailies"), [main, alt])
        core.remove_account(self.config, alt)
        self.assertEqual(self.config["groups"]["dailies"], ["main"])
        self.assertIs(core.find_account(self.config, "main"), main)

    def test_low_graphics_can_be_restored(self):
        alt = self.accounts[1]
        path = Path(alt["prefix"]) / extras.GRAPHICS_FILE
        original = path.read_text()
        extras.low_graphics(alt)
        self.assertIn('Name="shaders" Registered="True" Type="Enum" Value="low"', path.read_text())
        self.assertIn('Type="Float" Value="1"', path.read_text())
        extras.copy_main_graphics(self.config, alt)
        self.assertTrue(path.read_text().endswith("main"))
        extras.restore_graphics(alt)
        self.assertEqual(path.read_text(), original)

    def test_shortcut_quotes_names(self):
        path = extras.create_shortcut("x", group='50% "raid"', folder=self.root)
        line = next(l for l in path.read_text().splitlines() if l.startswith("Exec="))
        self.assertTrue(line.endswith('"--group" "50%% \\\\"raid\\\\""'), line)


if __name__ == "__main__":
    unittest.main()
