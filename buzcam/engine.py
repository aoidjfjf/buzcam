"""Oynatma ve ekrana gönderme. İki ayrı iş parçacığı: USB takılsa bile arayüz donmaz."""
import logging
import threading
import time

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from . import panels
from .media import MediaError, open_media
from .render import compose, encode
from .winusb import AccessDenied, PanelError

log = logging.getLogger("buzcam.engine")
DEFAULT = panels.Profile(320, 320, big=True)
VIEW = {"zoom": 1.0, "x": 0.0, "y": 0.0, "speed": 1.0}


class Engine(QObject):
    preview = Signal(QImage, float, float)      # kare, konum, süre
    ended = Signal()                            # liste modunda sıradakine geç
    failed = Signal(str, str)                   # dosya, sebep
    link = Signal(str, str)                     # durum, açıklama
    rate = Signal(float)                        # ekrana gerçekte giden kare/sn

    def __init__(self, sensors, finder=panels.detect):
        super().__init__()
        self.sensors, self.finder = sensors, finder
        self.lock = threading.Condition()
        self.profile = DEFAULT
        self.view, self.gauge = dict(VIEW), {"style": "off", "dim": 0, "color": "#E8935A",
                                             "a": "cpu_temp", "b": "gpu_temp"}
        self.turn, self.bright, self.fps = 0, 100, 30
        self.paused = self.playlist = False
        self.still_secs = 10
        self._want = self._seek = None
        self._frame = None
        self._seq = 0
        self._stop = False
        self._retry = threading.Event()
        self.report, self.last_error = [], ""
        self.sent = 0
        self.shown = True                       # arayüz son kareyi çizdi mi
        self.threads = [threading.Thread(target=f, daemon=True, name=f.__name__)
                        for f in (self._play, self._send)]

    def start(self):
        for t in self.threads:
            t.start()

    def stop(self):
        with self.lock:
            self._stop = True
            self.lock.notify_all()
        self._retry.set()
        for t in self.threads:
            t.join(3)

    # ---- arayüzden çağrılanlar
    def play(self, path, view):
        with self.lock:
            self._want, self.view, self.paused = (path,), {**VIEW, **view}, False
            self.lock.notify_all()

    def clear(self):
        with self.lock:
            self._want = (None,)
            self.lock.notify_all()

    def seek(self, t):
        with self.lock:
            self._seek = t
            self.lock.notify_all()

    def set(self, **kw):
        with self.lock:
            for k, v in kw.items():
                setattr(self, k, v)
            self.lock.notify_all()

    def retry(self):
        self._retry.set()

    # ---- oynatma
    def _play(self):
        src, path, pos, last, waiting = None, None, 0.0, time.perf_counter(), False
        short, due, shown_at = None, 0.0, 0.0
        while True:
            t0 = time.perf_counter()
            with self.lock:
                if self._stop:
                    break
                want, self._want = self._want, None
                seek, self._seek = self._seek, None
                prof, view, gauge, turn = self.profile, dict(self.view), dict(self.gauge), self.turn
                paused, loop_one = self.paused, not self.playlist
            w, h = prof.canvas(turn)
            need = int(min(w, h) * 1.5) if w == h else max(w, h)
            if want is None and short != need and path:
                want, seek = (path,), pos        # ekran boyu değişti, dosyayı yeniden aç
            if want is not None:
                if src:
                    src.close()
                src, path, short, waiting = None, want[0], need, False
                pos = 0.0
                if path:
                    try:
                        src = open_media(path, need)
                    except Exception as e:
                        if not isinstance(e, MediaError):
                            log.exception("açılamadı: %s", path)
                        self.failed.emit(path, str(e))
                last = time.perf_counter()
            img = None
            if src:
                try:
                    if seek is not None:
                        src.seek(seek)
                        pos, waiting = seek, False
                    elif not paused:
                        pos += (t0 - last) * view["speed"]
                    img, done = src.at(pos)
                    if src.live and pos - src.pos > 1 and not done:
                        pos = src.pos            # yetişemedi; saati görüntüye çek
                    if not src.live:
                        done = pos >= self.still_secs
                    if done and not paused:
                        if loop_one:
                            pos = 0.0
                            if src.live:
                                src.seek(0)
                        elif not waiting:
                            waiting = True
                            self.ended.emit()
                except Exception as e:
                    log.exception("oynatma hatası")
                    src.close()
                    src = None
                    self.failed.emit(path, f"Oynatılamadı: {e}")
            last = t0
            frame = compose(img, w, h, view, gauge, self.sensors.values)
            # arayüz yavaşsa kare biriktirme; önizlemeye saniyede 30 kare yeter
            if self.shown and t0 - shown_at > 0.028:
                self.shown, shown_at = False, t0
                self.preview.emit(frame, min(pos, src.duration) if src else 0.0,
                                  src.duration if src else 0.0)
            with self.lock:
                self._frame, self._seq = (frame, prof, turn), self._seq + 1
                self.lock.notify_all()
                moving = src and src.live and not paused
                now = time.perf_counter()
                if moving:                       # sabit aralık: küçük gecikmeler birikmesin
                    due = max(due + 1 / self.fps, now - 1 / self.fps)
                    gap = min(due - now, 1 / self.fps)
                else:
                    gap, due = 0.5 - (now - t0), now
                if gap > 0 and self._want is None and self._seek is None and not self._stop:
                    if moving:
                        self.lock.release()
                        time.sleep(gap)
                        self.lock.acquire()
                    else:
                        self._idle(gap)
        if src:
            src.close()

    def _idle(self, gap):
        """Kilit eldeyken bekler; bir ayar değişirse hemen uyanır."""
        mark = self._mark()
        end = time.perf_counter() + gap
        while (left := end - time.perf_counter()) > 0:
            self.lock.wait(left)
            if self._stop or self._want or self._seek is not None or self._mark() != mark:
                return

    def _mark(self):
        return (str(self.view), str(self.gauge), self.turn, self.bright, self.paused, self.profile)

    # ---- USB
    def _send(self):
        told = None
        while not self._stop:
            panel = None
            try:
                panel = self.finder()
                if panel is None:
                    if told != "none":
                        self.link.emit("none", "Ekran bulunamadı")
                        told = "none"
                else:
                    if told is None or told == "none":
                        self.link.emit("wait", "Ekrana bağlanılıyor")
                    panel.open()
                    self.last_error = ""
                    log.info("bağlandı %s %s %s", panel.key, panel.profile, panel.note)
                    self.report = [f"ekran {panel.key}", str(panel.profile), panel.note]
                    self.set(profile=panel.profile)
                    told = "ok"
                    self.link.emit("ok", f"{panel.profile.w}×{panel.profile.h}")
                    self._pump(panel)
            except PanelError as e:
                if str(e) != self.last_error:      # aynı hatayı 2 saniyede bir yazma
                    log.warning("ekran: %s", e)
                self.last_error = str(e)
                self.report = [f"ekran {panel.key}" if panel else "ekran yok",
                               f"hata: {e}", panel.note if panel else ""]
                told = "error"
                self.link.emit("denied" if isinstance(e, AccessDenied) else "error", str(e))
            except Exception as e:
                log.exception("beklenmeyen USB hatası")
                self.report = [f"beklenmeyen hata: {e!r}"]
                told = "error"
                self.link.emit("error", f"Beklenmeyen hata: {e}")
            finally:
                if panel:
                    try:
                        panel.close()
                    except Exception:
                        log.exception("kapatma")
            self._retry.wait(2)
            self._retry.clear()

    def _pump(self, panel):
        seen, since, count, busy = -1, time.perf_counter(), 0, 0.0
        logged = 0
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self._stop or self._seq != seen, 1)
                if self._stop:
                    return
                frame, seen, bright = self._frame, self._seq, self.bright
            if not frame or frame[1] != panel.profile:
                continue
            data = encode(frame[0], panel.profile, frame[2], bright)
            t = time.perf_counter()
            panel.send(data)
            now = time.perf_counter()
            busy, count, self.sent = busy + now - t, count + 1, self.sent + 1
            if now - since >= 2:
                self.rate.emit(count / (now - since))
                if logged < 3 or count / (now - since) < self.fps * 0.8 and logged < 20:
                    logged += 1
                    log.info("%.1f kare/sn (hedef %d), USB kare başına %.1f ms",
                             count / (now - since), self.fps, busy / count * 1000)
                since, count, busy = now, 0, 0.0
