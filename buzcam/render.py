"""Ekrana gidecek kareyi çizme ve ekranın istediği biçime çevirme."""
import math
import time

import numpy as np
from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QTransform

from .sensors import FULL, NAMES

NUM = "Barlow Condensed"
TXT = "Barlow"
AYLAR = ("Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık").split()
GUN = ("Pazartesi Salı Çarşamba Perşembe Cuma Cumartesi Pazar").split()


def font(family, px, weight=QFont.Medium):
    f = QFont(family)
    f.setPixelSize(max(6, round(px)))
    f.setWeight(QFont.Weight(weight))
    return f


def span(img, w, h, zoom):
    """Görüntünün ekranı tam kaplayan boyu (zoom<1 olunca kenarda boşluk kalır)."""
    k = max(w / img.width(), h / img.height()) * zoom
    return img.width() * k, img.height() * k


def compose(img, w, h, view, gauge, values):
    out = QImage(w, h, QImage.Format_RGB32)
    out.fill(Qt.black)
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform | QPainter.TextAntialiasing)
    if img is not None:
        dw, dh = span(img, w, h, view["zoom"])
        x = (w - dw) / 2 + view["x"] * abs(dw - w) / 2
        y = (h - dh) / 2 + view["y"] * abs(dh - h) / 2
        p.drawImage(QRectF(x, y, dw, dh), img)
    if gauge["style"] != "off":
        if gauge["dim"]:
            p.fillRect(out.rect(), QColor(0, 0, 0, int(gauge["dim"] * 2.55)))
        # Kare olmayan ekranlarda göstergeler ortadaki karede durur
        s = min(w, h)
        p.translate((w - s) / 2, (h - s) / 2)
        p.scale(s / 320, s / 320)
        STYLES[gauge["style"]](p, gauge, values)
    p.end()
    return out


def _txt(p, rect, text, f, color, align=Qt.AlignCenter):
    """Video üstünde okunaklı kalsın diye hafif gölgeli yazı."""
    p.setFont(f)
    p.setPen(QColor(0, 0, 0, 150))
    p.drawText(rect.translated(0, 1.5), align | Qt.TextDontClip, text)
    p.setPen(color)
    p.drawText(rect, align | Qt.TextDontClip, text)


def _val(values, key):
    v = values.get(key)
    name, unit = NAMES[key]
    return name, ("--" if v is None else str(round(v))), unit, \
        (0 if v is None else min(1, max(0, v / FULL.get(key, 100))))


WHITE = QColor("#F2F6F5")


def _number(p, box, num, unit, px, color=WHITE, small=0.46):
    big, lit = font(NUM, px, QFont.DemiBold), font(NUM, px * small, QFont.Medium)
    p.setFont(big)
    a = p.fontMetrics().horizontalAdvance(num)
    p.setFont(lit)
    b = p.fontMetrics().horizontalAdvance(unit)
    x = box.center().x() - (a + b + 3) / 2
    _txt(p, QRectF(x, box.y(), a, box.height()), num, big, color)
    _txt(p, QRectF(x + a + 3, box.y() - px * 0.17, b, box.height()), unit, lit, color)


def ring(p, g, values):
    accent = QColor(g["color"])
    for key, start, sign in ((g["a"], 258, -1), (g["b"], 282, 1)):
        name, num, unit, part = _val(values, key)
        r = QRectF(17, 17, 286, 286)
        p.setPen(QPen(QColor(255, 255, 255, 46), 13, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, start * 16, sign * 156 * 16)
        if part > 0.005:
            p.setPen(QPen(accent if sign < 0 else WHITE, 13, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(r, start * 16, int(sign * 156 * 16 * part))
        left = 46 if sign < 0 else 163
        box = QRectF(left, 104, 111, 90)
        _number(p, box, num, unit, 78)
        _txt(p, QRectF(left, 192, 111, 26), name, font(TXT, 21, QFont.DemiBold),
             accent if sign < 0 else WHITE)


def pair(p, g, values):
    accent = QColor(g["color"])
    for key, y, col in ((g["a"], 34, accent), (g["b"], 178, WHITE)):
        name, num, unit, part = _val(values, key)
        _txt(p, QRectF(30, y, 90, 100), name, font(TXT, 30, QFont.DemiBold), col,
             Qt.AlignLeft | Qt.AlignVCenter)
        _number(p, QRectF(130, y - 4, 170, 100), num, unit, 106)
        bar = QRectF(30, y + 101, 260, 7)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 46))
        p.drawRoundedRect(bar, 3.5, 3.5)
        if part > 0.01:
            p.setBrush(col)
            p.drawRoundedRect(QRectF(30, y + 101, 260 * part, 7), 3.5, 3.5)


def strip(p, g, values):
    accent = QColor(g["color"])
    for key, x, col in ((g["a"], 14, accent), (g["b"], 166, WHITE)):
        name, num, unit, _ = _val(values, key)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(8, 14, 16, 170))
        p.drawRoundedRect(QRectF(x, 246, 140, 60), 12, 12)
        _txt(p, QRectF(x + 14, 246, 50, 60), name, font(TXT, 20, QFont.DemiBold), col,
             Qt.AlignLeft | Qt.AlignVCenter)
        _number(p, QRectF(x + 56, 245, 80, 60), num, unit, 44)


def clock(p, g, values):
    t = time.localtime()
    _txt(p, QRectF(0, 82, 320, 120), time.strftime("%H:%M", t), font(NUM, 128, QFont.DemiBold), WHITE)
    _txt(p, QRectF(0, 204, 320, 32), f"{t.tm_mday} {AYLAR[t.tm_mon - 1]} {GUN[t.tm_wday]}",
         font(TXT, 23, QFont.Medium), QColor(g["color"]))


STYLES = {"ring": ring, "pair": pair, "strip": strip, "clock": clock}


def encode(img, prof, turn, bright):
    """Bitmiş kareyi ekrana gidecek baytlara çevirir."""
    if bright < 100:
        img = img.copy()
        p = QPainter(img)
        p.fillRect(img.rect(), QColor(0, 0, 0, round((100 - bright) * 2.55)))
        p.end()
    a = prof.angle(turn)
    if a:
        img = img.transformed(QTransform().rotate(a))
    if prof.jpeg:
        for q in (92, 80, 65, 45):
            buf = QBuffer()
            buf.open(QIODevice.WriteOnly)
            img.save(buf, "JPG", q)
            data = bytes(buf.data())
            if len(data) < 450_000:
                break
        return data
    img = img.convertToFormat(QImage.Format_RGB16)
    arr = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())
    arr = arr[:, :img.width() * 2].reshape(-1, 2)
    return (arr[:, ::-1] if prof.big else arr).tobytes()
