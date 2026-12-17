"""Thermalright ekranlarının USB dilleri.

Aynı soğutucu adı farklı USB kartlarıyla satılıyor, o yüzden hangisi takılıysa
onu VID:PID'den tanıyıp doğru dili konuşuyoruz.
"""
import importlib.util
import logging
import struct
import time
from dataclasses import dataclass
from pathlib import Path

from . import winusb
from .winusb import PanelError

log = logging.getLogger("buzcam.panel")


@dataclass(frozen=True)
class Profile:
    w: int
    h: int
    jpeg: bool = False
    big: bool = False      # RGB565 bayt sırası
    base: int = 0          # cama göre sabit dönüş (saat yönü)
    ccw: bool = True       # kullanıcı dönüşü eksiye mi sayılıyor

    def canvas(self, turn):
        return (self.w, self.h) if turn % 180 == 0 else (self.h, self.w)

    def angle(self, turn):
        return (self.base + (-turn if self.ccw else turn)) % 360


_SIZE = {36: (240, 240), 37: (240, 240), 49: (320, 240), 50: (320, 240), 51: (320, 240),
         52: (320, 240), 53: (320, 240), 54: (360, 360), 58: (320, 240), 60: (320, 176),
         64: (640, 480), 72: (480, 480), 100: (320, 320), 101: (320, 320), 102: (320, 320),
         114: (1600, 720), 128: (1280, 480), 129: (480, 480), 192: (1920, 462),
         224: (854, 480)}
_PM = {5: 50, 7: 64, 9: 224, 10: 224, 11: 224, 12: 224, 13: 224, 14: 64, 16: 224, 17: 224,
       18: 224, 20: 224, 32: 100, 63: 114, 64: 114, 65: 192, 66: 192, 68: 192, 69: 192}
_PM_SIZE = {10: (960, 540), 12: (800, 480), 13: (960, 320), 16: (960, 540), 17: (960, 320),
            18: (960, 320), 68: (1280, 480), 69: (1920, 440)}
# (en, boy): (dönüş, özel SUB'lar, o SUB'larda dönüş) — JPEG ekranlar
_JPEG_TURN = {(1600, 720): (180, {3}, 0), (1280, 480): (0, {2}, 90),
              (960, 320): (180, {0, 1, 2, 3, 4}, 0), (960, 540): (0, {5, 7}, 180),
              (1920, 462): (180, {2, 3, 4}, 0), (1920, 440): (180, {2, 3, 4}, 0)}


def make_profile(code, pm=0, sub=0, jpeg=None, big=None):
    size = _PM_SIZE.get(pm) if code in (192, 224) else None
    if size is None:
        size = _SIZE.get(code)
    if size is None:
        log.warning("bilinmeyen ekran kodu %s (pm=%s sub=%s), 320x320 varsayılıyor", code, pm, sub)
        size, code = (320, 320), 100
    if jpeg is None:
        jpeg = code in (54, 114, 128, 192, 224) and not (code == 54 and sub == 4)
    if big is None:
        big = code in (49, 100, 101, 102)
    if jpeg:
        base, subs, alt = _JPEG_TURN.get(size, (0, (), 0))
        base = alt if sub in subs else base
    else:
        base = 0 if size[0] == size[1] else 90
    return Profile(*size, jpeg=jpeg, big=big, base=base,
                   ccw=not (jpeg and size in ((854, 480), (800, 480))))


class Panel:
    min_gap = 1 / 30

    def __init__(self, vid, pid):
        self.vid, self.pid, self.profile, self.note = vid, pid, None, ""

    @property
    def key(self):
        return f"{self.vid:04X}:{self.pid:04X}"


# ---------------------------------------------------------------- USB disk tipi
def cdb(cmd, size):
    return struct.pack("<I8xI", cmd, size)


def scsi_chunks(total, pixels):
    step = 0xE100 if pixels <= 76800 else 0x10000
    return [(0x101F5 | (i << 24), off, min(step, total - off))
            for i, off in enumerate(range(0, total, step))]


class ScsiPanel(Panel):
    POLL = 0xE100

    def open(self):
        path = winusb.find_disk(self.vid, self.pid)
        if not path:
            raise PanelError("Ekran USB'de görünüyor ama Windows diski hazırlamadı, bekleniyor.")
        self.port = winusb.ScsiPort(path)
        for _ in range(5):
            reply = self.port.read(cdb(0xF5, self.POLL), self.POLL)
            if reply[4:8] != b"\xa1\xa2\xa3\xa4":
                break
            time.sleep(3)  # ekran hâlâ açılıyor
        self.note = "cevap " + reply[:8].hex(" ")
        code = reply[0] or 100
        time.sleep(1.0)  # kimlik sorusundan sonra Windows USB hattını sıfırlıyor
        self.port.write(cdb(0x1F5, self.POLL), bytes(self.POLL))
        time.sleep(0.1)
        self.profile = make_profile(code, code, big=True if code == 51 else None)

    def send(self, data):
        p = self.profile
        for cmd, off, size in scsi_chunks(len(data), p.w * p.h):
            self.port.write(cdb(cmd, size), data[off:off + size])

    def close(self):
        if getattr(self, "port", None):
            self.port.close()
            self.port = None


# ------------------------------------------------------------- libusb / HID hattı
class UsbLink:
    def __init__(self, vid, pid):
        import usb.core
        import usb.util
        backend = None
        if winusb.IS_WIN:
            import usb.backend.libusb1 as lu
            spec = importlib.util.find_spec("libusb_package")
            dll = Path(spec.origin).with_name("libusb-1.0.dll")
            backend = lu.get_backend(find_library=lambda _: str(dll))
            if backend is None:
                raise PanelError(f"USB kütüphanesi yüklenemedi: {dll}")
        self.util = usb.util
        try:
            dev = usb.core.find(idVendor=vid, idProduct=pid, backend=backend)
            if dev is None:
                raise PanelError("Ekran bulundu ama USB sürücüsü üzerinden açılamıyor.")
            try:
                cfg = dev.get_active_configuration()
            except usb.core.USBError:
                dev.set_configuration()
                cfg = dev.get_active_configuration()
            eps = None
            for intf in cfg:
                outs = [e for e in intf if not e.bEndpointAddress & 0x80]
                ins = [e for e in intf if e.bEndpointAddress & 0x80]
                if outs and ins:
                    eps = intf.bInterfaceNumber, outs[0], ins[0]
                    break
            if not eps:
                raise PanelError("Ekranın veri kanalı bulunamadı.")
            usb.util.claim_interface(dev, eps[0])
        except (usb.core.USBError, NotImplementedError, usb.core.NoBackendError) as e:
            if getattr(e, "errno", None) == 13:
                raise PanelError("Ekranı şu an başka bir program kullanıyor. TRCC açıksa kapat.") from e
            raise PanelError(f"USB bağlantısı açılamadı: {e}. TRCC açıksa kapat.") from e
        self.err, self.dev, (self.intf, self.out, self.inp) = usb.core.USBError, dev, eps

    def write(self, data, ms=2000):
        try:
            n = self.out.write(data, ms)
        except self.err as e:
            raise PanelError(f"Görüntü gönderilemedi: {e}") from e
        if n < len(data):
            raise PanelError("Görüntü yarım gitti.")

    def read(self, size, ms=1000):
        try:
            return bytes(self.inp.read(size, ms))
        except self.err:
            return b""

    def reset(self):
        """Uçları ve aygıtı USB düzeyinde sıfırlar."""
        for ep in (self.out, self.inp):
            try:
                self.dev.clear_halt(ep.bEndpointAddress)
            except Exception as e:
                log.info("clear_halt: %s", e)
        try:
            self.dev.reset()
        except Exception as e:
            log.info("reset: %s", e)

    def close(self):
        try:
            self.util.release_interface(self.dev, self.intf)
        except Exception:
            pass
        self.util.dispose_resources(self.dev)


class HidLink:
    def __init__(self, vid, pid):
        import hid
        self.dev = hid.device()
        try:
            self.dev.open(vid, pid)
        except OSError as e:
            raise PanelError("Ekran başka bir program tarafından kullanılıyor olabilir. "
                             "TRCC açıksa kapat.") from e

    def write(self, data, ms=0):
        if self.dev.write(b"\0" + bytes(data)) < len(data):
            raise PanelError("Görüntü gönderilemedi.")

    def read(self, size, ms=1000):
        try:
            return bytes(self.dev.read(size, ms) or b"")
        except OSError:
            return b""

    def close(self):
        self.dev.close()


class LinkPanel(Panel):
    links = (UsbLink,)
    link = None

    def open(self):
        last = None
        for kind in self.links:
            try:
                self.link = kind(self.vid, self.pid)
                self.hello()
                return
            except PanelError as e:
                log.debug("%s %s: %s", self.key, kind.__name__, e)
                last = e
                self.close()
        raise last

    def ask(self, packet, size, good, tries=3):
        if not self.link:
            raise PanelError("Ekrana bağlantı yok.")
        reply = b""
        for _ in range(tries):
            self.link.write(packet)
            time.sleep(0.2)
            reply = self.link.read(size, 1500)
            if good(reply):
                break
            time.sleep(0.5)
        self.note = f"cevap {len(reply)} bayt: " + reply[:40].hex(" ")
        if not good(reply):
            raise PanelError("Ekran cevap vermedi. TRCC açıksa kapat, değilse USB kablosunu çıkarıp tak.")
        return reply

    def close(self):
        if self.link:
            self.link.close()
            self.link = None


class BulkPanel(LinkPanel):
    """87AD:70DB"""
    MAGIC = b"\x12\x34\x56\x78"

    def hello(self):
        req = bytearray(64)
        req[0:4], req[56] = self.MAGIC, 1
        r = self.wake(bytes(req))
        pm, sub = r[24], r[36]
        code = {(1, 48): 114, (1, 49): 192}.get((pm, sub)) or _PM.get(pm) or (50 if pm == 50 else 72)
        p = make_profile(code, pm, sub, jpeg=pm not in (32, 50), big=pm in (32, 50))
        if pm == 6:  # bu modelde cam ters takılı
            p = Profile(p.w, p.h, p.jpeg, p.big, 180, p.ccw)
        self.profile = p

    def wake(self, req):
        """Kimlik sorusu. Önceki program kareyi yarıda bıraktıysa ekran onun devamını
        bekler ve susar; sırayla daha sert yollarla uyandırılır."""
        good = lambda r: len(r) >= 41 and r[:4] == self.MAGIC and r[24]
        steps = (("sor", lambda: None), ("yarım kareyi tamamla", self.finish_frame),
                 ("usb sıfırla", self.usb_reset), ("aygıtı yeniden başlat", self.restart_device))
        for name, step in steps:
            try:
                step()
                r = self.ask(req, 1024, good, tries=2)
                log.info("ekran cevap verdi (%s)", name)
                return r
            except PanelError as e:
                log.info("uyandırma '%s' olmadı: %s", name, e)
        raise PanelError("Ekran cevap vermiyor. Bilgisayarı tamamen kapatıp 10 saniye sonra aç.")

    def finish_frame(self):
        # En büyük ham kare + başlık; ekran eksik kalan kadarını yutar, sıfırları önemsemez.
        for _ in range(13):
            self.link.write(bytes(16384), 1000)
        self.link.write(b"", 500)
        time.sleep(0.3)
        while self.link.read(1024, 100):
            pass

    def reopen(self):
        for _ in range(20):
            time.sleep(0.5)
            try:
                self.link = self.links[0](self.vid, self.pid)
                return
            except PanelError as e:
                last = e
        raise last

    def usb_reset(self):
        if self.link:
            self.link.reset()
        self.close()
        self.reopen()

    def restart_device(self):
        self.close()
        winusb.restart_device(self.vid, self.pid)
        self.reopen()

    def packet(self, data):
        p, head = self.profile, bytearray(64)
        head[0:4] = self.MAGIC
        struct.pack_into("<III", head, 4, 2 if p.jpeg else 3, p.w, p.h)
        struct.pack_into("<II", head, 56, 2, len(data))
        return bytes(head) + data

    def send(self, data):
        pkt = self.packet(data)
        for off in range(0, len(pkt), 16384):
            self.link.write(pkt[off:off + 16384], 5000)
        if len(pkt) % 512 == 0:
            self.link.write(b"")


class F5Panel(LinkPanel):
    """0416:5406, 0418:5303, 0418:5304"""
    TAIL = b"\x01\x00\xbc\xff\xb6\xc8"

    def hello(self):
        req = b"\xf5\x00" + self.TAIL + bytes(4) + struct.pack("<I", 1024) + bytes(1024)
        r = self.ask(req, 1024, lambda r: len(r) >= 14 and r[0] in (0x36, 0x65, 0x66))
        self.size = 153600 if r[0] == 0x36 else 204800
        self.profile = make_profile(r[0] - 1)

    def packet(self, data):
        return (b"\xf5\x01" + self.TAIL + bytes(4) + struct.pack("<I", self.size)
                + data[:self.size].ljust(self.size, b"\0"))

    def send(self, data):
        self.link.write(self.packet(data), 3000)
        if not self.link.read(16, 500):
            raise PanelError("Ekran görüntüyü onaylamadı.")


class HidPanel(LinkPanel):
    """0416:5302"""
    links = (HidLink, UsbLink)
    MAGIC = b"\xda\xdb\xdc\xdd"

    def hello(self):
        req = (self.MAGIC + bytes(8) + b"\x01").ljust(512, b"\0")
        r = self.ask(req, 512, lambda r: len(r) >= 6 and r[:4] == self.MAGIC and r[5])
        pm, sub = r[5], r[4]
        code = {(1, 48): 114, (1, 49): 192}.get((pm, sub)) or _PM.get(pm, pm)
        self.profile = make_profile(code, pm, sub)

    def packet(self, data):
        p = self.profile
        mode, w, h = (0, p.w, p.h) if p.jpeg else (1, 240, 320)
        raw = self.MAGIC + struct.pack("<HHHHII", 2, mode, w, h, 2, len(data)) + data
        return raw.ljust(-(-len(raw) // 512) * 512, b"\0")

    def send(self, data):
        pkt = memoryview(self.packet(data))
        for off in range(0, len(pkt), 512):
            self.link.write(pkt[off:off + 512], 1000)


KNOWN = {(0x0402, 0x3922): ScsiPanel, (0x87CD, 0x70DB): ScsiPanel, (0x87AD, 0x70DB): BulkPanel,
         (0x0416, 0x5406): F5Panel, (0x0418, 0x5303): F5Panel, (0x0418, 0x5304): F5Panel,
         (0x0416, 0x5302): HidPanel}


def detect():
    """Takılı ve tanıdığımız ilk ekran; yoksa None."""
    for ids in winusb.usb_devices():
        if ids in KNOWN:
            return KNOWN[ids](*ids)
    return None
