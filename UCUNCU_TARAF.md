# Üçüncü taraf bileşenler

| Bileşen | Lisans | Kaynak |
| --- | --- | --- |
| Python | PSF | https://www.python.org |
| Qt / PySide6 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git |
| PyAV | BSD-3-Clause | https://github.com/PyAV-Org/PyAV |
| FFmpeg (PyAV içinde, x264/x265 dahil) | GPL | https://github.com/PyAV-Org/pyav-ffmpeg |
| NumPy, psutil, PyUSB | BSD | https://pypi.org |
| libusb | LGPL-2.1 | https://github.com/libusb/libusb |
| hidapi | BSD / GPL-3.0 | https://github.com/trezor/cython-hidapi |
| Barlow yazı tipi | OFL-1.1 | https://github.com/jpt/barlow |

Ekranların USB protokolü, şu iki açık kaynak projenin çalışmasına dayanır:

- [Lexonight1/thermalright-trcc-linux](https://github.com/Lexonight1/thermalright-trcc-linux) (GPL-3.0): protokol bilgisi, ekran çözünürlük/dönüş tabloları, AMD ve HWiNFO okuma bilgisi.
- [rejeb/thermalright-lcd-control](https://github.com/rejeb/thermalright-lcd-control) (Apache-2.0): cihaz listesi.
