import shutil
import uuid
from pathlib import Path

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QPainter, QPainterPath, QPixmap

from . import core

SIZE = 28
STORED_SIZE = 128
CLASS_PREFIX = "class:"

CLASSES = {
    "Guardian": ("Gd", "#72c1d9"), "Warrior": ("Wa", "#ffd166"), "Revenant": ("Rv", "#d16e5a"),
    "Engineer": ("En", "#d09c59"), "Ranger": ("Ra", "#8cdc82"), "Thief": ("Th", "#c08f95"),
    "Elementalist": ("El", "#f68a87"), "Mesmer": ("Me", "#b679d5"), "Necromancer": ("Ne", "#52a76f"),
}

COLORS = {
    "Red": "#e5484d", "Orange": "#f76b15", "Yellow": "#f5d90a", "Green": "#46a758",
    "Teal": "#12a594", "Blue": "#3e8ede", "Purple": "#8e4ec6", "Pink": "#d6409f",
}


def picture_dir():
    return core.CONFIG_DIR / "pictures"


def badge(name, size=STORED_SIZE):
    letters, color = CLASSES[name]
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(QRectF(0, 0, size, size))
    font = QFont()
    font.setPixelSize(int(size * 0.46))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor("#14151a"))
    painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, letters)
    painter.end()
    return pixmap


def picture(value):
    if value.startswith(CLASS_PREFIX):
        name = value[len(CLASS_PREFIX):]
        return badge(name) if name in CLASSES else QPixmap()
    return QPixmap(value) if value else QPixmap()


def swatch(color, size=16):
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(color) if color else Qt.GlobalColor.transparent)
    return QIcon(pixmap)


def row_icon(account, ratio=1.0):
    size = int(SIZE * ratio)
    bar, gap = int(5 * ratio), int(6 * ratio)
    pixmap = QPixmap(bar + gap + size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    if account.get("color"):
        painter.fillRect(0, 0, bar, size, QColor(account["color"]))

    image = picture(account.get("icon", ""))
    if not image.isNull():
        scaled = image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                              Qt.TransformationMode.SmoothTransformation)
        path = QPainterPath()
        path.addRoundedRect(QRectF(bar + gap, 0, size, size), size / 5, size / 5)
        painter.setClipPath(path)
        painter.drawPixmap(bar + gap - (scaled.width() - size) // 2,
                           -(scaled.height() - size) // 2, scaled)
    painter.end()

    pixmap.setDevicePixelRatio(ratio)
    icon = QIcon()
    icon.addPixmap(pixmap, QIcon.Mode.Normal)
    icon.addPixmap(pixmap, QIcon.Mode.Selected)
    return icon


def import_picture(source):
    image = QImage(str(source))
    if image.isNull():
        raise core.LauncherError(f"this file is not a picture the launcher can read: {source}")
    if max(image.width(), image.height()) > STORED_SIZE:
        image = image.scaled(STORED_SIZE, STORED_SIZE, Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
    picture_dir().mkdir(parents=True, exist_ok=True)
    target = picture_dir() / f"{uuid.uuid4().hex}.png"
    if not image.save(str(target)):
        shutil.rmtree(target, ignore_errors=True)
        raise core.LauncherError(f"could not save the picture to {target}")
    return str(target)


def discard_picture(value):
    if value and not value.startswith(CLASS_PREFIX):
        path = Path(value)
        if path.parent == picture_dir():
            path.unlink(missing_ok=True)


def set_picture(config, account, value):
    old = account.get("icon", "")
    if value == old:
        return
    if value and not value.startswith(CLASS_PREFIX):
        value = import_picture(value)
    account["icon"] = value
    core.save_config(config)
    discard_picture(old)


def set_color(config, account, color):
    account["color"] = color
    core.save_config(config)
