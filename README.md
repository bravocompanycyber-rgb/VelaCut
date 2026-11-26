# VelaCut - *Cut at the speed of thought*

A fast, modern video editor for Windows 8, 8.1, 10 and 11. Drop in clips, trim, split, add titles, music and
color looks, then export anywhere from **480p to 8K**. No file-size limit, no watermark, no account.

Under the hood VelaCut uses **FFmpeg** (the engine behind most professional video software), so it reads
virtually every format and never loads a whole video into memory - a 50 GB file edits like a 5 MB one.

## Install (2 minutes)

1. Install **Python** once:
   - Windows 10 / 11: https://www.python.org/downloads/ (3.9 or newer, tick *Add Python to PATH*)
   - Windows 8 / 8.1: **Python 3.8.10** (the last version that runs on Windows 8)
2. Double-click **`setup_windows.bat`**. It installs the UI component (PyQt5) and downloads FFmpeg automatically.
3. Double-click **`VelaCut.bat`** to start. (Setup also runs automatically if something is missing.)

Prefer a single `.exe` with no Python on the target PC? Run **`build_exe.bat`** once on any Windows PC.
Output: `dist\VelaCut\VelaCut.exe` (build with Python 3.8 if the exe must run on Windows 8).

Offline PC? Put `ffmpeg.exe` and `ffprobe.exe` into the `bin\` folder and install PyQt5 from a wheel.

## Features

| Area | What you get |
|---|---|
| **Timeline** | Multi-track: video/photos, titles, music. Drag to reorder, drag edges to trim, split, duplicate, ripple-delete, zoom, unlimited undo/redo |
| **Media** | Drag & drop import of videos, photos, audio (MP4, MOV, MKV, AVI, WMV, WebM, MXF, GIF, PNG, JPG, MP3, WAV, FLAC...) with thumbnails |
| **Color** | Brightness, contrast, saturation, gamma, hue, black & white, sepia, invert, vignette |
| **Look** | Blur, sharpen, denoise, zoom, mirror, flip, rotate 90/180/270, crop-to-fill |
| **One-click looks** | Cinematic, Vivid, Vintage, B&W, Warm, Cool, Dreamy, Crisp, Slow-mo, Timelapse, Fades |
| **Speed & audio** | 0.1x-8x speed with pitch-correct audio, volume, mute, fade in/out, background music with volume and placement, loudness normalization |
| **Titles** | Big title, lower third, subtitle, impact - size, position, color, box, timing |
| **Canvas** | 16:9, 9:16 (Shorts/Reels/TikTok), 1:1, 4:5, 4:3, 21:9; 24-60 fps; mixed footage auto-fits |
| **Export** | 480p, 720p, 1080p, 1440p, 2160p 4K, 4320p 8K - H.264, H.265, VP9 WebM, ProRes, GIF, MP3, WAV - 4 quality levels |
| **Speed** | Automatic GPU encoding (NVIDIA NVENC, Intel QuickSync, AMD AMF) with automatic CPU fallback if a GPU encoder fails |
| **Safety** | Autosave + crash recovery, errors are caught and logged instead of closing the app, export can be cancelled safely |
| **Preview** | Instant frame preview with effects while you edit; one-click full preview render (Ctrl+R) with effects, titles and music |

## Keyboard shortcuts

`Space` play/pause - `S` split - `Del` delete - `Ctrl+D` duplicate - `T` add title - `M` add music - `Ctrl+Z / Ctrl+Y` undo/redo -
`Left / Right` step one frame (`Shift` = 1 s) - `Home / End` - `+ / -` or `Ctrl+Wheel` zoom - `Ctrl+I` import -
`Ctrl+R` render preview - `Ctrl+E` export - `Ctrl+S` save - `F1` help. Double-click any slider to reset it.

## Replacing the logo
Overwrite `assets/logo.png` (512x512) and `assets/logo.ico`. `python tools/make_logo.py` regenerates the defaults.

## Project layout
```
run.py              launcher (installs UI parts, catches crashes)
vela/engine.py      project model + FFmpeg engine (no UI code)
vela/app.py         main window     vela/timeline.py  timeline widget     vela/theme.py  colors + icons
vela/deps.py        FFmpeg finder/downloader
tools/selftest.py   headless engine test (exports every format)
docs/               HOWTO.md, FAQ.md
```

## Honest notes (v1.0)
- Live playback while editing shows **timing**, not effects (so it stays smooth on any PC). Effects and titles
  show on the paused frame instantly, and **Ctrl+R** renders an exact preview in seconds.
- v1.0 has one video track plus titles and music. Picture-in-picture layers, cross-dissolve transitions,
  keyframes and subtitle import are planned.
- Windows 8 needs Python 3.8 and (automatically) an FFmpeg 4.4 build; both are handled by setup.
- Built and engine-tested on Linux with real FFmpeg exports of every format; please report anything odd you find
  on Windows (logs live in `%APPDATA%\VelaCut\velacut.log`).

Designed & engineered by Claude (Anthropic). FFmpeg is licensed separately - see THIRD_PARTY.md.
