import hashlib
import logging
import os
import platform
import sys
from pathlib import Path

from PySide6.QtCore import (QObject, QPointF, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer,
                            Signal)
from PySide6.QtGui import (QAction, QColor, QFontDatabase, QIcon, QImage, QKeySequence, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF, QShortcut)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog,
                               QFrame, QGridLayout, QHBoxLayout, QLabel, QMainWindow, QMenu,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QStackedWidget,
                               QSystemTrayIcon, QVBoxLayout, QWidget)

from . import APP, VERSION, system, winusb
from .engine import VIEW
from .media import STILL, VIDEO, thumbnail
from .render import compose, font, span
from .sensors import LONG

log = logging.getLogger("buzcam.ui")
ASSETS = Path(__file__).with_name("assets")
INK, PANEL, RAISE, LINE = "#0F1719", "#172224", "#203032", "#2C3F42"
TEXT, MUTE, COPPER, GOOD, BAD = "#E9F0EE", "#93A8A9", "#E8935A", "#7CC8A4", "#F08A78"
COLORS = ["#E8935A", "#F2C35B", "#7CC8A4", "#7DC4E8", "#E88AA6", "#F2F6F5"]

QSS = f"""
* {{ font-family: Barlow; font-size: 15px; color: {TEXT}; }}
QMainWindow, #root {{ background: {INK}; }}
#side {{ background: {PANEL}; border-right: 1px solid {LINE}; }}
QLabel {{ background: transparent; }}
#title {{ font-size: 18px; font-weight: 600; }}
#h {{ font-size: 16px; font-weight: 600; }}
#mute {{ color: {MUTE}; font-size: 14px; }}
QPushButton {{ background: {RAISE}; border: 1px solid {LINE}; border-radius: 7px; padding: 8px 14px; font-weight: 500; }}
QPushButton:hover {{ background: #294043; }}
QPushButton:pressed {{ background: {PANEL}; }}
QPushButton:focus, QComboBox:focus {{ border-color: {COPPER}; }}
QPushButton:disabled {{ color: #5d7274; }}
#main {{ background: {COPPER}; color: #23130A; border-color: {COPPER}; font-weight: 600; }}
#main:hover {{ background: #F2A671; }}
#tab {{ background: transparent; border: none; border-bottom: 2px solid transparent; border-radius: 0;
       padding: 8px 2px; margin-right: 22px; font-size: 16px; color: {MUTE}; }}
#tab:hover {{ color: {TEXT}; }}
#tab:checked {{ color: {TEXT}; border-bottom-color: {COPPER}; }}
#tab:focus {{ color: {TEXT}; }}
#pick {{ padding: 8px 12px; }}
#pick:checked {{ border-color: {COPPER}; background: #33302A; }}
#link {{ background: transparent; border: none; color: {COPPER}; padding: 4px 0; }}
#link:hover {{ color: #F2A671; }}
#banner {{ background: #3A2A1E; border: 1px solid #6B4629; border-radius: 8px; }}
QScrollArea, #page {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 40px; margin: 1px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ height: 0; background: none; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {COPPER}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {TEXT}; }}
QSlider::handle:horizontal:focus, QSlider::handle:horizontal:hover {{ background: {COPPER}; }}
QSlider::sub-page:horizontal:disabled, QSlider::handle:horizontal:disabled {{ background: {LINE}; }}
QComboBox {{ background: {RAISE}; border: 1px solid {LINE}; border-radius: 7px; padding: 7px 12px; min-width: 170px; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView, QMenu {{ background: {RAISE}; border: 1px solid {LINE}; selection-background-color: #37504F; outline: none; padding: 4px; }}
QMenu::item {{ padding: 7px 18px; border-radius: 4px; }}
QMenu::item:selected {{ background: #37504F; }}
QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid #4A6265; border-radius: 5px; background: {RAISE}; }}
QCheckBox::indicator:checked {{ background: {COPPER}; border-color: {COPPER}; }}
QCheckBox::indicator:checked {{ image: url("{(ASSETS / 'ok.png').as_posix()}"); }}
QComboBox::down-arrow {{ image: url("{(ASSETS / 'asagi.png').as_posix()}"); width: 16px; height: 16px; }}
QCheckBox:focus {{ color: {COPPER}; }}
QToolTip {{ background: {RAISE}; color: {TEXT}; border: 1px solid {LINE}; padding: 5px; }}
"""


def load_fonts():
    for f in ASSETS.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))


# Logo: soğutucu ekranının camında, buz parçalarından kırılmış bir "oynat" işareti.
SHARDS = (("#E6F6F4", ((88, 60), (88, 138), (126, 120))), ("#7FC3CB", ((88, 138), (88, 196), (126, 120))),
          ("#B4E0E2", ((88, 60), (126, 120), (206, 128))), ("#E8935A", ((88, 196), (126, 120), (206, 128))))


def draw_logo(p, size):
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 256, size / 256)
    p.setPen(Qt.NoPen)
    small = size <= 24
    p.setBrush(QColor("#2E6068"))
    p.drawRoundedRect(QRectF(4, 4, 248, 248), 60, 60)
    if not small:
        p.setBrush(QColor("#0B1517"))
        p.drawRoundedRect(QRectF(24, 24, 208, 208), 44, 44)
    k = 1.16 if small else 1.0
    p.translate(128, 128)
    p.scale(k, k)
    p.translate(-137, -128)
    for color, pts in SHARDS:
        c = QColor(color)
        p.setPen(QPen(c, 1.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))   # parçalar arası çizgi sızmasın
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(*q) for q in pts]))


def app_icon():
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        draw_logo(p, size)
        p.end()
        icon.addPixmap(pm)
    return icon


def glyph(kind, size=20, color=TEXT):
    pm = QPixmap(size * 2, size * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 20, size / 20)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    if kind == "play":
        p.drawPolygon(QPolygonF([QPointF(6, 3.5), QPointF(6, 16.5), QPointF(16.5, 10)]))
    elif kind == "pause":
        p.drawRoundedRect(QRectF(5, 4, 3.6, 12), 1, 1)
        p.drawRoundedRect(QRectF(11.4, 4, 3.6, 12), 1, 1)
    p.end()
    return QIcon(pm)


def clock_text(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


def label(text, name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, name=None, slot=None, check=False):
    b = QPushButton(text)
    if name:
        b.setObjectName(name)
    b.setCheckable(check)
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(lambda *_: slot())
    return b


class Screen(QWidget):
    """Soğutucunun ekranının birebir önizlemesi. Sürükle: kaydır, tekerlek: yakınlaştır."""
    moved = Signal(float, float, float)

    def __init__(self):
        super().__init__()
        self.img, self.view, self.source = None, dict(VIEW), None
        self.grab = None
        self.empty = True
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def glass(self):
        w, h = (self.img.width(), self.img.height()) if self.img else (320, 320)
        room = QRectF(self.rect()).adjusted(16, 16, -16, -16)
        k = min(room.width() / w, room.height() / h)
        r = QRectF(0, 0, w * k, h * k)
        r.moveCenter(room.center())
        return r

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = self.glass()
        p.setPen(QPen(QColor("#3B5356"), 1.2))
        p.setBrush(QColor("#0A1011"))
        p.drawRoundedRect(r.adjusted(-14, -14, 14, 14), 24, 24)
        clip = QPainterPath()
        clip.addRoundedRect(r, 11, 11)
        p.setClipPath(clip)
        if self.img:
            p.drawImage(r, self.img)
        if self.empty:
            p.setPen(QColor(MUTE))
            p.setFont(font("Barlow", 16))
            p.drawText(r, Qt.AlignCenter | Qt.TextWordWrap, "Henüz bir şey oynamıyor.\nSağdan video ekle.")

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and not self.empty:
            self.grab = e.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseReleaseEvent(self, _):
        self.grab = None
        self.setCursor(Qt.OpenHandCursor if not self.empty else Qt.ArrowCursor)

    def mouseMoveEvent(self, e):
        if self.grab is None or not self.source:
            return
        d, self.grab = e.position() - self.grab, e.position()
        w, h = self.img.width(), self.img.height()
        k = w / self.glass().width()
        dw, dh = span(_Size(*self.source), w, h, self.view["zoom"])
        step = lambda px, over: px * k * 2 / abs(over) if abs(over) > 1 else 0
        clamp = lambda v: max(-1.0, min(1.0, v))
        self.moved.emit(self.view["zoom"], clamp(self.view["x"] + step(d.x(), dw - w)),
                        clamp(self.view["y"] + step(d.y(), dh - h)))

    def wheelEvent(self, e):
        if not self.empty:
            z = self.view["zoom"] * 1.0015 ** e.angleDelta().y()
            self.moved.emit(max(0.3, min(4.0, z)), self.view["x"], self.view["y"])


class _Size:
    def __init__(self, w, h):
        self.w, self.h = w, h

    def width(self):
        return self.w

    def height(self):
        return self.h


class ThumbSignals(QObject):
    done = Signal(str, QImage, float, float, float, str)


class ThumbJob(QRunnable):
    def __init__(self, path, cache, sig):
        super().__init__()
        self.path, self.cache, self.sig = path, cache, sig

    def run(self):
        try:
            st = os.stat(self.path)
            key = hashlib.sha1(f"{self.path}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()
            file = self.cache / f"{key}.jpg"
            from .media import open_media
            m = open_media(self.path, 64)
            img, _ = m.at(0)
            ratio_w, ratio_h, secs = float(img.width()), float(img.height()), m.duration
            m.close()
            pic = QImage(str(file)) if file.exists() else QImage()
            if pic.isNull():
                pic, secs = thumbnail(self.path, 260)
                pic.save(str(file), "JPG", 88)
            self.sig.done.emit(self.path, pic, secs, ratio_w, ratio_h, "")
        except Exception as e:
            log.info("küçük resim yok %s: %s", self.path, e)
            self.sig.done.emit(self.path, QImage(), 0, 1, 1, str(e))


class Card(QWidget):
    picked = Signal(str)
    menu = Signal(str, object)

    def __init__(self, path):
        super().__init__()
        self.path, self.pic, self.secs, self.error, self.on = path, None, 0, "", False
        self.ready = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(path)
        self.setAccessibleName(Path(path).name)
        self.setFixedSize(156, 190)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(3, 3, 150, 150)
        path = QPainterPath()
        path.addRoundedRect(r, 9, 9)
        p.fillPath(path, QColor(RAISE))
        p.save()
        p.setClipPath(path)
        if self.pic:
            p.drawImage(r, self.pic)
        else:
            p.setPen(QColor(BAD if self.error else MUTE))
            p.setFont(font("Barlow", 13))
            p.drawText(r.adjusted(10, 10, -10, -10), Qt.AlignCenter | Qt.TextWordWrap,
                       self.error or "Hazırlanıyor")
        if self.secs:
            t = clock_text(self.secs)
            p.setFont(font("Barlow", 13, 600))
            w = p.fontMetrics().horizontalAdvance(t) + 12
            b = QRectF(r.right() - w - 6, r.bottom() - 26, w, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(8, 14, 16, 205))
            p.drawRoundedRect(b, 5, 5)
            p.setPen(QColor(TEXT))
            p.drawText(b, Qt.AlignCenter, t)
        p.restore()
        if self.on or self.hasFocus() or self.underMouse():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(COPPER if self.on or self.hasFocus() else "#5A7679"), 2.5 if self.on else 1.5))
            p.drawPath(path)
        p.setFont(font("Barlow", 14, 600 if self.on else 500))
        p.setPen(QColor(TEXT if self.on else "#C3D0CF"))
        name = p.fontMetrics().elidedText(Path(self.path).stem, Qt.ElideRight, 148)
        p.drawText(QRectF(4, 158, 148, 24), Qt.AlignLeft | Qt.AlignVCenter, name)

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.picked.emit(self.path)

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.picked.emit(self.path)
        elif e.key() == Qt.Key_Delete:
            self.menu.emit(self.path, None)
        else:
            super().keyPressEvent(e)

    def contextMenuEvent(self, e):
        self.menu.emit(self.path, e.globalPos())


class StyleTile(QPushButton):
    """Gösterge düzeninin gerçek çizimiyle küçük örneği."""
    DEMO = {"cpu_temp": 62, "cpu_use": 38, "gpu_temp": 55, "gpu_use": 71, "gpu_power": 210, "ram": 46}

    def __init__(self, style, name):
        super().__init__()
        self.style_id, self.name, self.gauge = style, name, None
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.setFixedSize(118, 146)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        r = QRectF(3, 3, 112, 112)
        path = QPainterPath()
        path.addRoundedRect(r, 9, 9)
        p.save()
        p.setClipPath(path)
        g = {**(self.gauge or {}), "style": self.style_id, "dim": 0}
        p.drawImage(r, compose(None, 320, 320, VIEW, g, self.DEMO))
        if self.style_id == "off":
            p.setPen(QColor(MUTE))
            p.setFont(font("Barlow", 14))
            p.drawText(r, Qt.AlignCenter, "Sadece\nvideo")
        p.restore()
        hot = self.isChecked() or self.hasFocus()
        p.setPen(QPen(QColor(COPPER if hot else LINE), 2.5 if self.isChecked() else 1.5))
        p.drawPath(path)
        p.setPen(QColor(TEXT if self.isChecked() else MUTE))
        p.setFont(font("Barlow", 14, 500))
        p.drawText(QRectF(0, 118, 118, 26), Qt.AlignCenter, self.name)


class Swatch(QPushButton):
    def __init__(self, color):
        super().__init__()
        self.color = color
        self.setCheckable(True)
        self.setAccessibleName(f"Renk {color}")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(34, 34)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.isChecked() or self.hasFocus():
            p.setPen(QPen(QColor(TEXT), 2))
            p.drawEllipse(QRectF(2, 2, 30, 30))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(self.color))
        p.drawEllipse(QRectF(6, 6, 22, 22))


class Main(QMainWindow):
    def __init__(self, store, engine, tray=True):
        super().__init__()
        self.store, self.engine = store, engine
        self.cards, self.sizes, self.state, self.quitting = {}, {}, "none", False
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(2)
        self.thumb = ThumbSignals()
        self.thumb.done.connect(self.thumb_done)
        self.setWindowTitle(APP)
        self.setWindowIcon(app_icon())
        self.resize(1120, 740)
        self.setMinimumSize(900, 620)
        self.setStyleSheet(QSS)
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        row = QHBoxLayout(root)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self.build_side())
        row.addWidget(self.build_pages(), 1)

        self.saver = QTimer(self, interval=600, singleShot=True, timeout=store.save)
        self.watch = QTimer(self, interval=4000, timeout=self.check_rivals)
        self.watch.start()
        engine.preview.connect(self.on_frame)
        engine.ended.connect(self.next_item)
        engine.failed.connect(self.on_failed)
        engine.link.connect(self.on_link)
        engine.rate.connect(self.on_rate)
        QShortcut(QKeySequence(Qt.Key_Space), self, self.toggle)
        QShortcut(QKeySequence.Paste, self, self.paste)
        self.tray = self.build_tray() if tray and QSystemTrayIcon.isSystemTrayAvailable() else None

        for it in store["items"]:
            self.add_card(it["path"])
        self.flow()
        self.push()
        if store["current"] and store["current"] in self.cards:
            self.play(store["current"])
        self.check_rivals()

    # ------------------------------------------------------------ kurulum
    def build_side(self):
        side = QFrame(objectName="side")
        side.setFixedWidth(408)
        v = QVBoxLayout(side)
        v.setContentsMargins(22, 20, 22, 18)
        v.setSpacing(12)
        top = QHBoxLayout()
        self.dot = QLabel("●")
        self.status = label("Ekran aranıyor", "mute", True)
        top.addWidget(self.dot, 0, Qt.AlignTop)
        top.addWidget(self.status, 1)
        v.addLayout(top)
        self.screen = Screen()
        self.screen.moved.connect(self.on_view)
        v.addWidget(self.screen, 1)
        self.now = label("", "title")
        v.addWidget(self.now)
        bar = QHBoxLayout()
        bar.setSpacing(12)
        self.play_btn = button("", None, self.toggle)
        self.play_btn.setFixedSize(42, 38)
        self.play_btn.setIconSize(QSize(20, 20))
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setRange(0, 1000)
        self.seek.setAccessibleName("Video konumu")
        self.seek.sliderMoved.connect(lambda x: self.engine.seek(x / 1000 * self.duration))
        self.seek.sliderReleased.connect(lambda: self.engine.seek(self.seek.value() / 1000 * self.duration))
        self.time = label("", "mute")
        self.duration = 0
        for w in (self.play_btn, self.time):
            bar.addWidget(w)
        bar.insertWidget(1, self.seek, 1)
        v.addLayout(bar)
        z = QHBoxLayout()
        z.addWidget(label("Yakınlık", "mute"))
        self.zoom = QSlider(Qt.Horizontal)
        self.zoom.setRange(30, 400)
        self.zoom.setValue(100)
        self.zoom.setAccessibleName("Yakınlık")
        self.zoom.valueChanged.connect(
            lambda x: self.on_view(x / 100, self.screen.view["x"], self.screen.view["y"]))
        z.addWidget(self.zoom, 1)
        self.fit = button("Ortala", "link", lambda: self.on_view(1.0, 0.0, 0.0))
        self.whole = button("Tamamını sığdır", "link", self.fit_whole)
        z.addWidget(self.fit)
        z.addWidget(self.whole)
        v.addLayout(z)
        s = QHBoxLayout()
        s.addWidget(label("Hız", "mute"))
        self.speeds = QButtonGroup(self)
        for x in (0.5, 1.0, 1.5, 2.0):
            b = button(f"{x:g}×".replace(".", ","), "pick", lambda x=x: self.set_view(speed=x), True)
            b.setProperty("v", x)
            self.speeds.addButton(b)
            s.addWidget(b)
        s.addStretch()
        v.addLayout(s)
        self.set_controls(False)
        return side

    def build_pages(self):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(28, 16, 20, 14)
        v.setSpacing(14)
        tabs, self.stack, group = QHBoxLayout(), QStackedWidget(), QButtonGroup(self)
        tabs.setSpacing(0)
        for i, (name, page) in enumerate((("Kütüphane", self.build_library()),
                                          ("Göstergeler", self.build_gauges()),
                                          ("Ayarlar", self.build_settings()))):
            b = button(name, "tab", lambda i=i: self.stack.setCurrentIndex(i), True)
            group.addButton(b)
            b.setChecked(i == 0)
            tabs.addWidget(b)
            self.stack.addWidget(page)
        self.tabs = group
        tabs.addStretch()
        v.addLayout(tabs)
        self.banner = QFrame(objectName="banner")
        h = QHBoxLayout(self.banner)
        h.setContentsMargins(14, 10, 10, 10)
        self.banner_text = label("", None, True)
        self.banner_slot = lambda: None
        self.banner_btn = button("", None, lambda: self.banner_slot())
        h.addWidget(self.banner_text, 1)
        h.addWidget(self.banner_btn)
        self.banner.hide()
        self.banner_for = None
        v.addWidget(self.banner)
        v.addWidget(self.stack, 1)
        return box

    def build_library(self):
        page = QWidget(objectName="page")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        h = QHBoxLayout()
        h.addWidget(button("Video veya resim ekle", "main", self.pick))
        self.chain = QCheckBox("Hepsini sırayla oynat")
        self.chain.setChecked(self.store["playlist"])
        self.chain.toggled.connect(self.on_chain)
        h.addSpacing(10)
        h.addWidget(self.chain)
        h.addStretch()
        v.addLayout(h)
        self.hint = label("Dosyaları buraya sürükleyip bırakabilirsin. MP4, MKV, WebM, MOV, AVI, GIF, "
                          "PNG, JPG ve daha fazlası çalışır; önceden dönüştürmek gerekmez.", "mute", True)
        v.addWidget(self.hint)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inner = QWidget(objectName="page")
        self.grid = QGridLayout(inner)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.scroll.setWidget(inner)
        v.addWidget(self.scroll, 1)
        return page

    def scroller(self):
        page = QWidget(objectName="page")
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 4, 10, 10)
        v.setSpacing(10)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setWidget(page)
        return area, v

    def build_gauges(self):
        area, v = self.scroller()
        g = self.store["gauge"]
        v.addWidget(label("Videonun üstünde ne görünsün?", "h"))
        tiles, self.tiles = QHBoxLayout(), QButtonGroup(self)
        tiles.setSpacing(10)
        for k, n in (("off", "Kapalı"), ("ring", "Halka"), ("pair", "İkili"), ("strip", "Alt şerit"),
                     ("clock", "Saat")):
            t = StyleTile(k, n)
            t.gauge = g
            t.setChecked(g["style"] == k)
            t.clicked.connect(lambda *_, k=k: self.set_gauge(style=k))
            self.tiles.addButton(t)
            tiles.addWidget(t)
        tiles.addStretch()
        v.addLayout(tiles)
        v.addSpacing(12)
        v.addWidget(label("Gösterilecek değerler", "h"))
        h = QHBoxLayout()
        h.setSpacing(10)
        self.metrics = []
        for slot in ("a", "b"):
            c = QComboBox()
            for k, n in LONG.items():
                c.addItem(n, k)
            c.setCurrentIndex(max(0, c.findData(g[slot])))
            c.currentIndexChanged.connect(lambda _, c=c, s=slot: self.set_gauge(**{s: c.currentData()}))
            h.addWidget(c)
            self.metrics.append(c)
        h.addStretch()
        v.addLayout(h)
        self.live = label("", "mute", True)
        v.addWidget(self.live)
        v.addSpacing(12)
        v.addWidget(label("Renk", "h"))
        h = QHBoxLayout()
        h.setSpacing(4)
        self.swatches = QButtonGroup(self)
        for col in COLORS:
            s = Swatch(col)
            s.setChecked(col == g["color"])
            s.clicked.connect(lambda *_, col=col: self.set_gauge(color=col))
            self.swatches.addButton(s)
            h.addWidget(s)
        h.addStretch()
        v.addLayout(h)
        v.addSpacing(12)
        v.addWidget(label("Yazılar okunsun diye videoyu karart", "h"))
        d = QSlider(Qt.Horizontal)
        d.setRange(0, 85)
        d.setValue(g["dim"])
        d.setMaximumWidth(360)
        d.setAccessibleName("Karartma")
        d.valueChanged.connect(lambda x: self.set_gauge(dim=x))
        v.addWidget(d)
        v.addStretch()
        t = QTimer(self, interval=1000, timeout=self.show_live)
        t.start()
        self.show_live()
        return area

    def build_settings(self):
        area, v = self.scroller()
        v.addWidget(label("Parlaklık", "h"))
        b = QSlider(Qt.Horizontal)
        b.setRange(10, 100)
        b.setValue(self.store["bright"])
        b.setMaximumWidth(360)
        b.setAccessibleName("Parlaklık")
        b.valueChanged.connect(lambda x: self.keep(bright=x))
        v.addWidget(b)
        v.addSpacing(10)
        for title, key, opts in (("Ekran yönü", "turn", ((0, "0°"), (90, "90°"), (180, "180°"), (270, "270°"))),
                                 ("Akıcılık", "fps", ((24, "24 kare"), (30, "30 kare"), (60, "60 kare")))):
            v.addWidget(label(title, "h"))
            h, group = QHBoxLayout(), QButtonGroup(self)
            for x, n in opts:
                c = button(n, "pick", lambda key=key, x=x: self.keep(**{key: x}), True)
                c.setChecked(self.store[key] == x)
                group.addButton(c)
                h.addWidget(c)
            h.addStretch()
            v.addLayout(h)
            v.addSpacing(10)
        v.addWidget(label("Windows", "h"))
        self.auto = QCheckBox("Bilgisayar açılınca arka planda başlat")
        self.auto.setChecked(system.autostart_on())
        self.auto.setEnabled(system.IS_WIN)
        self.auto.toggled.connect(self.on_auto)
        v.addWidget(self.auto)
        v.addSpacing(10)
        v.addWidget(label("Ekran çalışmıyorsa", "h"))
        v.addWidget(label("Bu bilgide ekranının USB kimliği ve verdiği cevap yazar. Sorun bildirirken "
                          "bunu da yapıştır.", "mute", True))
        h = QHBoxLayout()
        self.copy_btn = button("Tanı bilgisini kopyala", None, self.copy_report)
        h.addWidget(self.copy_btn)
        h.addWidget(button("Ekrana yeniden bağlan", None, self.engine.retry))
        h.addStretch()
        v.addLayout(h)
        v.addStretch()
        v.addWidget(label(f"{APP} {VERSION}", "mute"))
        return area

    def build_tray(self):
        t = QSystemTrayIcon(app_icon(), self)
        t.setToolTip(APP)
        m = QMenu()
        m.setStyleSheet(QSS)
        for text, slot in ((f"{APP}'i aç", self.reveal), ("Oynat / duraklat", self.toggle), ("Çık", self.leave)):
            a = QAction(text, m)
            a.triggered.connect(lambda *_, s=slot: s())
            m.addAction(a)
        t.setContextMenu(m)
        self.tray_menu = m
        t.activated.connect(lambda why: self.reveal() if why == QSystemTrayIcon.Trigger else None)
        t.show()
        return t

    # ------------------------------------------------------------ kütüphane
    def item(self, path):
        return next((i for i in self.store["items"] if i["path"] == path), None)

    def add_card(self, path):
        c = Card(path)
        c.picked.connect(self.play)
        c.menu.connect(self.card_menu)
        self.cards[path] = c
        self.pool.start(ThumbJob(path, self.store.dir / "thumbs", self.thumb))

    def thumb_done(self, path, pic, secs, w, h, error):
        c = self.cards.get(path)
        if not c:
            return
        c.pic = None if pic.isNull() else pic
        c.secs, c.error, c.ready = secs, error, True
        self.sizes[path] = (w, h)
        if path == self.store["current"]:
            self.screen.source = (w, h)
        c.update()

    def add_files(self, files):
        new = []
        for f in files:
            f = os.path.normpath(f)
            if os.path.isdir(f):
                new += [os.path.join(f, n) for n in sorted(os.listdir(f))
                        if os.path.splitext(n)[1].lower() in STILL | VIDEO]
            elif os.path.isfile(f):
                new.append(f)
        first = None
        for f in new:
            first = first or f
            if f not in self.cards:
                self.store["items"].append({"path": f})
                self.add_card(f)
        if first:
            self.flow()
            self.play(first)
            self.tabs.buttons()[0].click()

    def pick(self):
        ext = " ".join("*" + e for e in sorted(VIDEO | STILL))
        files, _ = QFileDialog.getOpenFileNames(self, "Video veya resim seç", "",
                                                f"Video ve resimler ({ext});;Bütün dosyalar (*)")
        self.add_files(files)

    def paste(self):
        self.add_files([u.toLocalFile() for u in QApplication.clipboard().mimeData().urls()
                        if u.isLocalFile()])

    def card_menu(self, path, pos):
        if pos is None:
            return self.remove(path)
        m = QMenu(self)
        m.addAction("Oynat", lambda: self.play(path))
        m.addAction("Listeden çıkar", lambda: self.remove(path))
        m.exec(pos)

    def remove(self, path):
        """Sadece listeden çıkarır, dosyaya dokunmaz."""
        c = self.cards.pop(path, None)
        if not c:
            return
        self.grid.removeWidget(c)
        c.deleteLater()
        self.store["items"] = [i for i in self.store["items"] if i["path"] != path]
        if self.store["current"] == path:
            self.store["current"] = None
            self.engine.clear()
            self.screen.empty, self.screen.source = True, None
            self.now.setText("")
            self.set_controls(False)
            if self.banner_for == "file":
                self.say(None)
        self.flow()
        self.saver.start()

    def flow(self):
        cols = max(1, (self.scroll.viewport().width() + 12) // 168)
        for i, it in enumerate(self.store["items"]):
            self.grid.addWidget(self.cards[it["path"]], i // cols, i % cols)
        self.chain.setVisible(len(self.cards) > 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.flow()

    def showEvent(self, e):
        super().showEvent(e)
        QTimer.singleShot(0, self.flow)

    # ------------------------------------------------------------ oynatma
    def play(self, path):
        it = self.item(path)
        if not it:
            return
        if self.banner_for == "file":
            self.say(None)
        self.store["current"] = path
        for p, c in self.cards.items():
            c.on = p == path
            c.update()
        view = {k: it.get(k, v) for k, v in VIEW.items()}
        self.screen.view, self.screen.empty = view, False
        self.screen.source = self.sizes.get(path)
        self.screen.setCursor(Qt.OpenHandCursor)
        self.now.setText(self.now.fontMetrics().elidedText(Path(path).stem, Qt.ElideRight, 360))
        self.set_controls(True)
        self.sync_view()
        self.engine.play(path, view)
        self.play_icon()
        self.saver.start()

    def next_item(self):
        paths = [i["path"] for i in self.store["items"]]
        if not paths:
            return
        cur = self.store["current"]
        self.play(paths[(paths.index(cur) + 1) % len(paths)] if cur in paths else paths[0])

    def on_failed(self, path, why):
        c = self.cards.get(path)
        if c:
            c.error, c.pic = why, None
            c.update()
        ok = [p for p, c in self.cards.items() if not c.error]
        if self.store["playlist"] and ok:
            return self.next_item()
        self.say("file", f"{Path(path).name}: {why}", "Listeden çıkar", lambda: self.remove(path))

    def toggle(self):
        if self.store["current"]:
            self.engine.set(paused=not self.engine.paused)
            self.play_icon()

    def play_icon(self):
        p = self.engine.paused
        self.play_btn.setIcon(glyph("play" if p else "pause"))
        self.play_btn.setAccessibleName("Oynat" if p else "Duraklat")

    def set_controls(self, on):
        for w in (self.play_btn, self.seek, self.zoom, self.fit, self.whole, *self.speeds.buttons()):
            w.setEnabled(on)
        self.play_icon()

    def on_frame(self, img, pos, dur):
        self.engine.shown = True
        self.screen.img = img
        if self.isVisible():
            self.screen.update()
            self.duration = dur
            self.seek.setEnabled(dur > 0)
            if not self.seek.isSliderDown():
                self.seek.setValue(round(pos / dur * 1000) if dur else 0)
            self.time.setText(f"{clock_text(pos)} / {clock_text(dur)}" if dur else "")

    def on_view(self, zoom, x, y):
        self.set_view(zoom=zoom, x=x, y=y)

    def set_view(self, **kw):
        it = self.item(self.store["current"]) if self.store["current"] else None
        if not it:
            return
        self.screen.view.update(kw)
        it.update(self.screen.view)
        self.engine.set(view=dict(self.screen.view))
        self.sync_view()
        self.saver.start()

    def fit_whole(self):
        s = self.screen.source
        if s and self.screen.img:
            w, h = self.screen.img.width(), self.screen.img.height()
            self.on_view(max(0.3, min(w / s[0], h / s[1]) / max(w / s[0], h / s[1])), 0.0, 0.0)

    def sync_view(self):
        self.zoom.blockSignals(True)
        self.zoom.setValue(round(self.screen.view["zoom"] * 100))
        self.zoom.blockSignals(False)
        for b in self.speeds.buttons():
            b.setChecked(b.property("v") == self.screen.view["speed"])

    # ------------------------------------------------------------ ayarlar
    def push(self):
        s = self.store
        self.engine.set(gauge=dict(s["gauge"]), turn=s["turn"], bright=s["bright"], fps=s["fps"],
                        playlist=s["playlist"] and len(s["items"]) > 1)

    def keep(self, **kw):
        for k, v in kw.items():
            self.store[k] = v
        self.push()
        self.saver.start()

    def set_gauge(self, **kw):
        self.store["gauge"].update(kw)
        for t in self.tiles.buttons():
            t.update()
        self.keep()
        self.show_live()

    def on_chain(self, on):
        self.keep(playlist=on)

    def on_auto(self, on):
        if not system.set_autostart(on):
            self.auto.blockSignals(True)
            self.auto.setChecked(not on)
            self.auto.blockSignals(False)
            self.say("auto", "Otomatik başlatma ayarlanamadı.", "Tamam", lambda: self.say(None))

    def show_live(self):
        if not hasattr(self, "metrics"):
            return
        g, v = self.store["gauge"], self.engine.sensors.values
        if "cpu_temp" in (g["a"], g["b"]) and v.get("cpu_temp") is None:
            self.live.setText("CPU sıcaklığı için HWiNFO programı açık olmalı ve ayarlarında "
                              "Shared Memory Support seçili olmalı. Öbür değerler ek program istemez.")
        else:
            self.live.setText("")

    # ------------------------------------------------------------ durum
    def on_link(self, state, text):
        self.state = state
        color, msg = {"ok": (GOOD, f"Ekran bağlı, {text}"), "wait": (COPPER, text + "…"),
                      "none": (MUTE, "Ekran bulunamadı. USB kablosu takılı mı?")}.get(state, (BAD, text))
        self.dot.setStyleSheet(f"color: {color}; font-size: 13px; padding-top: 2px;")
        self.link_text = msg
        self.status.setText(msg)

    def on_rate(self, fps):
        if self.state == "ok":
            live = self.screen.source and self.duration and not self.engine.paused
            self.status.setText(self.link_text + (f", {fps:.0f} kare/sn" if live else ""))

    def say(self, who, text="", btn="", slot=None):
        self.banner_for = who
        self.banner.setVisible(bool(who))
        if who:
            self.banner_text.setText(text)
            self.banner_btn.setText(btn)
            self.banner_slot = slot

    def check_rivals(self):
        try:
            there = system.IS_WIN and bool(system.rivals())
        except Exception:
            log.exception("süreç listesi")
            return
        if there and self.banner_for is None:
            self.say("trcc", "TRCC açık. Ekranı aynı anda iki program süremez.", "TRCC'yi kapat", self.kill_trcc)
        elif not there and self.banner_for == "trcc":
            self.say(None)

    def kill_trcc(self):
        if system.close_rivals():
            self.say(None)
            self.engine.retry()
        else:
            self.banner_text.setText("TRCC kapanmadı. Görev Yöneticisi'nden kapat.")

    def report(self):
        usb = " ".join(f"{a:04X}:{b:04X}" for a, b in winusb.usb_devices())
        logf = self.store.dir / "buzcam.log"
        tail = logf.read_text("utf-8", "replace").splitlines()[-40:] if logf.exists() else []
        text = "\n".join([f"{APP} {VERSION} / {platform.platform()}", f"durum: {self.status.text()}",
                          f"gönderilen kare: {self.engine.sent}", *self.engine.report, f"usb: {usb}",
                          f"gpu: {self.engine.sensors.gpu_name or '-'}", "--- kayıt", *tail])
        return text.replace(str(Path.home()), "~")   # herkese açık paylaşılabilir: kullanıcı adı çıkmasın

    def copy_report(self):
        QApplication.clipboard().setText(self.report())
        self.copy_btn.setText("Kopyalandı")
        QTimer.singleShot(2000, lambda: self.copy_btn.setText("Tanı bilgisini kopyala"))

    def reveal(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def leave(self):
        self.quitting = True
        self.close()
        QApplication.quit()

    def closeEvent(self, e):
        self.store.save()
        if self.tray and not self.quitting:
            e.ignore()
            self.hide()
            if not self.store["tray_told"]:
                self.store["tray_told"] = True
                self.store.save()
                self.tray.showMessage(APP, "Arka planda oynatmaya devam ediyor. Kapatmak için saat "
                                           "yanındaki simgeye sağ tıkla.", app_icon())
        else:
            e.accept()
            QApplication.quit()
