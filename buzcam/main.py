import ctypes
import logging
import logging.handlers
import sys
import threading

from PySide6.QtWidgets import QApplication

from . import APP, VERSION
from .store import Store


def only_one():
    """İkinci kez açılırsa True döner: iki kopya aynı ekranı süremesin."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    only_one.handle = k.CreateMutexW(None, False, "Global\\Buzcam-tek")
    return ctypes.get_last_error() in (183, 5)


def main():
    win = sys.platform == "win32"
    store = Store()
    h = logging.handlers.RotatingFileHandler(store.dir / "buzcam.log", maxBytes=400_000,
                                             backupCount=1, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[h], format="%(asctime)s %(name)s %(levelname)s %(message)s")
    log = logging.getLogger("buzcam")
    log.info("%s %s başladı, %s", APP, VERSION, sys.version)
    sys.excepthook = lambda *a: log.error("yakalanmamış hata", exc_info=a)
    threading.excepthook = lambda a: log.error("iş parçacığı hatası", exc_info=(a.exc_type, a.exc_value, a.exc_traceback))
    if win:
        if only_one():
            u = ctypes.WinDLL("user32")
            u.FindWindowW.restype = ctypes.c_void_p
            u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
            w = u.FindWindowW(None, APP)
            if w and "--tepsi" not in sys.argv:
                u.ShowWindow(ctypes.c_void_p(w), 9)
                u.SetForegroundWindow(ctypes.c_void_p(w))
            return 0
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p("Buzcam.App"))

    from .engine import Engine
    from .sensors import Sensors
    from .ui import Main, load_fonts
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(APP)
    app.setQuitOnLastWindowClosed(False)
    load_fonts()
    sensors = Sensors()
    sensors.start()
    engine = Engine(sensors)
    win_main = Main(store, engine)
    if win:
        try:
            from .system import DropFilter
            f = DropFilter(win_main.winId(), win_main.add_files)
            app.installNativeEventFilter(f)
            win_main.drop_filter = f
        except Exception:
            log.exception("sürükle-bırak kurulamadı")
    if win:
        from .system import repair_autostart
        threading.Thread(target=repair_autostart, daemon=True).start()
    engine.start()
    if "--tepsi" not in sys.argv or not win_main.tray:
        win_main.show()
    code = app.exec()
    engine.stop()
    store.save()
    return code
