import json
import os
import re
import shlex
import shutil
import signal
import subprocess
from datetime import datetime
from pathlib import Path

APP_ID = "1284210"

STEAM_DIRS = (".local/share/Steam", ".steam/steam", ".steam/root", ".steam/debian-installation")
SYSTEM_TOOL_DIRS = (Path("/usr/share/steam/compatibilitytools.d"),
                    Path("/usr/local/share/steam/compatibilitytools.d"))

CONFIG_DIR = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "gw2-launcher"
CONFIG_FILE = CONFIG_DIR / "config.json"
LOG_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "gw2-launcher"

DETECTED = ("steam_dir", "game_dir", "proton_dir", "runtime_dir", "libraries")

APPDATA = Path("pfx/drive_c/users/steamuser/AppData/Roaming/Guild Wars 2")
DOCUMENTS = Path("pfx/drive_c/users/steamuser/Documents/Guild Wars 2")


class LauncherError(Exception):
    pass


def parse_vdf(text):
    tokens = re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text)
    root, stack, key = {}, [], None
    current = root
    for string, brace in tokens:
        if brace == "{":
            child = {}
            current[(key or "").lower()] = child
            stack.append(current)
            current, key = child, None
        elif brace == "}":
            current = stack.pop() if stack else root
        else:
            value = re.sub(r"\\(.)", r"\1", string)
            if key is None:
                key = value
            else:
                current[key.lower()] = value
                key = None
    return root


def _read_vdf(path):
    try:
        return parse_vdf(Path(path).read_text(errors="replace"))
    except OSError:
        return {}


def _dig(data, *keys):
    for key in keys:
        data = data.get(key.lower(), {}) if isinstance(data, dict) else {}
    return data


def _libraries(steam):
    data = _read_vdf(steam / "steamapps/libraryfolders.vdf")
    paths = [Path(v["path"]) for v in _dig(data, "libraryfolders").values()
             if isinstance(v, dict) and "path" in v]
    return paths or [steam]


def _app_dir(libraries, app_id):
    for lib in libraries:
        name = _dig(_read_vdf(lib / f"steamapps/appmanifest_{app_id}.acf"), "appstate").get("installdir")
        if name:
            return lib / "steamapps/common" / name
    return None


def _proton_from_prefix(prefix):
    try:
        lines = (prefix / "config_info").read_text(errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        match = re.match(r"(.+)/files/share/fonts/?$", line)
        if match and (Path(match.group(1)) / "proton").exists():
            return Path(match.group(1))
    return None


def _custom_proton(steam, name):
    for base in (steam / "compatibilitytools.d", *SYSTEM_TOOL_DIRS):
        if (base / name / "proton").exists():
            return base / name
        for manifest in base.glob("*/compatibilitytool.vdf"):
            tools = _dig(_read_vdf(manifest), "compatibilitytools", "compat_tools")
            if name.lower() in tools and (manifest.parent / "proton").exists():
                return manifest.parent
    return None


def _valve_folder(name):
    if name == "proton_experimental":
        return "Proton - Experimental"
    if name == "proton_hotfix":
        return "Proton Hotfix"
    digits = re.sub(r"\D", "", name)
    if not digits:
        return None
    if len(digits) == 1 or (len(digits) == 2 and digits[0] == "1"):
        return f"Proton {digits}.0*"
    return f"Proton {digits[0]}.{digits[1:]}*"


def _proton_dir(steam, libraries, prefix):
    used = _proton_from_prefix(prefix)
    if used:
        return used

    config = _read_vdf(steam / "config/config.vdf")
    mapping = _dig(config, "InstallConfigStore", "Software", "Valve", "Steam", "CompatToolMapping")
    name = (_dig(mapping, APP_ID).get("name") or _dig(mapping, "0").get("name")
            or "proton_experimental")
    custom = _custom_proton(steam, name)
    if custom:
        return custom
    pattern = _valve_folder(name)
    for lib in libraries if pattern else []:
        for candidate in sorted((lib / "steamapps/common").glob(pattern)):
            if (candidate / "proton").exists():
                return candidate
    raise LauncherError(f"could not find the Proton build '{name}', "
                        "start the game once through Steam first")


def _launch_options(steam):
    for local in sorted(steam.glob("userdata/*/config/localconfig.vdf"),
                        key=lambda p: p.stat().st_mtime, reverse=True):
        apps = _dig(_read_vdf(local), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps")
        options = _dig(apps, APP_ID).get("launchoptions")
        if options:
            return options
    return "%command%"


def detect(steam=None):
    candidates = [Path(steam)] if steam else [Path.home() / d for d in STEAM_DIRS]
    steam = next((d for d in candidates if (d / "steamapps").is_dir()), None)
    if not steam:
        raise LauncherError("no Steam installation found (Flatpak and Snap Steam are not supported)")
    libraries = _libraries(steam)

    game_dir = _app_dir(libraries, APP_ID)
    if not game_dir or not (game_dir / "Gw2-64.exe").exists():
        raise LauncherError("Guild Wars 2 was not found in any Steam library")
    library = game_dir.parents[2]
    main_prefix = library / "steamapps/compatdata" / APP_ID

    proton = _proton_dir(steam, libraries, main_prefix)
    manifest = _dig(_read_vdf(proton / "toolmanifest.vdf"), "manifest")
    runtime_id = manifest.get("require_tool_appid")
    runtime = _app_dir(libraries, runtime_id) if runtime_id else None

    if runtime_id and not runtime:
        raise LauncherError("the Steam Linux Runtime of this Proton build is not installed, "
                            "start the game once through Steam first")

    return {
        "steam_dir": str(steam),
        "game_dir": str(game_dir),
        "proton_dir": str(proton),
        "runtime_dir": str(runtime) if runtime else "",
        "libraries": [str(p) for p in libraries],
        "launch_options": _launch_options(steam),
        "prefix_root": str(library / "GW2Launcher/prefixes"),
        "stagger_seconds": 20,
        "accounts": [new_account("Main", str(main_prefix))],
    }


def new_account(name, prefix):
    return {"name": name, "prefix": prefix, "autologin": True,
            "extra_args": "", "launch_options": ""}


def refresh_paths(config):
    try:
        fresh = detect(config.get("steam_dir"))
    except LauncherError:
        return False
    changed = False
    for key in DETECTED:
        if config.get(key) != fresh[key]:
            config[key], changed = fresh[key], True
    return changed


def load_config():
    if CONFIG_FILE.exists():
        config = json.loads(CONFIG_FILE.read_text())
        if not config.get("manual_paths") and refresh_paths(config):
            save_config(config)
        return config
    config = detect()
    save_config(config)
    return config


def save_config(config):
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    temp = CONFIG_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(config, indent=2) + "\n")
    temp.replace(CONFIG_FILE)


def account_id(account):
    return Path(account["prefix"]).name


def find_account(config, name):
    for account in config["accounts"]:
        if account["name"].lower() == name.lower():
            return account
    for account in config["accounts"]:
        if account_id(account) == name:
            return account
    raise LauncherError(f"there is no account called '{name}'")


def main_account(config):
    return config["accounts"][0]


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "account"


def _clone(source, target):
    if not (source / "pfx").is_dir():
        raise LauncherError(f"no Proton prefix in {source}, start the game once through Steam first")
    target.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["cp", "-a", "--reflink=auto", str(source), str(target)],
                            capture_output=True, text=True)
    if result.returncode != 0:
        shutil.rmtree(target, ignore_errors=True)
        raise LauncherError("copying the prefix failed: " + result.stderr.strip()[:500])
    (target / "pfx.lock").unlink(missing_ok=True)

    documents = target / DOCUMENTS
    if (source / DOCUMENTS).is_dir() and documents.is_dir() and not documents.is_symlink():
        shutil.rmtree(documents)
        documents.symlink_to(source / DOCUMENTS)


def _require_stopped(prefix, what):
    if prefix_pids(prefix):
        raise LauncherError(f"close the game of {what} first")


def add_account(config, name):
    name = name.strip()
    if not name:
        raise LauncherError("the account needs a name")
    if any(a["name"].lower() == name.lower() for a in config["accounts"]):
        raise LauncherError(f"'{name}' exists already")

    root = Path(config["prefix_root"])
    target, number = root / _slug(name), 2
    while target.exists():
        target, number = root / f"{_slug(name)}-{number}", number + 1

    source = Path(main_account(config)["prefix"])
    _require_stopped(source, "the main account")
    _clone(source, target)
    account = new_account(name, str(target))
    account["autologin"] = False
    config["accounts"].append(account)
    save_config(config)
    return account


def _is_own_prefix(config, prefix):
    return Path(prefix).resolve().parent == Path(config["prefix_root"]).resolve()


def refresh_account(config, account):
    prefix = Path(account["prefix"])
    if not _is_own_prefix(config, prefix):
        raise LauncherError("the main account uses your Steam prefix, there is nothing to refresh")
    source = Path(main_account(config)["prefix"])
    _require_stopped(source, "the main account")
    _require_stopped(prefix, account["name"])

    old = prefix.with_name(prefix.name + ".old")
    if old.exists():
        raise LauncherError(f"leftover folder {old} exists, check and remove it first")
    prefix.rename(old)
    try:
        _clone(source, prefix)
        if (old / APPDATA).is_dir():
            (prefix / APPDATA).mkdir(parents=True, exist_ok=True)
            for file in (old / APPDATA).iterdir():
                if file.is_file():
                    shutil.copy2(file, prefix / APPDATA / file.name)
    except BaseException:
        shutil.rmtree(prefix, ignore_errors=True)
        old.rename(prefix)
        raise
    shutil.rmtree(old)


def rename_account(config, account, name):
    name = name.strip()
    if not name:
        raise LauncherError("the account needs a name")
    if any(a is not account and a["name"].lower() == name.lower() for a in config["accounts"]):
        raise LauncherError(f"'{name}' exists already")
    for members in config.get("groups", {}).values():
        members[:] = [name if m == account["name"] else m for m in members]
    account["name"] = name
    save_config(config)


def move_account(config, account, step):
    accounts = config["accounts"]
    old = accounts.index(account)
    new = old + step
    if old == 0 or not 0 < new < len(accounts):
        return
    accounts[old], accounts[new] = accounts[new], accounts[old]
    save_config(config)


def remove_account(config, account, delete_files=False):
    if account is main_account(config):
        raise LauncherError("the main account cannot be removed")
    if delete_files and _is_own_prefix(config, account["prefix"]):
        _require_stopped(account["prefix"], account["name"])
        shutil.rmtree(account["prefix"], ignore_errors=True)
    config["accounts"].remove(account)
    for members in config.get("groups", {}).values():
        members[:] = [m for m in members if m != account["name"]]
    save_config(config)


def game_args(account, share_archive, autologin=None):
    args = shlex.split(account.get("extra_args", ""))
    if account["autologin"] if autologin is None else autologin:
        args.append("-autologin")
    if share_archive:
        args.append("-shareArchive")
    return list(dict.fromkeys(args)) if all(a.startswith("-") for a in args) else args


def build_command(config, account, share_archive=False, autologin=None):
    command = []
    if config["runtime_dir"]:
        command += [f"{config['runtime_dir']}/_v2-entry-point", "--verb=waitforexitandrun", "--"]
    command += [f"{config['proton_dir']}/proton", "waitforexitandrun",
                f"{config['game_dir']}/Gw2-64.exe"]

    options = account.get("launch_options") or config["launch_options"]
    command_text = shlex.join(command)
    if "%command%" in options:
        line = options.replace("%command%", command_text)
    else:
        line = f"{command_text} {options}"

    extra = game_args(account, share_archive, autologin)
    return f"{line.strip()} {shlex.join(extra)}".strip()


def build_env(config, account, base=None):
    env = dict(os.environ if base is None else base)
    env.pop("LD_PRELOAD", None)

    game_dir = Path(config["game_dir"])
    steamapps = game_dir.parents[1]
    tools = [p for p in (config["proton_dir"], config["runtime_dir"]) if p]
    mounts = [str(steamapps.parent), config["prefix_root"], account["prefix"],
              main_account(config)["prefix"], *tools]

    env.update({
        "SteamAppId": APP_ID,
        "SteamGameId": APP_ID,
        "STEAM_COMPAT_APP_ID": APP_ID,
        "STEAM_COMPAT_DATA_PATH": account["prefix"],
        "STEAM_COMPAT_CLIENT_INSTALL_PATH": config["steam_dir"],
        "STEAM_COMPAT_INSTALL_PATH": config["game_dir"],
        "STEAM_COMPAT_SHADER_PATH": str(steamapps / "shadercache" / APP_ID),
        "STEAM_COMPAT_LIBRARY_PATHS": ":".join(f"{p}/steamapps" for p in config["libraries"]),
        "STEAM_COMPAT_TOOL_PATHS": ":".join(tools),
        "STEAM_COMPAT_MOUNTS": ":".join(dict.fromkeys(mounts)),
    })
    return env


def _processes():
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            environ = Path(entry.path, "environ").read_bytes().split(b"\0")
            argv = Path(entry.path, "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        for item in environ:
            if item.startswith(b"STEAM_COMPAT_DATA_PATH="):
                prefix = os.fsdecode(item.split(b"=", 1)[1])
                yield int(entry.name), [os.fsdecode(a) for a in argv if a], prefix
                break


def _same_path(a, b):
    return os.path.realpath(a) == os.path.realpath(b)


def is_game(argv):
    return bool(argv) and argv[0].lower().endswith("\\gw2-64.exe")


def running_prefixes():
    return {os.path.realpath(prefix) for _, argv, prefix in _processes() if is_game(argv)}


def prefix_pids(prefix):
    return [pid for pid, _, other in _processes() if _same_path(prefix, other)]


def _note_stop(account, found, force):
    names = sorted({argv[0].replace("\\", "/").rsplit("/", 1)[-1] for _, argv in found if argv})
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_DIR / "stop.log", "a") as log:
            log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {account['name']}"
                      f"{' (forced)' if force else ''}: {', '.join(names)}\n")
    except OSError:
        pass


def stop(account, force=False):
    found = [(pid, argv) for pid, argv, prefix in _processes()
             if _same_path(account["prefix"], prefix)]
    if found:
        _note_stop(account, found, force)
    for pid, _ in found:
        try:
            os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        except OSError:
            pass


def log_path(account):
    return LOG_DIR / f"{_slug(account['name'])}.log"


def update_game(config):
    if running_prefixes():
        raise LauncherError("close all game clients before updating")
    patcher = dict(main_account(config), name="game update", launch_options="%command%",
                   extra_args="-image", autologin=False)
    return launch(config, patcher)


def launch(config, account, share_archive=False, autologin=None):
    if prefix_pids(account["prefix"]):
        raise LauncherError(f"'{account['name']}' is already running")
    if not Path(account["prefix"], "pfx").is_dir():
        raise LauncherError(f"the prefix of '{account['name']}' is missing: {account['prefix']}")

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    line = build_command(config, account, share_archive, autologin)
    with open(log_path(account), "w") as log:
        log.write(f"$ {line}\n")
        log.flush()
        return subprocess.Popen(["/bin/sh", "-c", line], env=build_env(config, account),
                                cwd=config["game_dir"], stdout=log, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL, start_new_session=True)
