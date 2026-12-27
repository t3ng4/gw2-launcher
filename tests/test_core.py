import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gw2_launcher import core


class CoreTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        main = self.root / "compatdata/main"
        (main / core.APPDATA).mkdir(parents=True)
        (main / core.DOCUMENTS).mkdir(parents=True)
        (main / core.APPDATA / "Local.dat").write_text("main login")
        (main / core.DOCUMENTS / "keep.txt").write_text("shared")
        self.config = {
            "steam_dir": "/steam", "game_dir": "/lib/steamapps/common/Guild Wars 2",
            "proton_dir": "/steam/Proton - Experimental", "runtime_dir": "/steam/Runtime",
            "libraries": ["/lib"], "prefix_root": str(self.root / "prefixes"),
            "launch_options": 'XMODIFIERS="" "/w/wrapper" %command% -provider Portal -dx11',
            "stagger_seconds": 0, "accounts": [core.new_account("Main", str(main))],
        }
        patch = mock.patch.object(core, "save_config")
        patch.start()
        self.addCleanup(patch.stop)

    def test_command_matches_steam_expansion(self):
        line = core.build_command(self.config, self.config["accounts"][0], share_archive=True)
        words = shlex.split(line)
        self.assertEqual(words[:3], ["XMODIFIERS=", "/w/wrapper", "/steam/Runtime/_v2-entry-point"])
        self.assertIn("/lib/steamapps/common/Guild Wars 2/Gw2-64.exe", words)
        self.assertEqual(words[-5:], ["-provider", "Portal", "-dx11", "-autologin", "-shareArchive"])

    def test_each_account_gets_its_own_login_and_shares_documents(self):
        alt = core.add_account(self.config, "Alt One")
        prefix = Path(alt["prefix"])
        self.assertFalse(alt["autologin"])
        self.assertTrue((prefix / core.DOCUMENTS).is_symlink())
        (prefix / core.APPDATA / "Local.dat").write_text("alt login")
        main = Path(self.config["accounts"][0]["prefix"])
        self.assertEqual((main / core.APPDATA / "Local.dat").read_text(), "main login")
        self.assertEqual(core.build_env(self.config, alt)["STEAM_COMPAT_DATA_PATH"], str(prefix))

        core.refresh_account(self.config, alt)
        self.assertEqual((prefix / core.APPDATA / "Local.dat").read_text(), "alt login")

        core.remove_account(self.config, alt, delete_files=True)
        self.assertFalse(prefix.exists())
        self.assertEqual((main / core.DOCUMENTS / "keep.txt").read_text(), "shared")

    def test_main_account_is_protected(self):
        main = self.config["accounts"][0]
        with self.assertRaises(core.LauncherError):
            core.remove_account(self.config, main, delete_files=True)
        with self.assertRaises(core.LauncherError):
            core.refresh_account(self.config, main)

    def test_detects_debian_layout_with_custom_proton(self):
        home = self.root / "home"
        steam = home / ".steam/debian-installation"
        game = steam / "steamapps/common/Guild Wars 2"
        tool = steam / "compatibilitytools.d/GE-Proton-folder"
        for folder in (game, tool, steam / "config", steam / "steamapps/common/Runtime"):
            folder.mkdir(parents=True)
        (game / "Gw2-64.exe").touch()
        (tool / "proton").touch()
        (tool / "toolmanifest.vdf").write_text('"manifest" { "require_tool_appid" "42" }')
        (tool / "compatibilitytool.vdf").write_text(
            '"compatibilitytools" { "compat_tools" { "GE-Name" { "install_path" "." } } }')
        for app, folder in (("1284210", "Guild Wars 2"), ("42", "Runtime")):
            (steam / f"steamapps/appmanifest_{app}.acf").write_text(
                f'"AppState" {{ "installdir" "{folder}" }}')
        (steam / "config/config.vdf").write_text(
            '"InstallConfigStore" { "Software" { "Valve" { "Steam" { "CompatToolMapping" '
            '{ "1284210" { "name" "GE-Name" } } } } } }')

        with mock.patch.object(core.Path, "home", return_value=home):
            found = core.detect()
        self.assertEqual(found["proton_dir"], str(tool))
        self.assertEqual(found["runtime_dir"], str(steam / "steamapps/common/Runtime"))
        self.assertEqual(found["launch_options"], "%command%")
        self.assertEqual(found["prefix_root"], str(steam / "GW2Launcher/prefixes"))

        used = self.root / "Proton Used"
        used.mkdir()
        (used / "proton").touch()
        prefix = steam / "steamapps/compatdata/1284210"
        prefix.mkdir(parents=True)
        (prefix / "config_info").write_text(f"11.0\n{used}/files/share/fonts/\n")
        self.assertEqual(core._proton_dir(steam, [steam], prefix), used)

    def test_valve_proton_folder_names(self):
        names = {"proton_9": "Proton 9.0*", "proton_10": "Proton 10.0*",
                 "proton_63": "Proton 6.3*", "proton_513": "Proton 5.13*",
                 "proton_experimental": "Proton - Experimental"}
        for name, folder in names.items():
            self.assertEqual(core._valve_folder(name), folder)

    def test_update_runs_the_patcher_without_wrappers(self):
        with mock.patch.object(core, "running_prefixes", return_value=set()), \
                mock.patch.object(core, "launch") as launch:
            core.update_game(self.config)
        patcher = launch.call_args.args[1]
        line = core.build_command(self.config, patcher)
        self.assertNotIn("/w/wrapper", line)
        self.assertEqual(shlex.split(line)[-1], "-image")
        self.assertEqual(self.config["accounts"][0]["extra_args"], "")

        with mock.patch.object(core, "running_prefixes", return_value={"/x"}):
            with self.assertRaises(core.LauncherError):
                core.update_game(self.config)

    def test_rename_and_reorder(self):
        first = core.add_account(self.config, "First")
        second = core.add_account(self.config, "Second")
        with self.assertRaises(core.LauncherError):
            core.rename_account(self.config, second, "first")
        core.rename_account(self.config, second, " Other ")
        self.assertEqual(second["name"], "Other")

        core.move_account(self.config, second, -1)
        core.move_account(self.config, second, -1)
        core.move_account(self.config, self.config["accounts"][0], 1)
        self.assertEqual([a["name"] for a in self.config["accounts"]], ["Main", "Other", first["name"]])

    def test_vdf_and_game_process_detection(self):
        data = core.parse_vdf('"A" { "LaunchOptions" "x=\\"\\" %command%" }')
        self.assertEqual(data["a"]["launchoptions"], 'x="" %command%')
        self.assertTrue(core.is_game(["Z:\\games\\Gw2-64.exe", "-dx11"]))
        self.assertFalse(core.is_game(["/proton", "/games/Gw2-64.exe"]))


if __name__ == "__main__":
    unittest.main()
