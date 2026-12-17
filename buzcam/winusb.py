"""Windows tarafı: takılı USB aygıtlarını bulma ve SCSI komutu gönderme.

Ekranın bazı modelleri kendini USB disk gibi tanıtır. Komutlar YALNIZCA üst
aygıtı tam olarak istenen VID/PID olan diske gönderilir; başka diske dokunulmaz.
"""
import ctypes
import re
import subprocess
import sys
from ctypes import wintypes as w

IS_WIN = sys.platform == "win32"
_ID = re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.I)


class PanelError(Exception):
    pass


class AccessDenied(PanelError):
    pass


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16),
                ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


_DISK = GUID(0x53F56307, 0xB6BF, 0x11D0,
             (ctypes.c_ubyte * 8)(0x94, 0xF2, 0x00, 0xA0, 0xC9, 0x1E, 0xFB, 0x8B))


class SPTD(ctypes.Structure):
    _fields_ = [("Length", ctypes.c_uint16), ("ScsiStatus", ctypes.c_uint8),
                ("PathId", ctypes.c_uint8), ("TargetId", ctypes.c_uint8),
                ("Lun", ctypes.c_uint8), ("CdbLength", ctypes.c_uint8),
                ("SenseInfoLength", ctypes.c_uint8), ("DataIn", ctypes.c_uint8),
                ("DataTransferLength", ctypes.c_uint32), ("TimeOutValue", ctypes.c_uint32),
                ("DataBuffer", ctypes.c_void_p), ("SenseInfoOffset", ctypes.c_uint32),
                ("Cdb", ctypes.c_uint8 * 16)]


class SPTDSense(ctypes.Structure):
    _fields_ = [("s", SPTD), ("sense", ctypes.c_uint8 * 32)]


def parse_ids(instance_id):
    m = _ID.search(instance_id)
    return (int(m[1], 16), int(m[2], 16)) if m else None


def path_to_instance(path):
    r"""\\?\USBSTOR#Disk&..#seri#{guid}  ->  USBSTOR\Disk&..\seri"""
    body = path[4:] if path.startswith("\\\\?\\") else path
    return re.sub(r"#\{[^}]*\}$", "", body).replace("#", "\\")


def _split(buf):
    return [s for s in "".join(buf).split("\0") if s]


def _cfg():
    return ctypes.WinDLL("cfgmgr32")


def usb_devices():
    """Şu an takılı USB aygıtlarının (vid, pid) listesi."""
    if not IS_WIN:
        return []
    cfg, n, flags = _cfg(), w.ULONG(), 0x1 | 0x100  # enumerator + takılı olanlar
    if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), "USB", flags) or not n.value:
        return []
    buf = (ctypes.c_wchar * n.value)()
    if cfg.CM_Get_Device_ID_ListW("USB", buf, n, flags):
        return []
    out = []
    for i in _split(buf):
        ids = parse_ids(i)
        if ids and ids not in out:
            out.append(ids)
    return out


def restart_device(vid, pid):
    """Aygıtı Windows'ta kapatıp açar (kabloyu söküp takmaya yakın). Yönetici ister."""
    cfg, n = _cfg(), w.ULONG()
    if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), "USB", 0x101) or not n.value:
        raise PanelError("USB listesi okunamadı.")
    buf = (ctypes.c_wchar * n.value)()
    cfg.CM_Get_Device_ID_ListW("USB", buf, n, 0x101)
    for i in _split(buf):
        if parse_ids(i) == (vid, pid):
            r = subprocess.run(["pnputil", "/restart-device", i], capture_output=True,
                               creationflags=0x08000000, timeout=30)
            if r.returncode:
                raise PanelError(f"Aygıt yeniden başlatılamadı (kod {r.returncode}).")
            return
    raise PanelError("Aygıt listede yok.")


def find_disk(vid, pid):
    """Üst aygıtı tam olarak vid:pid olan diskin yolu, yoksa None."""
    if not IS_WIN:
        return None
    cfg, n = _cfg(), w.ULONG()
    if cfg.CM_Get_Device_Interface_List_SizeW(ctypes.byref(n), ctypes.byref(_DISK), None, 0):
        return None
    buf = (ctypes.c_wchar * max(1, n.value))()
    if cfg.CM_Get_Device_Interface_ListW(ctypes.byref(_DISK), None, buf, n, 0):
        return None
    for path in _split(buf):
        node = w.DWORD()
        if cfg.CM_Locate_DevNodeW(ctypes.byref(node), path_to_instance(path), 0):
            continue
        parent, name = w.DWORD(), ctypes.create_unicode_buffer(512)
        if cfg.CM_Get_Parent(ctypes.byref(parent), node, 0):
            continue
        if cfg.CM_Get_Device_IDW(parent, name, 512, 0):
            continue
        if parse_ids(name.value) == (vid, pid):
            return path
    return None


class ScsiPort:
    """Bir diske 16 baytlık komut + veri gönderir."""

    GONE = {55, 433, 1167, 1617}

    def __init__(self, path):
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = ctypes.c_void_p
        k.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p,
                                  w.DWORD, w.DWORD, ctypes.c_void_p]
        k.DeviceIoControl.argtypes = [ctypes.c_void_p, w.DWORD, ctypes.c_void_p, w.DWORD,
                                      ctypes.c_void_p, w.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        k.CloseHandle.argtypes = [ctypes.c_void_p]
        self.k, self.h, self.quiet, self.bufs = k, None, None, {}
        bad = ctypes.c_void_p(-1).value
        h = k.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
        if h in (None, bad):
            e = ctypes.get_last_error()
            if e == 5:
                raise AccessDenied("Windows ekrana erişim izni vermedi. Buzcam'i yönetici olarak aç.")
            raise PanelError(f"Ekran açılamadı (Windows hatası {e}).")
        self.h = h
        # Windows saniyede bir "disk takılı mı" diye sorup ekranı kırpıştırabiliyor; kapat.
        q = k.CreateFileW(path, 0, 3, None, 3, 0, None)
        if q not in (None, bad):
            one, ret = ctypes.c_ubyte(1), w.DWORD()
            k.DeviceIoControl(q, 0x2D0944, ctypes.byref(one), 1, None, 0, ctypes.byref(ret), None)
            self.quiet = q

    def _io(self, cdb, size, data_in, seconds):
        block, data = self.bufs.setdefault(size, (SPTDSense(), (ctypes.c_uint8 * size)()))
        s = block.s
        s.Length = ctypes.sizeof(SPTD)
        s.ScsiStatus = 0
        s.CdbLength, s.SenseInfoLength = 16, 32
        s.DataIn = 1 if data_in else 0
        s.DataTransferLength, s.TimeOutValue = size, seconds
        s.DataBuffer = ctypes.addressof(data)
        s.SenseInfoOffset = SPTDSense.sense.offset
        ctypes.memmove(s.Cdb, cdb, 16)
        ret = w.DWORD()
        ok = self.k.DeviceIoControl(self.h, 0x4D014, ctypes.byref(block), ctypes.sizeof(block),
                                    ctypes.byref(block), ctypes.sizeof(block),
                                    ctypes.byref(ret), None)
        return bool(ok), (0 if ok else ctypes.get_last_error()), s.ScsiStatus, data

    def read(self, cdb, size):
        _, data = self.bufs.setdefault(size, (SPTDSense(), (ctypes.c_uint8 * size)()))
        ctypes.memset(data, 0, size)
        ok, err, status, data = self._io(cdb, size, True, 10)
        # Ekran kimlik sorusunu "zaman aşımı" (121) ile ama cevabı doldurarak yanıtlıyor.
        if not ok and err != 121:
            raise PanelError(f"Ekran kimliğini söylemedi (Windows hatası {err}).")
        return bytes(data)

    def write(self, cdb, payload):
        size = len(payload)
        _, data = self.bufs.setdefault(size, (SPTDSense(), (ctypes.c_uint8 * size)()))
        ctypes.memmove(data, payload, size)
        ok, err, status, _ = self._io(cdb, size, False, 5)
        if not ok or status:
            why = "ekran çıkarıldı" if err in self.GONE else f"Windows hatası {err}, durum {status}"
            raise PanelError(f"Görüntü gönderilemedi ({why}).")

    def close(self):
        for h in (self.quiet, self.h):
            if h:
                self.k.CloseHandle(h)
        self.quiet = self.h = None
