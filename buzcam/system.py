"""Windows'a özel ufak işler: otomatik başlatma, TRCC'yi bulma, sürükle-bırak."""
import ctypes
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

import psutil
from PySide6.QtCore import QAbstractNativeEventFilter

log = logging.getLogger("buzcam.system")
IS_WIN = sys.platform == "win32"
RIVALS = {"trcc.exe", "usblcd.exe", "usblcdnew.exe"}
TASK = "Buzcam"
NOWIN = 0x08000000


def exe():
    """Program klasöründeki Buzcam.exe"""
    return Path(sys.executable).resolve().parent.parent / "Buzcam.exe"


def rivals():
    out = []
    for p in psutil.process_iter(["name"]):
        if (p.info["name"] or "").lower() in RIVALS:
            out.append(p)
    return out


def close_rivals():
    ps = rivals()
    for p in ps:
        try:
            p.terminate()
        except psutil.Error as e:
            log.warning("kapatılamadı %s: %s", p, e)
    psutil.wait_procs(ps, 3)
    return not rivals()


def _sch(*a):
    return subprocess.run(["schtasks", *a], capture_output=True, creationflags=NOWIN)


def autostart_on():
    return IS_WIN and _sch("/query", "/tn", TASK).returncode == 0


def task_xml(path, user):
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <Triggers><LogonTrigger><Enabled>true</Enabled><UserId>{escape(user)}</UserId></LogonTrigger></Triggers>
  <Principals><Principal id="A"><UserId>{escape(user)}</UserId><LogonType>InteractiveToken</LogonType>
    <RunLevel>HighestAvailable</RunLevel></Principal></Principals>
  <Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit><Priority>5</Priority></Settings>
  <Actions Context="A"><Exec><Command>{escape(str(path))}</Command><Arguments>--tepsi</Arguments>
    <WorkingDirectory>{escape(str(Path(path).parent))}</WorkingDirectory></Exec></Actions>
</Task>"""


def repair_autostart():
    """Program başka klasöre taşındıysa açılış görevi yeni yeri göstersin."""
    r = _sch("/query", "/tn", TASK, "/xml")
    if r.returncode == 0 and str(exe()).lower().encode("ascii", "ignore") not in \
            r.stdout.replace(b"\0", b"").lower():
        log.info("açılış görevi güncelleniyor: %s", exe())
        set_autostart(True)


def set_autostart(on):
    if not IS_WIN:
        return False
    if not on:
        return _sch("/delete", "/tn", TASK, "/f").returncode == 0
    user = os.environ.get("USERDOMAIN", "") + "\\" + os.environ.get("USERNAME", "")
    fd, name = tempfile.mkstemp(suffix=".xml")
    os.close(fd)
    try:
        Path(name).write_text(task_xml(exe(), user), "utf-16")
        r = _sch("/create", "/tn", TASK, "/xml", name, "/f")
        if r.returncode:
            log.warning("otomatik başlatma: %s", r.stderr.decode(errors="replace"))
        return r.returncode == 0
    finally:
        os.unlink(name)


class DropFilter(QAbstractNativeEventFilter):
    """Yönetici olarak çalışan pencereye Gezgin'den dosya bırakabilmek için."""

    def __init__(self, hwnd, on_files):
        super().__init__()
        self.hwnd, self.on_files = int(hwnd), on_files
        self.sh, u = ctypes.WinDLL("shell32"), ctypes.WinDLL("user32")
        self.sh.DragAcceptFiles.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.sh.DragQueryFileW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_wchar_p, ctypes.c_uint]
        self.sh.DragFinish.argtypes = [ctypes.c_void_p]
        u.ChangeWindowMessageFilterEx.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
        for msg in (0x233, 0x4A, 0x49):
            u.ChangeWindowMessageFilterEx(self.hwnd, msg, 1, None)
        self.sh.DragAcceptFiles(self.hwnd, 1)

    def nativeEventFilter(self, kind, message):
        if kind == b"windows_generic_MSG":
            from ctypes import wintypes
            m = wintypes.MSG.from_address(int(message))
            if m.message == 0x233 and m.hWnd == self.hwnd:
                drop, files = m.wParam, []
                for i in range(self.sh.DragQueryFileW(drop, 0xFFFFFFFF, None, 0)):
                    n = self.sh.DragQueryFileW(drop, i, None, 0) + 1
                    buf = ctypes.create_unicode_buffer(n)
                    self.sh.DragQueryFileW(drop, i, buf, n)
                    files.append(buf.value)
                self.sh.DragFinish(drop)
                self.on_files(files)
                return True, 0
        return False, 0
