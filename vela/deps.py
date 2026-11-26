# -*- coding: utf-8 -*-
"""Locates, runs and (if needed) downloads FFmpeg. No third-party imports."""
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
RES_DIR = getattr(sys, "_MEIPASS", APP_DIR)  # bundled assets/docs when frozen

_base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
DATA_DIR = os.path.join(_base, "VelaCut")
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except OSError:
    DATA_DIR = tempfile.gettempdir()
BIN_DIRS = [os.path.join(APP_DIR, "bin"), os.path.join(DATA_DIR, "bin")]

IS_WIN = os.name == "nt"
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW


class MissingDependency(Exception):
    pass


def _win_major():
    try:
        return sys.getwindowsversion().major
    except Exception:
        return 10


def ffmpeg_urls():
    """Download sources, best first. Old Windows (7/8/8.1) gets the 4.4 line."""
    modern = [
        "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    ]
    legacy = [
        "https://github.com/GyanD/codexffmpeg/releases/download/4.4.1/ffmpeg-4.4.1-essentials_build.zip",
    ]
    return legacy + modern if _win_major() < 10 else modern + legacy


def _find(name):
    exe = name + (".exe" if IS_WIN else "")
    for d in BIN_DIRS:
        p = os.path.join(d, exe)
        if os.path.isfile(p):
            return p
    return shutil.which(name)


def ffmpeg():
    p = _find("ffmpeg")
    if not p:
        raise MissingDependency("FFmpeg was not found.")
    return p


def ffprobe():
    p = _find("ffprobe")
    if not p:
        raise MissingDependency("FFprobe was not found.")
    return p


def have_ffmpeg():
    return bool(_find("ffmpeg") and _find("ffprobe"))


def popen(cmd, **kw):
    kw.setdefault("creationflags", NO_WINDOW)
    return subprocess.Popen(cmd, **kw)


def run(cmd, timeout=120, cwd=None):
    try:
        return subprocess.run(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
            cwd=cwd, creationflags=NO_WINDOW, universal_newlines=True,
            encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "timeout")
    except OSError as e:
        return subprocess.CompletedProcess(cmd, 127, "", str(e))


def download_ffmpeg(progress=None):
    """Download + unpack ffmpeg/ffprobe into the first writable bin dir.
    progress(fraction, text) is optional. Returns (ok, message)."""
    target = None
    for d in BIN_DIRS:
        try:
            os.makedirs(d, exist_ok=True)
            t = os.path.join(d, ".w")
            open(t, "w").close()
            os.remove(t)
            target = d
            break
        except OSError:
            continue
    if not target:
        return False, "No writable folder for FFmpeg."
    last = "no sources tried"
    for url in ffmpeg_urls():
        tmp = os.path.join(tempfile.gettempdir(), "velacut_ffmpeg.zip")
        try:
            if progress:
                progress(0.0, "Downloading FFmpeg from " + url.split("/")[2])
            req = urllib.request.Request(url, headers={"User-Agent": "VelaCut/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r, open(tmp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                got = 0
                while True:
                    chunk = r.read(1 << 18)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    if progress and total:
                        progress(min(0.9, got / total * 0.9), "Downloading FFmpeg...")
            if progress:
                progress(0.92, "Unpacking...")
            found = 0
            with zipfile.ZipFile(tmp) as z:
                for n in z.namelist():
                    base = os.path.basename(n).lower()
                    if base in ("ffmpeg.exe", "ffprobe.exe"):
                        with z.open(n) as src, open(os.path.join(target, base), "wb") as dst:
                            shutil.copyfileobj(src, dst)
                        found += 1
            os.remove(tmp)
            if found >= 2:
                if progress:
                    progress(1.0, "FFmpeg ready.")
                return True, "FFmpeg installed to " + target
            last = "archive did not contain ffmpeg/ffprobe"
        except Exception as e:  # network, zip, disk ... try next source
            last = str(e)
    return False, "Could not download FFmpeg (%s). Place ffmpeg.exe and ffprobe.exe in %s" % (last, BIN_DIRS[0])


if __name__ == "__main__":
    ok, msg = download_ffmpeg(lambda f, t: print("%3d%% %s" % (f * 100, t)))
    print(msg)
    sys.exit(0 if ok else 1)
