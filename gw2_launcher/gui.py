import os
from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton,
    QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import core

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

    def apply(self):
        self.account["autologin"] = self.autologin.isChecked()
        self.account["extra_args"] = self.extra.text().strip()
        self.account["launch_options"] = self.options.text().strip()


class Window(QMainWindow):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.started = {}
        self.queue = []

        self.setWindowTitle("Linux GW2 Launcher by tenga")
        self.resize(720, 420)

        self.list = AccountList()
        self.list.setHeaderLabels(["Account", "Login", "State"])
        self.list.setRootIsDecorated(False)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setColumnWidth(0, 300)
        self.list.setColumnWidth(1, 160)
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
        layout.addWidget(self.status)
        self.setCentralWidget(body)

        self.fill()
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
        menu.exec(self.list.viewport().mapToGlobal(position))

    def fill(self, select=None):
        self.list.clear()
        for account in self.config["accounts"]:
            item = QTreeWidgetItem([account["name"],
                                    "automatic" if account["autologin"] else "manual", ""])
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
        process = self.started.get(account["name"])
        return process is not None and process.poll() is None

    def update_state(self):
        running = core.running_prefixes()
        for row, account in enumerate(self.config["accounts"]):
            if os.path.realpath(account["prefix"]) in running:
                state = "running"
            elif account in self.queue:
                state = "waiting"
            elif self.is_starting(account):
                state = "starting / closing"
            else:
                state = ""
            self.list.topLevelItem(row).setText(2, state)


    def play(self):
        if self.queue:
            raise core.LauncherError("a group launch is still in progress")
        accounts = [a for a in self.selected() if not core.prefix_pids(a["prefix"])]
        if not accounts:
            raise core.LauncherError("the selected accounts are running already")
        self.share = len(accounts) + len(core.running_prefixes()) > 1
        self.queue = accounts
        if self.share:
            self.status.setText("Multi-client start (-shareArchive). After a game update, "
                                "start one account on its own first so it can patch.")
        self.next_in_queue()

    def next_in_queue(self):
        if not self.queue:
            return
        account = self.queue.pop(0)
        try:
            self.started[account["name"]] = core.launch(self.config, account, self.share)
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
        QMessageBox.information(
            self, "Set up login",
            f"The game starts now for '{account['name']}'.\n\n"
            "Log in with this account's e-mail and password and tick 'remember account name' "
            "and 'remember password'. Then close the game.\n\n"
            "The login is stored by the game in this account's prefix, the launcher never sees it.")
        self.started[account["name"]] = core.launch(self.config, account, autologin=False)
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
                core.stop(account)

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
            self.fill()


def run():
    app = QApplication([])
    app.setApplicationName("Linux GW2 Launcher by tenga")
    app.setDesktopFileName("gw2-launcher")
    app.setWindowIcon(QIcon(str(ASSETS / "icon.png")))
    apply_dark_theme(app)
    try:
        window = Window(core.load_config())
    except (core.LauncherError, OSError, ValueError) as error:
        QMessageBox.critical(None, "Linux GW2 Launcher by tenga", str(error))
        return 1
    window.show()
    return app.exec()
