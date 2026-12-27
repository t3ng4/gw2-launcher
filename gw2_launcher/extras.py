import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from . import core

SCRIPT = Path(__file__).resolve().parents[1] / "gw2-launcher"


def _played_file():
    return core.LOG_DIR / "played.json"


def today():
    return datetime.now(timezone.utc).date().isoformat()


def _played():
    try:
        return json.loads(_played_file().read_text())
    except (OSError, ValueError):
        return {}


def played_today(account):
    return _played().get(core.account_id(account)) == today()


def mark_played(account):
    if played_today(account):
        return
    data = _played()
    data[core.account_id(account)] = today()
    core.LOG_DIR.mkdir(parents=True, exist_ok=True)
    _played_file().write_text(json.dumps(data, indent=2) + "\n")


class Cleanup:

    GRACE = 15
    KILL_AFTER = 10

    def __init__(self):
        self.seen = {}
        self.asked = {}

    def forget(self, account):
        self.seen.pop(core.account_id(account), None)
        self.asked.pop(core.account_id(account), None)

    def check(self, account, game_open, now):
        key = core.account_id(account)
        if game_open:
            self.seen[key] = now
            self.asked.pop(key, None)
            return False
        if key not in self.seen:
            return False
        if not core.prefix_pids(account["prefix"]):
            self.forget(account)
            return False
        if now - self.seen[key] < self.GRACE:
            return False
        if key not in self.asked:
            core.stop(account)
            self.asked[key] = now
        elif now - self.asked[key] >= self.KILL_AFTER:
            core.stop(account, force=True)
            self.forget(account)
        return True


def save_group(config, name, accounts):
    name = name.strip()
    if not name:
        raise core.LauncherError("the group needs a name")
    config.setdefault("groups", {})[name] = [a["name"] for a in accounts]
    core.save_config(config)
    return name


def delete_group(config, name):
    config.get("groups", {}).pop(name, None)
    core.save_config(config)


def group_accounts(config, name):
    names = config.get("groups", {}).get(name)
    if names is None:
        raise core.LauncherError(f"there is no group called '{name}'")
    accounts = [a for a in config["accounts"] if a["name"] in names]
    if not accounts:
        raise core.LauncherError(f"the group '{name}' has no accounts any more")
    return accounts


GRAPHICS_FILE = core.APPDATA / "GFXSettings.Gw2-64.exe.xml"
BACKUP_SUFFIX = ".before-launcher"

LOW_GRAPHICS = {
    "frameLimit": "30", "shadowsPreset": "off", "reflections": "none",
    "charModelLimit": "lowest", "shadowsCascadeCount": "0", "antiAliasing": "none",
    "textureDetail": "low", "animation": "low", "shadowsResolution": "none",
    "charModelQuality": "lowest", "environment": "low", "lodDistance": "low",
    "postProc": "low", "shaders": "low", "highResCharacter": "false",
    "bestTextureFiltering": "false", "depthBlur": "false", "screenspaceShadows": "false",
}


def _graphics_path(account):
    core._require_stopped(account["prefix"], account["name"])
    path = Path(account["prefix"]) / GRAPHICS_FILE
    if not path.exists():
        raise core.LauncherError(f"'{account['name']}' has no graphics settings yet, "
                                 "start the game once")
    return path


def _keep_backup(path):
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        shutil.copy2(path, backup)


def low_graphics(account):
    path = _graphics_path(account)
    text = path.read_text(encoding="utf-8")
    for name, value in LOW_GRAPHICS.items():
        text = re.sub(rf'(<OPTION Name="{name}"[^>]*?\bValue=")[^"]*(")',
                      rf"\g<1>{value}\g<2>", text)
    _keep_backup(path)
    path.write_text(text, encoding="utf-8")


def copy_main_graphics(config, account):
    if account is core.main_account(config):
        raise core.LauncherError("this is the main account already")
    source = Path(core.main_account(config)["prefix"]) / GRAPHICS_FILE
    if not source.exists():
        raise core.LauncherError("the main account has no graphics settings yet")
    path = _graphics_path(account)
    _keep_backup(path)
    shutil.copy2(source, path)


def restore_graphics(account):
    path = _graphics_path(account)
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if not backup.exists():
        raise core.LauncherError(f"nothing to restore for '{account['name']}'")
    backup.replace(path)


def _exec_argument(value):
    value = value.replace("%", "%%")
    quoted = '"' + re.sub(r'(["`$\\])', r"\\\1", value) + '"'
    return quoted.replace("\\", "\\\\")


def desktop_dir():
    try:
        found = subprocess.run(["xdg-user-dir", "DESKTOP"], capture_output=True, text=True)
        path = found.stdout.strip()
    except OSError:
        path = ""
    return Path(path) if path else Path.home() / "Desktop"


def create_shortcut(label, account=None, group=None, folder=None):
    folder = Path(folder or desktop_dir())
    if not folder.is_dir():
        raise core.LauncherError(f"there is no desktop folder: {folder}")
    if group is not None:
        arguments = ["--group", group]
        name = f"gw2-launcher-group-{core._slug(group)}.desktop"
    else:
        arguments = [core.account_id(account)]
        name = f"gw2-launcher-account-{core._slug(core.account_id(account))}.desktop"

    command = " ".join(_exec_argument(a) for a in (str(SCRIPT), *arguments))
    path = folder / name
    path.write_text("[Desktop Entry]\nType=Application\n"
                    f"Name=GW2: {label}\nExec={command}\n"
                    "Icon=gw2-launcher\nTerminal=false\n")
    path.chmod(0o755)
    try:
        subprocess.run(["gio", "set", str(path), "metadata::trusted", "true"], capture_output=True)
    except OSError:
        pass
    return path
