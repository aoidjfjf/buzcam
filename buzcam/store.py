"""Ayarlar ve kütüphane. Bozuk dosya programı açılmaz hale getirmesin."""
import json
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger("buzcam.store")


def home():
    base = os.environ.get("APPDATA") if sys.platform == "win32" else os.environ.get("XDG_CONFIG_HOME")
    d = Path(base or Path.home() / ".config") / "Buzcam"
    (d / "thumbs").mkdir(parents=True, exist_ok=True)
    return d


DEFAULTS = {"items": [], "current": None, "playlist": False, "turn": 0, "bright": 100, "fps": 30,
            "gauge": {"style": "off", "dim": 35, "color": "#E8935A", "a": "cpu_temp", "b": "gpu_temp"},
            "tray_told": False}


class Store:
    def __init__(self, folder=None):
        self.dir = Path(folder) if folder else home()
        (self.dir / "thumbs").mkdir(parents=True, exist_ok=True)
        self.file = self.dir / "ayarlar.json"
        self.data = json.loads(json.dumps(DEFAULTS))
        try:
            got = json.loads(self.file.read_text("utf-8"))
            for k, v in got.items():
                if k in DEFAULTS and (DEFAULTS[k] is None or type(v) is type(DEFAULTS[k])):
                    self.data[k] = {**DEFAULTS[k], **v} if isinstance(v, dict) else v
            self.data["items"] = [i for i in self.data["items"] if isinstance(i, dict) and i.get("path")]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError) as e:
            log.warning("ayarlar okunamadı, sıfırdan: %s", e)

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.file)
        except OSError as e:
            log.warning("ayarlar yazılamadı: %s", e)
