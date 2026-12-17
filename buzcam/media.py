"""Video, GIF ve resim okuma."""
import logging
import math
import os

import av
import numpy as np
from PySide6.QtCore import QSize
from PySide6.QtGui import QImage, QImageReader

log = logging.getLogger("buzcam.media")
STILL = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".avif", ".jfif"}
VIDEO = {".mp4", ".mkv", ".webm", ".mov", ".avi", ".gif", ".wmv", ".flv", ".m4v", ".mpg",
         ".mpeg", ".ts", ".m2ts", ".mts", ".3gp", ".ogv", ".vob", ".apng", ".asf", ".divx"}
av.logging.set_level(av.logging.FATAL)


class MediaError(Exception):
    pass


def frame_image(frame, short, sar=1.0):
    """Kareyi kısa kenarı en fazla `short` olacak şekilde küçültüp QImage yapar."""
    w, h = frame.width, frame.height
    dw = w * sar
    k = min(1.0, short / min(dw, h))
    tw, th = max(2, round(dw * k)), max(2, round(h * k))
    arr = frame.reformat(tw, th, "bgra", interpolation="AREA" if k < 1 else "BILINEAR").to_ndarray()
    arr = np.ascontiguousarray(arr)
    img = QImage(arr.data, tw, th, arr.strides[0], QImage.Format_RGB32).copy()
    turn = int(getattr(frame, "rotation", 0) or 0) % 360
    if turn:
        from PySide6.QtGui import QTransform
        img = img.transformed(QTransform().rotate(-turn))
    return img


class Still:
    duration = 0.0
    live = False

    def __init__(self, path, short):
        r = QImageReader(path)
        r.setAutoTransform(True)
        size = r.size()
        if size.isValid() and min(size.width(), size.height()) > short:
            k = short / min(size.width(), size.height())
            r.setScaledSize(QSize(math.ceil(size.width() * k), math.ceil(size.height() * k)))
        self.img = r.read()
        if self.img.isNull():
            raise MediaError("Resim açılamadı")
        self.img = self.img.convertToFormat(QImage.Format_RGB32)
        self.pos = 0.0

    def at(self, t):
        return self.img, False

    def seek(self, t):
        pass

    def close(self):
        pass


class Video:
    live = True

    def __init__(self, path, short):
        self.path, self.short = path, short
        self._open()
        s = self.stream
        self.duration = 0.0
        if s.duration and s.time_base:
            self.duration = float(s.duration * s.time_base)
        elif self.box.duration:
            self.duration = self.box.duration / av.time_base
        self.cur = self.next = None
        self.cur_img = None
        self._pull()
        if self.next is None:
            self.close()
            raise MediaError("Videoda görüntü yok ya da dosya bozuk")

    def _open(self):
        try:
            self.box = av.open(self.path)
        except (av.FFmpegError, OSError) as e:
            log.warning("açılamadı %s: %s", self.path, e)
            raise MediaError("Dosya bozuk ya da video değil") from e
        if not self.box.streams.video:
            self.box.close()
            raise MediaError("Bu dosyada görüntü yok")
        self.stream = self.box.streams.video[0]
        self.stream.codec_context.thread_type = "AUTO"
        self.sar = float(self.stream.sample_aspect_ratio or 1) or 1.0
        self.t0 = float((self.stream.start_time or 0) * self.stream.time_base)
        self.frames = self.box.decode(self.stream)
        self.ended, self.pos, self.step = False, 0.0, 1 / 25

    def _pull(self):
        while True:
            try:
                f = next(self.frames)
            except StopIteration:
                f = None
            except av.FFmpegError as e:
                log.warning("bozuk kare atlandı: %s", e)
                self.bad = getattr(self, "bad", 0) + 1
                if self.bad < 50:
                    self.frames = self.box.decode(self.stream)
                    continue
                f = None
            break
        if f is None:
            self.next = None
            return
        t = f.time - self.t0 if f.time is not None else self.pos + self.step
        if self.next is not None and 0 < t - self.next[0] < 2:
            self.step = t - self.next[0]
        self.next = (t, f)

    def at(self, t):
        """t anındaki kare. (görüntü, bitti mi)"""
        fresh, n = False, 0
        while self.next is not None and (self.next[0] <= t + 1e-4 or self.cur is None):
            self.cur, fresh, n = self.next, True, n + 1
            self.pos = max(0.0, self.cur[0])
            self._pull()
            if n >= 120:  # bilgisayar yetişemiyor: takılmak yerine eldekini göster
                break
        if fresh:
            self.cur_img = frame_image(self.cur[1], self.short, self.sar)
        done = self.next is None and t >= self.pos + self.step
        return self.cur_img, done

    def seek(self, t):
        t = max(0.0, t)
        self.cur = self.next = None
        self.bad = 0
        try:
            self.box.seek(int((t + self.t0) / self.stream.time_base), stream=self.stream)
            self.frames = self.box.decode(self.stream)
        except av.FFmpegError:
            self.box.close()
            self._open()
        self._pull()
        while self.next is not None and self.next[0] + self.step < t:
            self._pull()

    def close(self):
        self.box.close()


def open_media(path, short):
    if not os.path.isfile(path):
        raise MediaError("Dosya yerinde yok (taşınmış ya da silinmiş)")
    if os.path.splitext(path)[1].lower() in STILL:
        try:
            return Still(path, short)
        except MediaError:
            pass
    return Video(path, short)


def thumbnail(path, side):
    m = open_media(path, side)
    try:
        if m.duration > 3:
            m.seek(min(m.duration * 0.2, 8))
        img, _ = m.at(m.duration * 0.2 if m.duration > 3 else 0)
        s = min(img.width(), img.height())
        return img.copy((img.width() - s) // 2, (img.height() - s) // 2, s, s), m.duration
    finally:
        m.close()
