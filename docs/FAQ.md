# FAQ

**Is there a video size or length limit?**
No. VelaCut streams through FFmpeg and does not load whole videos into memory. The only limit is disk space.

**What is the lowest and highest export quality?**
480p up to 4320p (8K). For portrait canvases the number refers to the short side (1080p = 1080 x 1920).

**Which Windows versions work?**
Windows 8, 8.1, 10 and 11 (Windows 7 usually works too). Windows 8 needs Python 3.8 - setup tells you where to get it.

**Why does setup download things?**
FFmpeg (the video engine, about 80 MB) is downloaded once into the `bin` folder (or `%APPDATA%\VelaCut\bin`).
You can also place `ffmpeg.exe` and `ffprobe.exe` there yourself.

**The download failed / I am offline.**
Download an FFmpeg "essentials" build from https://www.gyan.dev/ffmpeg/builds/ and copy `ffmpeg.exe` and `ffprobe.exe`
from its `bin` folder into VelaCut's `bin` folder. Restart VelaCut.

**Playback shows no effects.**
By design, live playback is for timing so it never stutters. Paused frames show effects immediately and **Ctrl+R**
renders a full preview with effects, titles and music.

**Export is slow.**
Tick *GPU encoder* and choose *Fast encode*. 4K/8K and H.265 are heavy; use 1080p H.264 for speed.
Check *Quality* too: *Maximum* is much slower than *High*.

**"GPU encoder failed - retrying on CPU".**
Normal on PCs without a supported GPU or with old drivers. The export continues on the CPU.

**My video has no sound after export.**
Check the clip is not muted (right panel) and that its volume is above zero. Clips without audio stay silent.

**A project says files are missing.**
Media is referenced, not copied. Put the files back where they were (or re-import them) and reopen the project.

**Where are logs and crash recovery files?**
`%APPDATA%\VelaCut` (Tools menu > Open data & log folder). Send `velacut.log` when reporting a problem.

**Can I use the exported videos commercially?**
Yes, your videos are yours. FFmpeg's license applies to the FFmpeg program itself (see THIRD_PARTY.md); H.264/H.265
patent licensing is the responsibility of the distributor of codecs, not of people making videos.

**Does VelaCut upload anything?**
No. Everything runs on your PC. The only network access is the one-time FFmpeg download.
