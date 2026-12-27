import os
import subprocess
import sys
import tempfile
import time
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


class CleanupTest(unittest.TestCase):

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.account = core.new_account("alt", temp.name)
        patch = mock.patch.object(core, "LOG_DIR", Path(temp.name))
        patch.start()
        self.addCleanup(patch.stop)

    def start(self, script):
        env = dict(os.environ, STEAM_COMPAT_DATA_PATH=self.account["prefix"])
        process = subprocess.Popen([sys.executable, "-c", script], env=env, stdout=subprocess.PIPE)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        process.stdout.readline()
        return process

    def test_leftovers_are_closed_only_after_the_game_was_gone_for_a_while(self):
        polite = self.start("import time; print(flush=True); time.sleep(60)")
        stubborn = self.start("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN);"
                              "print(flush=True); time.sleep(60)")
        cleanup = extras.Cleanup()
        self.assertFalse(cleanup.check(self.account, False, 0))
        cleanup.check(self.account, True, 100)
        self.assertFalse(cleanup.check(self.account, False, 110))
        self.assertIsNone(polite.poll())

        self.assertTrue(cleanup.check(self.account, False, 116))
        self.assertEqual(polite.wait(timeout=5), -15)
        time.sleep(0.2)
        self.assertIsNone(stubborn.poll())
        cleanup.check(self.account, False, 127)
        self.assertEqual(stubborn.wait(timeout=5), -9)
        notes = (core.LOG_DIR / "stop.log").read_text().splitlines()
        self.assertEqual(len(notes), 2)
        self.assertIn("(forced)", notes[1])

    def test_a_new_start_is_left_alone(self):
        cleanup = extras.Cleanup()
        cleanup.check(self.account, True, 100)
        cleanup.forget(self.account)
        process = self.start("import time; print(flush=True); time.sleep(60)")
        self.assertFalse(cleanup.check(self.account, False, 200))
        self.assertIsNone(process.poll())


if __name__ == "__main__":
    unittest.main()
