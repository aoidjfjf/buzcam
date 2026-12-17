"""CPU / GPU değerleri. Olmayan değer None döner, asla 0 uydurulmaz."""
import ctypes
import logging
import struct
import sys
import threading
import time

import psutil

log = logging.getLogger("buzcam.sensor")
NAMES = {"cpu_temp": ("CPU", "°"), "cpu_use": ("CPU", "%"), "gpu_temp": ("GPU", "°"),
         "gpu_use": ("GPU", "%"), "gpu_power": ("GPU", "W"), "ram": ("RAM", "%")}
LONG = {"cpu_temp": "CPU sıcaklığı", "cpu_use": "CPU kullanımı", "gpu_temp": "GPU sıcaklığı",
        "gpu_use": "GPU kullanımı", "gpu_power": "GPU gücü", "ram": "RAM kullanımı"}
FULL = {"cpu_temp": 95, "gpu_temp": 95, "gpu_power": 350}


class _Adapter(ctypes.Structure):
    _fields_ = [("iSize", ctypes.c_int), ("index", ctypes.c_int), ("udid", ctypes.c_char * 256),
                ("bus", ctypes.c_int), ("dev", ctypes.c_int), ("fn", ctypes.c_int),
                ("vendor", ctypes.c_int), ("name", ctypes.c_char * 256),
                ("display", ctypes.c_char * 256), ("present", ctypes.c_int), ("exist", ctypes.c_int),
                ("drv", ctypes.c_char * 256), ("drvx", ctypes.c_char * 256),
                ("pnp", ctypes.c_char * 256), ("osidx", ctypes.c_int)]


class _Log(ctypes.Structure):
    _fields_ = [("size", ctypes.c_int), ("s", (ctypes.c_int * 2) * 256)]


class AmdGpu:
    """AMD sürücüsünün kendi kütüphanesinden okur; ek program istemez."""

    def __init__(self):
        d = ctypes.CDLL("atiadlxx.dll")
        self.keep = []

        def alloc(n):
            b = ctypes.create_string_buffer(max(1, n))
            self.keep.append(b)
            return ctypes.addressof(b)
        self.cb = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_int)(alloc)
        self.ctx, self.d = ctypes.c_void_p(), d
        if d.ADL2_Main_Control_Create(self.cb, 1, ctypes.byref(self.ctx)):
            raise OSError("ADL açılamadı")
        n = ctypes.c_int()
        d.ADL2_Adapter_NumberOfAdapters_Get(self.ctx, ctypes.byref(n))
        arr = (_Adapter * max(1, n.value))()
        d.ADL2_Adapter_AdapterInfo_Get(self.ctx, arr, ctypes.sizeof(arr))
        seen, best = set(), None
        for a in arr[:n.value]:
            if a.bus in seen or not a.present:
                continue
            seen.add(a.bus)
            name = a.name.decode(errors="replace")
            log.info("GPU: %s (bus %d)", name, a.bus)
            # Ryzen'in içindeki grafik birimi değil, asıl kart
            score = ("RX" in name) * 2 + ("XT" in name)
            if self._query(a.index) and (best is None or score > best[0]):
                best = (score, a.index, name)
        if not best:
            raise OSError("ADL sensör vermedi")
        self.index, self.name = best[1], best[2]

    def _query(self, index):
        out = _Log()
        if self.d.ADL2_New_QueryPMLogData_Get(self.ctx, index, ctypes.byref(out)):
            return {}
        return {i: v[1] for i, v in enumerate(out.s) if v[0]}

    def read(self):
        v = self._query(self.index)
        pick = lambda *ids: next((float(v[i]) for i in ids if i in v), None)
        return {"gpu_temp": pick(8, 28, 27), "gpu_use": pick(19), "gpu_power": pick(73, 23)}


def parse_hwinfo(buf):
    """HWiNFO paylaşımlı belleğinden CPU sıcaklığı."""
    if len(buf) < 44 or buf[:4] not in (b"HWiS", b"SiWH"):
        return None
    off, size, count = struct.unpack_from("<III", buf, 32)
    found = {}
    for i in range(count):
        p = off + i * size
        if p + 292 > len(buf):
            break
        if struct.unpack_from("<I", buf, p)[0] != 1:
            continue
        label = buf[p + 12:p + 140].split(b"\0")[0].decode("latin1")
        found.setdefault(label, struct.unpack_from("<d", buf, p + 284)[0])
    for want in ("CPU (Tctl/Tdie)", "CPU Package", "CPU Die (average)", "CPU"):
        if found.get(want):
            return found[want]
    return None


def hwinfo_cpu_temp():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenFileMappingW.restype = k.MapViewOfFile.restype = ctypes.c_void_p
    k.MapViewOfFile.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                ctypes.c_uint32, ctypes.c_size_t]
    k.UnmapViewOfFile.argtypes = k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenFileMappingW(4, False, "Global\\HWiNFO_SENS_SM2")
    if not h:
        return None
    try:
        p = k.MapViewOfFile(h, 4, 0, 0, 0)
        if not p:
            return None
        try:
            off, size, count = struct.unpack_from("<III", ctypes.string_at(p, 44), 32)
            total = off + size * count
            return parse_hwinfo(ctypes.string_at(p, total)) if 44 < total < 8 << 20 else None
        finally:
            k.UnmapViewOfFile(p)
    finally:
        k.CloseHandle(h)


class Sensors(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="sensors")
        self.values = dict.fromkeys(NAMES)
        self.gpu_name = ""
        self.stop = threading.Event()

    def run(self):
        gpu = None
        if sys.platform == "win32":
            try:
                gpu = AmdGpu()
                self.gpu_name = gpu.name
            except Exception as e:
                log.info("AMD sensörü yok: %s", e)
        psutil.cpu_percent()
        while not self.stop.wait(1):
            v = dict.fromkeys(NAMES)
            v["cpu_use"], v["ram"] = psutil.cpu_percent(), psutil.virtual_memory().percent
            try:
                if gpu:
                    v.update(gpu.read())
                if sys.platform == "win32":
                    v["cpu_temp"] = hwinfo_cpu_temp()
            except Exception:
                log.exception("sensör okunamadı")
            self.values = v
