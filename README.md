# Linux GW2 Launcher by tenga

Multi-account launcher for **Guild Wars 2 on Linux**, in the spirit of
[Gw2 Launchbuddy](https://github.com/TheCheatsrichter/Gw2_Launchbuddy). It starts the game with
the Proton build installed by Steam, without the Steam client running.

![Main window](screenshots/window.png)

- save several accounts and log in automatically
- run several clients at the same time
- keeps your Steam launch options (`mangohud`, `gamemoderun`, wrappers, ...)
- own launch options and game arguments per account
- picture or class badge and a color mark per account
- shows which accounts were not started since the daily reset, and starts those
- account groups, desktop shortcuts and a tray icon
- low graphics profile for extra clients
- closes tools that are left running after the game, so an account does not stay open
- **Update game** button, adjustable delay between accounts, message and log if a start fails

## Requirements

- Guild Wars 2 installed through Steam, **started at least once** from there
- an **ArenaNet account login** (e-mail and password). Accounts that only sign in through Steam
  do not work
- Steam from the distribution package or Valve's `.deb` (**not** Flatpak or Snap)
- Python 3.11 or newer and PyQt6

| Distribution | Install the requirements |
|---|---|
| Debian, Ubuntu, Mint, Pop!_OS | `sudo apt install git python3 python3-pyqt6` |
| Arch, CachyOS, Garuda, EndeavourOS | `sudo pacman -S git python python-pyqt6` |

Developed and used on Garuda (KDE, Wayland). Other distributions are untested, reports are
welcome.

## Install

    git clone https://github.com/t3ng4/gw2-launcher.git
    cd gw2-launcher
    ./install.sh

The app runs from the cloned folder, so keep it. Run `./install.sh` again after moving it.
Update with `git pull`, remove the shortcuts with `./install.sh --uninstall`.

## Adding an account

The first entry, "Main", is the existing Steam installation.

1. Close all game clients.
2. **Add account** and give it a name. The Proton prefix of the main account gets copied.
3. **Set up login**, log in with that account, tick "remember account name" and
   "remember password", close the game.
4. From then on: select the accounts (Ctrl/Shift click) and press **Play**.

**Edit account** (or right click) changes the name, automatic login, extra game arguments and
own launch options, picture and color. Right click also sets color and class badge (for all
selected accounts) and moves accounts up and down. Own pictures are copied to
`~/.config/gw2-launcher/pictures/`.

From a terminal:

    gw2-launcher Main Alt             # start accounts directly
    gw2-launcher --group dailies      # start a saved group
    gw2-launcher --list
    gw2-launcher --dry-run Main Alt   # only print the commands

## Groups, dailies, graphics

- **Save selection** stores the selected accounts as a group, **Play group** starts them.
- The **Today** column marks accounts started since 00:00 UTC. It knows about starts by the
  launcher and games it saw while open, it cannot tell whether a reward was collected.
- Right click, **Graphics**: a low quality profile with 30 FPS, the main account's settings, or
  the settings from before. Only while that account's game is closed.
- Right click, **Create desktop shortcut**, or **Group shortcut**: starts without the window.
- **Stay in tray** keeps the launcher running when the window is closed.

## How it works

- Every extra account has its own copy of the Proton prefix in `GW2Launcher/prefixes/` inside
  the Steam library. On btrfs or XFS a copy takes almost no space, on ext4 it takes several GB.
- Each prefix has its own `Local.dat` (saved login and graphics settings) and its own
  wineserver, so the game's single-instance lock does not apply between accounts.
- The game folder and `Gw2.dat` are shared. `Documents/Guild Wars 2` (screenshots, keybinds) is
  linked to the one of the main account.
- The launch command is built the way Steam expands `%command%`.
- Passwords are never read or stored by the launcher, the game keeps the login itself.

## Good to know

- After a game patch, use **Update game** first. With more than one client the launcher adds
  `-shareArchive`, and such a client cannot patch.
- Proton updates still arrive through the Steam client, open it now and then.
- After a Proton update or changes to the main prefix, use **Refresh prefix** on the other
  accounts if they misbehave. The login stays.
- **Stop** ends everything in that account's prefix, including tools started with the game.
- **Close leftover programs after the game** does the same by itself, 15 seconds after the game
  has closed. It works while the launcher is open or in the tray, and can be switched off.
  A game process that hangs still counts as running, use **Stop** for that.
  What was still alive at each stop is noted in `stop.log` next to the launch logs.
- Several clients at once are allowed by ArenaNet with restrictions, see
  <https://wiki.guildwars2.com/wiki/Multiboxing>. Use at your own risk.

## Files

| What | Where |
|---|---|
| settings | `~/.config/gw2-launcher/config.json` |
| launch logs | `~/.local/state/gw2-launcher/<account>.log` |
| account prefixes | `prefix_root` in the settings |

Steam folders and the Proton version are detected on every start (set `"manual_paths": true`
in the settings to keep hand edited ones). The launch options are read from Steam on the first
start only, change `launch_options` in the settings afterwards.

## Tests

    /usr/bin/python3 -B -m unittest discover -s tests

## License

MIT, see [LICENSE](LICENSE). Not affiliated with ArenaNet, NCSOFT or Valve. Guild Wars 2 is a
trademark of its owners.
