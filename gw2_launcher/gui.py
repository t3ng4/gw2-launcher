import os
import time
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer, QUrl
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox, QDialog,
    QDialogButtonBox, QFileDialog, QFormLayout,
    QHeaderView,    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton,
    QSpinBox, QSystemTrayIcon, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import __version__, core, extras, marks

ASSETS = Path(__file__).resolve().parent / "assets"
PICTURES = [
    ("background.png", "right", 0.7, 0.5, 0.28),
]


class AccountList(QTreeWidget):

    def __init__(self):
        super().__init__()
        self.pictures = [(QPixmap(str(ASSETS / name)), *rest) for name, *rest in PICTURES]

    def paintEvent(self, event):
        area = self.viewport().rect()
        ratio = self.devicePixelRatioF()
        painter = QPainter(self.viewport())
        for picture, corner, height, width, opacity in self.pictures:
            if picture.isNull():
                continue
            box = area.size()
            box.setWidth(int(area.width() * width * ratio))
            box.setHeight(int(area.height() * height * ratio))
            scaled = picture.scaled(box, Qt.AspectRatioMode.KeepAspectRatio,
                                    Qt.TransformationMode.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            size = scaled.deviceIndependentSize()
            x = area.width() - size.width() if corner == "right" else 8
            painter.setOpacity(opacity)
            painter.drawPixmap(int(x), int(area.height() - size.height()), scaled)
        painter.end()
        super().paintEvent(event)

    def scrollContentsBy(self, dx, dy):
        super().scrollContentsBy(dx, dy)
        self.viewport().update()


def apply_dark_theme(app):
    app.setStyle("Fusion")
    role = QPalette.ColorRole
    colors = {
        role.Window: "#1e1f22",
        role.WindowText: "#e3e4e6",
        role.Base: "#16171a",
        role.AlternateBase: "#1e1f22",
        role.Text: "#e3e4e6",
        role.PlaceholderText: "#7d8088",
        role.Button: "#2b2d31",
        role.ButtonText: "#e3e4e6",
        role.ToolTipBase: "#2b2d31",
        role.ToolTipText: "#e3e4e6",
        role.Highlight: "#a8322d",
        role.HighlightedText: "#ffffff",
        role.Link: "#e0716c",
        role.Light: "#3a3d43",
        role.Midlight: "#33353a",
        role.Mid: "#232428",
        role.Dark: "#141518",
        role.Shadow: "#000000",
    }
    if hasattr(role, "Accent"):
        colors[role.Accent] = "#a8322d"
    palette = QPalette()
    for key, value in colors.items():
        palette.setColor(key, QColor(value))
    for key in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, key, QColor("#6b6e75"))
    app.setPalette(palette)


class Start:

    def __init__(self, process):
        self.process = process
        self.seen = False
        self.stopped = False
        self.failed = False


class AccountDialog(QDialog):

    def __init__(self, parent, config, account):
        super().__init__(parent)
        self.setWindowTitle(f"Edit {account['name']}")
        self.setMinimumWidth(720)
        self.account = account

        form = QFormLayout(self)
        self.name = QLineEdit(account["name"])
        self.autologin = QCheckBox("log in automatically with the saved login")
        self.autologin.setChecked(account["autologin"])
        self.extra = QLineEdit(account["extra_args"])
        self.extra.setPlaceholderText("e.g. -windowed -nosound")
        self.options = QLineEdit(account["launch_options"])
        self.options.setPlaceholderText(config["launch_options"])

        form.addRow("Name", self.name)

        self.icon = QComboBox()
        self.icon.setIconSize(QSize(20, 20))
        self.icon.addItem("No picture", "")
        for name in marks.CLASSES:
            self.icon.addItem(QIcon(marks.badge(name)), name, marks.CLASS_PREFIX + name)
        current = account.get("icon", "")
        if current and not current.startswith(marks.CLASS_PREFIX):
            self.icon.addItem(QIcon(marks.picture(current)), "Own picture", current)
        self.icon.setCurrentIndex(max(self.icon.findData(current), 0))
        choose = QPushButton("Choose picture...", autoDefault=False)
        choose.clicked.connect(self.choose_picture)
        row = QHBoxLayout()
        row.addWidget(self.icon, 1)
        row.addWidget(choose)
        form.addRow("Picture", row)

        self.color = QComboBox()
        self.color.addItem("No color", "")
        for name, value in marks.COLORS.items():
            self.color.addItem(marks.swatch(value), name, value)
        current = account.get("color", "")
        if current and self.color.findData(current) < 0:
            self.color.addItem(marks.swatch(current), "Own color", current)
        self.color.setCurrentIndex(max(self.color.findData(current), 0))
        custom = QPushButton("Other color...", autoDefault=False)
        custom.clicked.connect(self.choose_color)
        row = QHBoxLayout()
        row.addWidget(self.color, 1)
        row.addWidget(custom)
        form.addRow("Color", row)
        form.addRow("Login", self.autologin)
        form.addRow("Extra game arguments", self.extra)
        form.addRow("Own launch options", self.options)
        form.addRow("", QLabel("Leave the launch options empty to use the default ones (shown in grey)."))
        form.addRow("Prefix", QLabel(account["prefix"], textInteractionFlags=
                                     Qt.TextInteractionFlag.TextSelectableByMouse))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def choose_picture(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Choose picture", "", "Pictures (*.png *.jpg *.jpeg *.webp *.svg *.bmp *.gif)")
        if path:
            self.icon.addItem(QIcon(marks.picture(path)), Path(path).name, path)
            self.icon.setCurrentIndex(self.icon.count() - 1)

    def choose_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.color.addItem(marks.swatch(color.name()), "Own color", color.name())
            self.color.setCurrentIndex(self.color.count() - 1)

    def apply(self):
        self.account["autologin"] = self.autologin.isChecked()
        self.account["extra_args"] = self.extra.text().strip()
        self.account["launch_options"] = self.options.text().strip()


class Window(QMainWindow):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.started = {}
        self.updater = None
        self.quitting = False
        self.cleanup = extras.Cleanup()
        self.tray = None
        self.queue = []

        self.setWindowTitle("Linux GW2 Launcher by tenga")
        self.resize(*config.get("window", (720, 420)))

        self.list = AccountList()
        self.list.setHeaderLabels(["Account", "Login", "State", "Today"])
        self.list.setRootIsDecorated(False)
        self.list.setIconSize(QSize(marks.SIZE + 11, marks.SIZE))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.list.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column, width in ((1, 110), (2, 160), (3, 60)):
            self.list.setColumnWidth(column, width)
        self.list.itemDoubleClicked.connect(lambda *_: self.guard(self.play))
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.context_menu)

        self.status = QLabel("Select one or more accounts (Ctrl/Shift click) and press Play.")
        self.status.setWordWrap(True)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(self.list)
        layout.addLayout(self._buttons([
            ("Play", self.play), ("Set up login", self.setup_login), ("Stop", self.stop)]))
        layout.addLayout(self._buttons([
            ("Add account", self.add), ("Edit account", self.edit),
            ("Refresh prefix", self.refresh_prefix), ("Remove", self.remove)]))

        group_row = QHBoxLayout()
        self.groups = QComboBox()
        self.groups.setMinimumWidth(180)
        self.groups.activated.connect(lambda _: self.guard(self.select_group))
        group_row.addWidget(QLabel("Group"))
        group_row.addWidget(self.groups, 1)
        for text, action in (("Play group", self.play_group), ("Save selection", self.save_group),
                             ("Delete group", self.delete_group),
                             ("Group shortcut", self.group_shortcut)):
            button = QPushButton(text)
            button.clicked.connect(lambda _, a=action: self.guard(a))
            group_row.addWidget(button)
        layout.addLayout(group_row)

        options = QHBoxLayout()
        update = QPushButton("Update game")
        update.setToolTip("Download a game patch without logging in")
        update.clicked.connect(lambda _: self.guard(self.update_game))
        self.delay = QSpinBox()
        self.delay.setRange(0, 300)
        self.delay.setSuffix(" s")
        self.delay.setValue(config.get("stagger_seconds", 20))
        self.delay.valueChanged.connect(lambda value: self.guard(lambda: self.set_delay(value)))
        missing = QPushButton("Start missing today")
        missing.setToolTip("Start every account not started since the daily reset (00:00 UTC)")
        missing.clicked.connect(lambda _: self.guard(self.play_missing))
        self.tray_box = QCheckBox("Stay in tray")
        self.tray_box.setToolTip("Closing the window keeps the launcher in the system tray")
        self.tray_box.setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
        self.tray_box.setChecked(self.tray_box.isEnabled() and config.get("tray", False))
        self.tray_box.toggled.connect(lambda on: self.guard(lambda: self.set_tray(on)))
        options.addWidget(update)
        options.addWidget(missing)
        options.addSpacing(16)
        options.addWidget(QLabel("Delay between accounts"))
        options.addWidget(self.delay)
        options.addStretch()
        layout.addLayout(options)

        switches = QHBoxLayout()
        self.cleanup_box = QCheckBox("Close leftover programs after the game")
        self.cleanup_box.setToolTip("Ends tools still running for an account 15 seconds "
                                    "after its game has closed")
        self.cleanup_box.setChecked(config.get("cleanup", True))
        self.cleanup_box.toggled.connect(lambda on: self.guard(lambda: self.set_cleanup(on)))
        switches.addWidget(self.cleanup_box)
        switches.addSpacing(16)
        switches.addWidget(self.tray_box)
        switches.addStretch()
        switches.addWidget(QLabel(f"v{__version__}"))
        layout.addLayout(switches)
        layout.addWidget(self.status)
        self.setCentralWidget(body)

        self.fill()
        self.fill_groups()
        self.restore_selection()
        self.apply_tray(self.tray_box.isChecked())
        self.timer = QTimer(self, interval=3000)
        self.timer.timeout.connect(self.update_state)
        self.timer.start()

    def _buttons(self, entries):
        row = QHBoxLayout()
        for text, action in entries:
            button = QPushButton(text)
            button.clicked.connect(lambda _, a=action: self.guard(a))
            row.addWidget(button)
        return row

    def guard(self, action):
        try:
            action()
        except (core.LauncherError, OSError, ValueError) as error:
            QMessageBox.warning(self, "Linux GW2 Launcher by tenga", str(error))

    def context_menu(self, position):
        item = self.list.itemAt(position)
        if item is None:
            return
        if not item.isSelected():
            self.list.setCurrentItem(item)
        menu = QMenu(self)
        for text, action in (("Play", self.play), ("Edit account", self.edit),
                             ("Set up login", self.setup_login), (None, None),
                             ("Move up", lambda: self.move_selected(-1)),
                             ("Move down", lambda: self.move_selected(1)), (None, None),
                             ("Stop", self.stop), ("Remove", self.remove)):
            if text is None:
                menu.addSeparator()
                continue
            menu.addAction(text).triggered.connect(lambda _, a=action: self.guard(a))
        menu.addSeparator()
        colors = menu.addMenu("Color")
        for name, value in (("No color", ""), *marks.COLORS.items()):
            colors.addAction(marks.swatch(value), name).triggered.connect(
                lambda _, v=value: self.guard(lambda: self.mark(marks.set_color, v)))
        classes = menu.addMenu("Class badge")
        for name, value in (("No picture", ""), *((n, marks.CLASS_PREFIX + n) for n in marks.CLASSES)):
            entry = classes.addAction(name)
            if value:
                entry.setIcon(QIcon(marks.badge(name)))
            entry.triggered.connect(
                lambda _, v=value: self.guard(lambda: self.mark(marks.set_picture, v)))
        graphics = menu.addMenu("Graphics")
        for text, action in (("Low graphics (30 FPS)", extras.low_graphics),
                             ("Same as main", lambda a: extras.copy_main_graphics(self.config, a)),
                             ("Restore previous", extras.restore_graphics)):
            graphics.addAction(text).triggered.connect(
                lambda _, a=action, t=text: self.guard(lambda: self.change_graphics(t, a)))
        menu.addAction("Create desktop shortcut").triggered.connect(
            lambda _: self.guard(self.account_shortcut))
        menu.addAction("Open log").triggered.connect(lambda _: self.guard(self.open_selected_log))
        menu.exec(self.list.viewport().mapToGlobal(position))

    def mark(self, setter, value):
        accounts = self.selected()
        for account in accounts:
            setter(self.config, account, value)
        self.fill(accounts[0])
        for account in accounts:
            self.list.topLevelItem(self.config["accounts"].index(account)).setSelected(True)

    def fill(self, select=None):
        self.list.clear()
        for account in self.config["accounts"]:
            item = QTreeWidgetItem([account["name"],
                                    "automatic" if account["autologin"] else "manual", "", ""])
            item.setIcon(0, marks.row_icon(account, self.devicePixelRatioF()))
            if account.get("color"):
                tint = QColor(account["color"])
                tint.setAlpha(38)
                for column in range(4):
                    item.setBackground(column, tint)
            self.list.addTopLevelItem(item)
        if self.list.topLevelItemCount():
            row = self.config["accounts"].index(select) if select else 0
            self.list.setCurrentItem(self.list.topLevelItem(row))
        self.update_state()

    def selected(self):
        rows = sorted(self.list.indexOfTopLevelItem(i) for i in self.list.selectedItems())
        if not rows:
            raise core.LauncherError("select an account first")
        return [self.config["accounts"][r] for r in rows]

    def single(self):
        accounts = self.selected()
        if len(accounts) != 1:
            raise core.LauncherError("select exactly one account for this")
        return accounts[0]

    def is_starting(self, account):
        start = self.started.get(account["name"])
        return start is not None and start.process.poll() is None

    def is_updating(self):
        return self.updater is not None and self.updater.process.poll() is None

    def update_state(self):
        running = core.running_prefixes()
        for row, account in enumerate(self.config["accounts"]):
            start = self.started.get(account["name"])
            game_open = os.path.realpath(account["prefix"]) in running
            if start and game_open:
                start.seen, start.failed = True, False
            elif (start and not start.seen and not start.stopped and not start.failed
                    and start.process.poll() is not None):
                start.failed = True
                self.report_failure(account["name"], account, start.process.returncode)

            if game_open and not (row == 0 and self.is_updating()):
                state = "running"
            elif row == 0 and self.is_updating():
                state = "updating the game"
            elif account in self.queue:
                state = "waiting"
            elif self.is_starting(account):
                state = "starting / closing"
            elif start and start.failed:
                state = "failed to start"
            else:
                state = ""
            self.list.topLevelItem(row).setText(2, state)
            if state == "running":
                extras.mark_played(account)
            patching = row == 0 and self.is_updating()
            if (self.cleanup_box.isChecked() and not patching
                    and self.cleanup.check(account, game_open, time.monotonic())):
                self.list.topLevelItem(row).setText(2, "closing leftovers")
            self.list.topLevelItem(row).setText(3, "\u2713" if extras.played_today(account) else "\u2013")
        self.check_update()

    def check_update(self):
        if self.updater is None or self.updater.process.poll() is None:
            return
        start, self.updater = self.updater, None
        if start.stopped:
            self.status.setText("Game update stopped.")
        elif start.process.returncode == 0:
            self.status.setText("Game update finished.")
        else:
            self.status.setText("Game update failed.")
            self.report_failure("the game update", {"name": "game update"},
                                start.process.returncode)

    def report_failure(self, what, account, code):
        self.show_window()
        box = QMessageBox(QMessageBox.Icon.Warning, "Linux GW2 Launcher by tenga",
                          f"The start of {what} failed (exit code {code}).", parent=self)
        log = box.addButton("Open log", QMessageBox.ButtonRole.ActionRole)
        box.addButton(QMessageBox.StandardButton.Close)
        log.clicked.connect(lambda _: self.open_log(account))
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.open()

    def open_log(self, account):
        path = core.log_path(account)
        if not path.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.information(self, "Linux GW2 Launcher by tenga", f"Log file: {path}")

    def open_selected_log(self):
        self.open_log(self.single())

    def set_cleanup(self, on):
        self.config["cleanup"] = on
        self.cleanup = extras.Cleanup()
        core.save_config(self.config)

    def set_delay(self, seconds):
        self.config["stagger_seconds"] = seconds
        core.save_config(self.config)

    def restore_selection(self):
        names = self.config.get("selected", [])
        rows = [r for r, a in enumerate(self.config["accounts"]) if a["name"] in names]
        if rows:
            self.list.clearSelection()
            for row in rows:
                self.list.topLevelItem(row).setSelected(True)


    def fill_groups(self, current=None):
        self.groups.clear()
        self.groups.addItems(sorted(self.config.get("groups", {}), key=str.lower))
        self.groups.setPlaceholderText("no groups saved")
        if current:
            self.groups.setCurrentText(current)

    def current_group(self):
        if not self.groups.currentText():
            raise core.LauncherError("there is no group yet, select accounts and save them first")
        return self.groups.currentText()

    def select_group(self):
        accounts = extras.group_accounts(self.config, self.current_group())
        self.list.clearSelection()
        for account in accounts:
            self.list.topLevelItem(self.config["accounts"].index(account)).setSelected(True)

    def play_group(self):
        self.play_accounts(extras.group_accounts(self.config, self.current_group()))

    def save_group(self):
        accounts = self.selected()
        name, ok = QInputDialog.getText(self, "Save group", "Name of the group:",
                                        text=self.groups.currentText())
        if ok:
            self.fill_groups(extras.save_group(self.config, name, accounts))

    def delete_group(self):
        name = self.current_group()
        if QMessageBox.question(self, "Delete group", f"Delete the group '{name}'? "
                                "The accounts stay.") == QMessageBox.StandardButton.Yes:
            extras.delete_group(self.config, name)
            self.fill_groups()

    def group_shortcut(self):
        name = self.current_group()
        extras.create_shortcut(name, group=name)
        self.status.setText(f"Desktop shortcut for the group '{name}' created.")

    def account_shortcut(self):
        for account in self.selected():
            extras.create_shortcut(account["name"], account=account)
        self.status.setText("Desktop shortcut created.")

    def play_missing(self):
        missing = [a for a in self.config["accounts"] if not extras.played_today(a)]
        if not missing:
            raise core.LauncherError("every account was started today already")
        self.play_accounts(missing)

    def change_graphics(self, text, action):
        accounts = self.selected()
        names = ", ".join(a["name"] for a in accounts)
        if QMessageBox.question(self, "Graphics", f"{text} for {names}?") \
                == QMessageBox.StandardButton.Yes:
            for account in accounts:
                action(account)
            self.status.setText(f"Graphics changed for {names}.")


    def set_tray(self, on):
        self.config["tray"] = on
        core.save_config(self.config)
        self.apply_tray(on)

    def apply_tray(self, on):
        QApplication.setQuitOnLastWindowClosed(not on)
        if on and self.tray is None:
            self.tray = QSystemTrayIcon(QIcon(str(ASSETS / "icon.png")), self)
            self.tray.setToolTip("Linux GW2 Launcher by tenga")
            self.tray_menu = QMenu(self)
            self.tray_menu.aboutToShow.connect(self.fill_tray_menu)
            self.fill_tray_menu()
            self.tray.setContextMenu(self.tray_menu)
            self.tray.activated.connect(self.tray_clicked)
            self.tray.show()
        elif not on and self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None

    def fill_tray_menu(self):
        menu = self.tray_menu
        menu.clear()
        menu.addAction("Show launcher").triggered.connect(lambda _: self.show_window())
        menu.addSeparator()
        for account in self.config["accounts"]:
            menu.addAction(account["name"]).triggered.connect(
                lambda _, a=account: self.guard(lambda: self.play_accounts([a])))
        if self.config.get("groups"):
            menu.addSeparator()
        for name in sorted(self.config.get("groups", {}), key=str.lower):
            menu.addAction(f"Group: {name}").triggered.connect(
                lambda _, n=name: self.guard(
                    lambda: self.play_accounts(extras.group_accounts(self.config, n))))
        menu.addSeparator()
        menu.addAction("Start missing today").triggered.connect(
            lambda _: self.guard(self.play_missing))
        menu.addAction("Quit").triggered.connect(lambda _: self.quit())

    def tray_clicked(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible():
                self.hide()
            else:
                self.show_window()

    def show_window(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit(self):
        self.quitting = True
        self.close()
        QApplication.quit()

    def closeEvent(self, event):
        self.config["window"] = [self.width(), self.height()]
        self.config["selected"] = [self.config["accounts"][self.list.indexOfTopLevelItem(i)]["name"]
                                   for i in self.list.selectedItems()]
        try:
            core.save_config(self.config)
        except OSError:
            pass
        if self.tray is not None and not self.quitting:
            event.ignore()
            self.hide()
            return
        super().closeEvent(event)


    def play(self):
        self.play_accounts(self.selected())

    def play_accounts(self, wanted):
        if self.queue:
            raise core.LauncherError("a group launch is still in progress")
        if self.is_updating():
            raise core.LauncherError("wait until the game update is finished")
        accounts = [a for a in wanted if not core.prefix_pids(a["prefix"])]
        if not accounts:
            raise core.LauncherError("these accounts are running already")
        self.share = len(accounts) + len(core.running_prefixes()) > 1
        self.queue = accounts
        if self.share:
            self.status.setText("Multi-client start (-shareArchive). After a game patch, "
                                "use 'Update game' first.")
        self.next_in_queue()

    def next_in_queue(self):
        if not self.queue:
            return
        account = self.queue.pop(0)
        try:
            self.cleanup.forget(account)
            self.started[account["name"]] = Start(core.launch(self.config, account, self.share))
        except (core.LauncherError, OSError, ValueError) as error:
            self.queue = []
            QMessageBox.warning(self, "Linux GW2 Launcher by tenga", str(error))
        if self.queue:
            QTimer.singleShot(self.config["stagger_seconds"] * 1000, self.next_in_queue)
        self.update_state()

    def setup_login(self):
        account = self.single()
        if core.running_prefixes():
            raise core.LauncherError("close all game clients before setting up a login")
        if self.queue or self.is_updating():
            raise core.LauncherError("wait until the current start or update is finished")
        QMessageBox.information(
            self, "Set up login",
            f"The game starts now for '{account['name']}'.\n\n"
            "Log in with this account's e-mail and password and tick 'remember account name' "
            "and 'remember password'. Then close the game.\n\n"
            "The login is stored by the game in this account's prefix, the launcher never sees it.")
        self.cleanup.forget(account)
        self.started[account["name"]] = Start(core.launch(self.config, account, autologin=False))
        account["autologin"] = True
        core.save_config(self.config)
        self.fill()

    def stop(self):
        accounts = self.selected()
        names = ", ".join(a["name"] for a in accounts)
        if QMessageBox.question(self, "Stop", f"Close the game of {names}?") \
                == QMessageBox.StandardButton.Yes:
            self.queue = []
            for account in accounts:
                if account["name"] in self.started:
                    self.started[account["name"]].stopped = True
                if self.updater and account is core.main_account(self.config):
                    self.updater.stopped = True
                core.stop(account)

    def update_game(self):
        if self.queue or self.is_updating() or any(map(self.is_starting, self.config["accounts"])):
            raise core.LauncherError("wait until all accounts are closed")
        self.updater = Start(core.update_game(self.config))
        self.status.setText("Updating the game. The patcher closes by itself when it is done.")
        self.update_state()

    def add(self):
        name, ok = QInputDialog.getText(self, "Add account", "Name of the account:")
        if not ok:
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            core.add_account(self.config, name)
        finally:
            QApplication.restoreOverrideCursor()
        self.fill()
        self.status.setText(f"'{name}' added. Select it and press 'Set up login' once.")

    def edit(self):
        account = self.single()
        dialog = AccountDialog(self, self.config, account)
        if dialog.exec():
            old = account["name"]
            core.rename_account(self.config, account, dialog.name.text())
            if old in self.started:
                self.started[account["name"]] = self.started.pop(old)
            dialog.apply()
            core.save_config(self.config)
            marks.set_color(self.config, account, dialog.color.currentData())
            marks.set_picture(self.config, account, dialog.icon.currentData())
            self.fill(account)

    def move_selected(self, step):
        account = self.single()
        core.move_account(self.config, account, step)
        self.fill(account)

    def refresh_prefix(self):
        account = self.single()
        if QMessageBox.question(
                self, "Refresh prefix",
                f"Copy the main prefix again for '{account['name']}'? The saved login is kept.") \
                == QMessageBox.StandardButton.Yes:
            core.refresh_account(self.config, account)
            self.status.setText(f"Prefix of '{account['name']}' refreshed.")

    def remove(self):
        account = self.single()
        if QMessageBox.question(
                self, "Remove account",
                f"Remove '{account['name']}' and delete its prefix including the saved login?\n"
                f"{account['prefix']}") == QMessageBox.StandardButton.Yes:
            core.remove_account(self.config, account, delete_files=True)
            marks.discard_picture(account.get("icon", ""))
            self.fill()


def run():
    app = QApplication([])
    app.setApplicationName("Linux GW2 Launcher by tenga")
    app.setDesktopFileName("gw2-launcher")
    app.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    apply_dark_theme(app)

    server_name = f"gw2-launcher-{os.getuid()}"
    socket = QLocalSocket()
    socket.connectToServer(server_name)
    if socket.waitForConnected(300):
        return 0
    try:
        window = Window(core.load_config())
    except (core.LauncherError, OSError, ValueError) as error:
        QMessageBox.critical(None, "Linux GW2 Launcher by tenga", str(error))
        return 1
    QLocalServer.removeServer(server_name)
    server = QLocalServer()
    server.listen(server_name)
    server.newConnection.connect(window.show_window)
    app.commitDataRequest.connect(lambda _: setattr(window, "quitting", True))
    window.show()
    return app.exec()
