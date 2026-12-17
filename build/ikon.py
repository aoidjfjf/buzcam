"""app.ico dosyasını programın kendi logo çiziminden üretir: python build/ikon.py"""
import io, os, pathlib, struct, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
P = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(P))
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtWidgets import QApplication
from buzcam.ui import app_icon
app = QApplication([])
sizes, icon, pngs = (16, 20, 24, 32, 40, 48, 64, 128, 256), app_icon(), []
for s in sizes:
    b = QBuffer(); b.open(QIODevice.WriteOnly); icon.pixmap(s, s).save(b, "PNG"); pngs.append(bytes(b.data()))
off, head = 6 + 16 * len(sizes), struct.pack("<HHH", 0, 1, len(sizes))
for s, d in zip(sizes, pngs):
    head += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(d), off); off += len(d)
(P / "app.ico").write_bytes(head + b"".join(pngs))
