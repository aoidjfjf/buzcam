"""Taşınabilir Windows paketini üretir (Linux, macOS ya da Windows'ta çalışır).

    pip install zstandard pefile ziglang && python build/pack.py
"""
import hashlib, io, json, pathlib, re, shutil, subprocess, sys, tarfile, urllib.request, zipfile
import pefile, zstandard
P=pathlib.Path(__file__).resolve().parent.parent
C=P/"build/cache"; R=C/"python"; W=C/"wheels"; O=P/"dist/Buzcam"; rt=O/"runtime"
CONDA="https://conda.anaconda.org/conda-forge/win-64/"
WHEELS=["PySide6_Essentials==6.12.1","shiboken6==6.12.1","av==19.1.0","numpy==2.5.5","psutil==7.2.2","hidapi==0.16.0","libusb-package==1.0.30.1","pyusb==1.3.1"]

def fetch():
    if not W.exists():
        for w in WHEELS:
            subprocess.check_call([sys.executable,"-m","pip","download","-q","--no-deps","--platform","win_amd64","--python-version","3.12","--only-binary=:all:","-d",str(W),w])
    if R.exists(): return
    raw=urllib.request.urlopen(CONDA+"repodata.json.zst").read()
    idx=json.load(io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(io.BytesIO(raw))))["packages.conda"]
    def newest(name,pre=""):
        return max((v["timestamp"],k) for k,v in idx.items() if v["name"]==name and v["version"].startswith(pre))[1]
    py=newest("python","3.12."); ver=idx[py]["version"]
    lib=[k for k,v in idx.items() if v["name"]=="libpython" and any(d.split()[:3]==["libpython",v["version"],v["build"]] for d in idx[py]["depends"])]
    for f in [py,*lib,*(newest(*a) for a in (("vc14_runtime",),("libffi","3.7."),("libexpat",),("libzlib",),("bzip2",),("liblzma",)))]:
        b=urllib.request.urlopen(CONDA+f).read()
        assert hashlib.sha256(b).hexdigest()==idx[f]["sha256"], f
        z=zipfile.ZipFile(io.BytesIO(b))
        for n in z.namelist():
            if n.startswith("pkg-"):
                tarfile.open(fileobj=zstandard.ZstdDecompressor().stream_reader(z.open(n)),mode="r|").extractall(R,filter="data")

fetch()
subprocess.check_call([sys.executable,"-m","ziglang","cc","-target","x86_64-windows-gnu","-O2","-s","-municode","-Wl,--subsystem,windows","launcher.c","app.rc","-o","Buzcam.exe"],cwd=P/"build")
shutil.rmtree(O,ignore_errors=True); rt.mkdir(parents=True)
for f in R.glob("*.dll"): shutil.copy(f,rt)
for f in (R/"Library/bin").glob("*.dll"): shutil.copy(f,rt)
shutil.copy(R/"pythonw.exe",rt/"BuzcamApp.exe"); shutil.copy(R/"LICENSE_PYTHON.txt",rt)
skip=shutil.ignore_patterns("test","tests","idlelib","tkinter","turtledemo","ensurepip","lib2to3","site-packages","__pycache__","*.pdb","_tkinter*","_test*","_sqlite3*","_ssl*","_hashlib*","sqlite3","venv","*.lib","*.exe")
shutil.copytree(R/"Lib",rt/"Lib",ignore=skip); shutil.copytree(R/"DLLs",rt/"DLLs",ignore=skip)
sp=rt/"Lib/site-packages"; sp.mkdir()
qt_keep={"Qt6Core.dll","Qt6Gui.dll","Qt6Widgets.dll","pyside6.abi3.dll"}
for w in W.glob("*.whl"):
    if "opencv" in w.name: continue
    z=zipfile.ZipFile(w)
    for n in z.namelist():
        if n.startswith("PySide6/"):
            r=n[8:]
            ok=r in qt_keep|{"__init__.py","_config.py","_git_pyside_version.py"} or re.fullmatch(r"Qt(Core|Gui|Widgets)\.pyd",r) or re.fullmatch(r"(msvcp|vcruntime|concrt).*\.dll",r) \
               or r=="plugins/platforms/qwindows.dll" or re.fullmatch(r"plugins/imageformats/q(jpeg|gif|webp|ico|tiff)\.dll",r) or r.startswith("support/")
            if not ok: continue
        if "/tests/" in n or n.endswith((".pyi",".lib",".a",".h",".pdb")) or "/__pyinstaller/" in n or "/include/" in n: continue
        z.extract(n,sp)
(rt/"python312._pth").write_text("Lib\nDLLs\nLib\\site-packages\n..\\app\n")
shutil.copytree(P/"buzcam",O/"app/buzcam",ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(P/"build/Buzcam.exe",O); shutil.copy(P/"LICENSE",O); shutil.copy(P/"UCUNCU_TARAF.md",O)
(O/"OKU BENI.txt").write_text("""BUZCAM

1. Bu klasörün tamamını kalıcı bir yere çıkar (örneğin Belgeler). Zip'in içinden çalıştırma.
2. TRCC açıksa kapat.
3. Buzcam.exe'ye çift tıkla, yönetici izni sorusuna Evet de.
   İzin, ekrana USB üzerinden komut gönderebilmek için gerekli.

Windows "kişisel bilgisayarınızı korudu" derse: program imzasız olduğu için soruyor.
Ek bilgi > Yine de çalıştır.

Kaldırmak için: Ayarlar'dan otomatik başlatmayı kapat, programdan çık, klasörü sil.
Ayarların durduğu yer: %APPDATA%\\Buzcam

İçindeki açık kaynak parçalar (Python, Qt/PySide6, PyAV/FFmpeg, NumPy, psutil, libusb,
hidapi, Barlow yazı tipi) kendi lisanslarıyla gelir; lisans metinleri runtime klasöründedir.
""","utf-8-sig")
# --- her DLL'nin aradığı her şey pakette ya da Windows'ta var mı?
SYS=set("""kernel32 user32 gdi32 advapi32 shell32 ole32 oleaut32 ws2_32 winmm version shlwapi bcrypt crypt32 secur32 rpcrt4 ntdll
setupapi cfgmgr32 hid imm32 uxtheme dwmapi d3d9 d3d11 d3d12 dxgi dwrite d2d1 comdlg32 netapi32 userenv wtsapi32 mpr authz pdh iphlpapi psapi powrprof
bcryptprimitives mfplat mf mfreadwrite strmiids avicap32 winspool.drv shcore api-ms ext-ms icuuc icuin icu opengl32 msvcrt ucrtbase ncrypt dbghelp comctl32 runtimeobject vfw32 dnsapi wldap32 propsys avrt mfuuid msimg32 normaliz dcomp synchronization""".split())
bad=set(); have_root={f.name.lower() for f in rt.glob("*.dll")}
for f in list(rt.rglob("*.dll"))+list(rt.rglob("*.pyd"))+[rt/"BuzcamApp.exe",O/"Buzcam.exe"]:
    pe=pefile.PE(str(f),fast_load=True); pe.parse_data_directories([1,13])
    near={x.name.lower() for x in f.parent.iterdir()}|have_root
    top=f.relative_to(rt).parts if rt in f.parents else ()
    if "site-packages" in top:
        pk=top[2]
        for d in (sp/pk, sp/(pk+".libs"), sp/"shiboken6"): 
            if d.is_dir(): near|={x.name.lower() for x in d.iterdir()}
    for attr in ("DIRECTORY_ENTRY_IMPORT","DIRECTORY_ENTRY_DELAY_IMPORT"):
        for e in getattr(pe,attr,[]):
            n=e.dll.decode().lower()
            if n in near or n.removesuffix(".dll") in SYS or n.startswith(("api-ms","ext-ms")): continue
            bad.add((str(f.relative_to(O)),n,attr[-12:]))
for b in sorted(bad): print("EKSIK",b)
print("Yukarıdaki EKSIK satırları yalnızca Windows'un kendi DLL'leri olmalı.")
shutil.copy(P/"app.ico",O)
nsis=C/"nsis"
if not nsis.exists():
    # makensis Linux için; başka sistemde PATH'teki makensis kullanılır
    base="https://conda.anaconda.org/conda-forge/"
    for sub,f in (("noarch","nsis-3.13-h4c425fd_0.conda"),("linux-64","nsis-3.13-hc6190d5_0.conda")):
        z=zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(f"{base}{sub}/{f}").read()))
        for n in z.namelist():
            if n.startswith("pkg-"): tarfile.open(fileobj=zstandard.ZstdDecompressor().stream_reader(z.open(n)),mode="r|").extractall(nsis/sub,filter="data")
ver=re.search(r'VERSION = "(.+)"',(P/"buzcam/__init__.py").read_text()).group(1)
mk=shutil.which("makensis") or next(str(x) for x in (nsis/"linux-64").rglob("makensis") if x.is_file())
share=next((x for x in (nsis/"noarch").rglob("Stubs") if x.is_dir()),None)
import os
subprocess.check_call([mk,"-V2","-INPUTCHARSET","UTF8",f"-DSURUM={ver}","kurulum.nsi"],cwd=P/"build",env={**os.environ,**({"NSISDIR":str(share.parent)} if share else {})})
shutil.make_archive(str(P/"dist/Buzcam-Windows"),"zip",P/"dist","Buzcam")
print(sum(f.stat().st_size for f in O.rglob("*") if f.is_file())/1e6,"MB")
