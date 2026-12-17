import os, struct, time, glob
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import numpy as np, pytest
from PySide6.QtGui import QImage, QColor, QGuiApplication
from PySide6.QtWidgets import QApplication
from buzcam import panels as P, winusb, media, render, sensors, store
app = QApplication.instance() or QApplication([])
import tempfile, av
M = tempfile.mkdtemp() + "/"

def make(name, codec, w, h, fps, secs, pix="yuv420p"):
    with av.open(M + name, "w") as box:
        st = box.add_stream(codec, rate=fps); st.width, st.height, st.pix_fmt = w, h, pix
        for i in range(fps * secs):
            a = np.zeros((h, w, 3), np.uint8); a[:, : (i * 7) % w] = (232, 147, 90)
            for pk in st.encode(av.VideoFrame.from_ndarray(a, "rgb24").reformat(format=pix)): box.mux(pk)
        for pk in st.encode(): box.mux(pk)

make("yatay 60.mp4", "libx264", 640, 360, 60, 2); make("dikey ğş.mov", "libx264", 360, 640, 30, 2)
make("vp9.webm", "libvpx-vp9", 640, 360, 24, 2); make("kare.gif", "gif", 320, 320, 20, 2, "rgb8"); make("eski.avi", "mpeg4", 640, 360, 25, 2)
_i = QImage(1600, 900, QImage.Format_RGB32); _i.fill(QColor("teal")); _i.save(M + "resim.png")
open(M + "Bozuk.mp4", "wb").write(os.urandom(5000))

def test_scsi_chunks_and_cdb():
    c = P.scsi_chunks(204800, 102400)
    assert [x[2] for x in c] == [65536, 65536, 65536, 8192]
    assert P.cdb(c[1][0], 65536).hex() == "f5010101" + "00"*8 + "00000100"
    assert len(P.scsi_chunks(153600, 76800)) == 3

class FakePort:
    def __init__(s, code): s.code, s.log = code, []
    def read(s, cdb, n): s.log.append(("r", cdb, n)); return bytes([s.code]).ljust(n, b"\0")
    def write(s, cdb, d): s.log.append(("w", cdb, len(d)))
    def close(s): s.log.append("close")

def test_scsi_handshake(monkeypatch):
    port = FakePort(100)
    monkeypatch.setattr(winusb, "find_disk", lambda v, p: "x"); monkeypatch.setattr(winusb, "ScsiPort", lambda p: port)
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    p = P.ScsiPanel(0x402, 0x3922); p.open()
    assert p.profile == P.Profile(320, 320, big=True)
    assert port.log[0][1][:4] == b"\xf5\0\0\0" and port.log[1][1][:4] == b"\xf5\x01\0\0"
    img = QImage(320, 320, QImage.Format_RGB32); img.fill(QColor("red"))
    p.send(render.encode(img, p.profile, 0, 100)); assert len(port.log) == 6

class FakeLink:
    __name__ = 'sahte'
    def __init__(s, reply): s.reply, s.w = reply, []
    def __call__(s, v, p): return s
    def write(s, d, ms=0): s.w.append(bytes(d))
    def read(s, n, ms=0): return s.reply
    def close(s): pass

def opened(cls, reply, monkeypatch):
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    p = cls(1, 2); link = FakeLink(reply); p.links = (link,); p.open(); link.w.clear(); return p, link

def test_bulk(monkeypatch):
    r = bytearray(1024); r[:4] = P.BulkPanel.MAGIC; r[24] = 32
    p, l = opened(P.BulkPanel, bytes(r), monkeypatch)
    assert (p.profile.w, p.profile.h, p.profile.jpeg, p.profile.big) == (320, 320, False, True)
    p.send(bytes(204800)); assert sum(map(len, l.w)) == 204864 and l.w[0][:8].hex() == "1234567803000000"
    r[24] = 64
    p, l = opened(P.BulkPanel, bytes(r), monkeypatch); assert p.profile.jpeg and p.profile.w == 1600 and p.profile.base == 180

def test_f5(monkeypatch):
    p, l = opened(P.F5Panel, bytes([0x65]) + bytes(20), monkeypatch)
    p.send(bytes(204800)); assert len(l.w[0]) == 204816 and l.w[0][:16].hex() == "f5010100bcffb6c80000000000200300"

def test_hid(monkeypatch):
    r = bytearray(512); r[:4] = P.HidPanel.MAGIC; r[5] = 58; r[12] = 1
    p, l = opened(P.HidPanel, bytes(r), monkeypatch)
    img = QImage(*p.profile.canvas(0), QImage.Format_RGB32)
    p.send(render.encode(img, p.profile, 0, 100))
    assert all(len(x) == 512 for x in l.w) and l.w[0][:20].hex() == "dadbdcdd02000100f00040010200000000580200"

def test_silent_panel_errors(monkeypatch):
    with pytest.raises(P.PanelError): opened(P.HidPanel, b"", monkeypatch)

def px(img, prof, turn=0, b=100): return np.frombuffer(render.encode(img, prof, turn, b), ">u2" if prof.big else "<u2")
def test_colours_and_rotation():
    prof = P.Profile(320, 320, big=True)
    img = QImage(320, 320, QImage.Format_RGB32); img.fill(QColor(0, 0, 0)); 
    for x in range(40):
        for y in range(40): img.setPixelColor(x, y, QColor(255, 0, 0))
    a = px(img, prof).reshape(320, 320); assert a[5, 5] == 0xF800 and a[5, 300] == 0
    a = px(img, prof, 90).reshape(320, 320); assert a[300, 5] == 0xF800   # saat yönünün tersine
    assert px(img, prof, 0, 50).max() in range(0x7000, 0x8801)
    d = QImage(320, 240, QImage.Format_RGB32); assert len(render.encode(d, P.make_profile(50, 50), 0, 100)) == 153600

def test_ids():
    assert winusb.path_to_instance(r"\\?\USBSTOR#Disk&Ven_USBLCD&Prod_USB#7&1&0#{53f56307-b6bf-11d0-94f2-00a0c91efb8b}") == r"USBSTOR\Disk&Ven_USBLCD&Prod_USB\7&1&0"
    assert winusb.parse_ids(r"USB\VID_0402&PID_3922\1") == (0x402, 0x3922)
    import ctypes; assert ctypes.sizeof(winusb.SPTD) == 56 and winusb.SPTD.DataBuffer.offset == 24 and winusb.SPTD.Cdb.offset == 36

@pytest.mark.parametrize("f", [f for f in sorted(glob.glob(M + "*")) if "Bozuk" not in f])
def test_media(f):
    m = media.open_media(f, 320); img, _ = m.at(0); assert min(img.width(), img.height()) in range(300, 322) or img.width() >= 300
    if m.live:
        t, n, seen = 0, 0, set()
        while True:
            img, done = m.at(t); seen.add(round(m.pos, 3)); t += 1/30; n += 1
            if done: break
            assert n < 400
        assert abs(t - m.duration) < 0.25, (t, m.duration)
        assert len(seen) > 20
        m.seek(0); m.at(0); assert m.pos < 0.05
        m.seek(m.duration / 2); m.at(m.duration / 2); assert abs(m.pos - m.duration / 2) < 0.1
    m.close(); media.thumbnail(f, 260)

def test_broken():
    for f in ("Bozuk.mp4", "yok.mp4"):
        with pytest.raises(media.MediaError): media.open_media(M + f, 320)

def test_hwinfo():
    h = struct.pack("<4sIIqIIIIII", b"HWiS", 2, 0, 0, 44, 8, 0, 44, 316, 2)
    def el(t, name, v): return struct.pack("<III128s128s16sdddd", t, 0, 0, name, name, b"C", v, 0, 0, 0)
    assert len(el(1, b"x", 1)) == 316
    assert sensors.parse_hwinfo(h + el(1, b"GPU", 40) + el(1, b"CPU (Tctl/Tdie)", 61.5)) == 61.5

def test_store(tmp_path):
    s = store.Store(tmp_path); s["items"] = [{"path": "ğ.mp4"}]; s["gauge"]["dim"] = 5; s.save()
    s = store.Store(tmp_path); assert s["items"][0]["path"] == "ğ.mp4" and s["gauge"]["dim"] == 5 and s["gauge"]["style"] == "off"
    (tmp_path / "ayarlar.json").write_text("{bozuk"); assert store.Store(tmp_path)["fps"] == 30

def test_half_frame_recovery(monkeypatch):
    """Yarım karede kalmış ekran: eksik baytlar gelene kadar susar."""
    class Stuck(FakeLink):
        need = 100_000; out = b""
        def write(s, d, ms=0):
            d = bytes(d)
            if s.need > 0: s.need -= len(d); return
            if d[:4] == P.BulkPanel.MAGIC and len(d) == 64: s.out = s.reply
        def read(s, n, ms=0): r, s.out = s.out, b""; return r
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    r = bytearray(64); r[:4] = P.BulkPanel.MAGIC; r[24] = 32
    p = P.BulkPanel(1, 2); p.links = (Stuck(bytes(r)),); p.open(); assert p.profile.w == 320
