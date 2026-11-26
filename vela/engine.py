# -*- coding: utf-8 -*-
"""VelaCut engine: project model, FFmpeg graph builder, export, preview.
Pure Python (no Qt) so it can be tested headless. Python 3.8 compatible."""
import copy
import json
import os
import re
import shutil
import tempfile
import threading
import uuid

from . import deps

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
AUDIO_EXT = {".mp3", ".wav", ".aac", ".m4a", ".flac", ".ogg", ".opus", ".wma", ".aif", ".aiff"}
MEDIA_FILTER = ("Media (*.mp4 *.mov *.mkv *.avi *.wmv *.flv *.webm *.m4v *.mpg *.mpeg *.ts *.mts *.m2ts "
                "*.3gp *.mxf *.ogv *.vob *.gif *.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff "
                "*.mp3 *.wav *.aac *.m4a *.flac *.ogg *.opus *.wma *.aif *.aiff);;All files (*)")

CANVASES = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5), "4:3": (4, 3), "21:9": (21, 9)}
PRESETS = [("480p", 480), ("720p HD", 720), ("1080p Full HD", 1080), ("1440p 2K", 1440),
           ("2160p 4K", 2160), ("4320p 8K", 4320)]
FORMATS = [("MP4 - H.264 (compatible)", "mp4-h264"), ("MP4 - H.265 / HEVC (small)", "mp4-h265"),
           ("WebM - VP9", "webm-vp9"), ("MOV - ProRes (editing master)", "mov-prores"),
           ("GIF - animated", "gif"), ("MP3 - audio only", "mp3"), ("WAV - audio only", "wav")]
EXT = {"mp4-h264": ".mp4", "mp4-h265": ".mp4", "webm-vp9": ".webm", "mov-prores": ".mov",
       "gif": ".gif", "mp3": ".mp3", "wav": ".wav"}
QUALITIES = [("Draft", "draft"), ("Good", "good"), ("High", "high"), ("Maximum", "max")]

DEFAULT_FX = {
    "brightness": 0.0, "contrast": 1.0, "saturation": 1.0, "gamma": 1.0, "hue": 0.0,
    "blur": 0.0, "sharpen": 0.0, "zoom": 1.0, "speed": 1.0, "volume": 1.0,
    "fade_in": 0.0, "fade_out": 0.0, "rotate": 0,
    "grayscale": False, "sepia": False, "negative": False, "vignette": False,
    "mirror": False, "flip": False, "denoise": False, "mute": False, "fill": False,
}


class EngineError(Exception):
    pass


# ------------------------------------------------------------------ helpers
def num(x):
    s = ("%.4f" % float(x)).rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def even(v):
    v = int(round(v))
    return max(2, v - (v % 2))


def fmt_time(t, ms=False):
    t = max(0.0, float(t))
    h, rem = divmod(int(t), 3600)
    m, s = divmod(rem, 60)
    base = "%02d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)
    return base + (".%02d" % int((t - int(t)) * 100) if ms else "")


def out_size(canvas, short):
    a, b = CANVASES.get(canvas, (16, 9))
    if a >= b:
        h = short
        w = h * a / float(b)
    else:
        w = short
        h = w * b / float(a)
    return even(w), even(h)


def find_font():
    cands = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/System/Library/Fonts/Supplemental/Arial.ttf"]
    for c in cands:
        if os.path.isfile(c):
            return c
    return None


# ------------------------------------------------------------------ probing
_probe_cache = {}


def probe(path):
    """Return dict(kind, duration, width, height, fps, has_audio). Raises EngineError."""
    key = (path, os.path.getmtime(path) if os.path.exists(path) else 0)
    if key in _probe_cache:
        return _probe_cache[key]
    if not os.path.isfile(path):
        raise EngineError("File not found: " + path)
    r = deps.run([deps.ffprobe(), "-v", "error", "-print_format", "json",
                  "-show_format", "-show_streams", path], timeout=90)
    try:
        data = json.loads(r.stdout or "{}")
    except ValueError:
        data = {}
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"
              and not (s.get("disposition") or {}).get("attached_pic")), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not v and not a:
        raise EngineError("Unsupported or damaged file: " + os.path.basename(path))
    try:
        dur = float((data.get("format") or {}).get("duration") or (v or a).get("duration") or 0)
    except (TypeError, ValueError):
        dur = 0.0
    ext = os.path.splitext(path)[1].lower()
    if not v:
        kind = "audio"
    elif ext in IMAGE_EXT or dur <= 0.05 or (v.get("nb_frames") in ("1", 1) and not a):
        kind = "image"
    else:
        kind = "video"
    fps = 30.0
    try:
        n, d = (v or {}).get("r_frame_rate", "30/1").split("/")
        if float(d):
            fps = float(n) / float(d)
    except (ValueError, AttributeError):
        pass
    info = {"kind": kind, "duration": dur if kind != "image" else 5.0,
            "width": int((v or {}).get("width") or 0), "height": int((v or {}).get("height") or 0),
            "fps": fps if 1 <= fps <= 240 else 30.0, "has_audio": bool(a)}
    _probe_cache[key] = info
    return info


# ------------------------------------------------------------------ project model
def new_project():
    return {"version": 1, "canvas": "16:9", "fps": 30, "clips": [], "texts": [], "audio": []}


def new_clip(path, info):
    kind = info["kind"]
    return {"id": uuid.uuid4().hex[:8], "path": path, "kind": kind, "in": 0.0,
            "out": float(info["duration"]), "media_dur": float(info["duration"]),
            "has_audio": bool(info["has_audio"]), "fx": dict(DEFAULT_FX)}


def new_audio(path, info, start=0.0):
    return {"id": uuid.uuid4().hex[:8], "path": path, "start": float(start), "in": 0.0,
            "out": float(info["duration"]), "volume": 1.0, "name": os.path.basename(path)}


def new_text(start=0.0, dur=3.0, text="Your title"):
    return {"id": uuid.uuid4().hex[:8], "text": text, "start": float(start), "end": float(start + dur),
            "size": 7.0, "color": "#ffffff", "x": 50.0, "y": 85.0, "box": True}


def fx_of(c):
    f = dict(DEFAULT_FX)
    f.update(c.get("fx") or {})
    f["speed"] = min(8.0, max(0.1, float(f["speed"])))
    return f


def clip_duration(c):
    sp = 1.0 if c["kind"] == "image" else fx_of(c)["speed"]
    return max(0.05, (float(c["out"]) - float(c["in"])) / sp)


def layout(p):
    """[(start, duration, clip)] on the main track."""
    t, res = 0.0, []
    for c in p["clips"]:
        d = clip_duration(c)
        res.append((t, d, c))
        t += d
    return res


def total_duration(p):
    return sum(clip_duration(c) for c in p["clips"])


def _fps(v):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return 30.0
    return v if 1.0 <= v <= 240.0 else 30.0


def _lst(x):
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []


def sanitize(p):
    """Repair a loaded/edited project so bad values can never reach FFmpeg."""
    if p.get("canvas") not in CANVASES:
        p["canvas"] = "16:9"
    p["fps"] = int(round(_fps(p.get("fps"))))
    good = []
    for c in _lst(p.get("clips")):
        try:
            c["path"] = str(c["path"])
            c["kind"] = c["kind"] if c.get("kind") in ("video", "image") else "video"
            c["in"] = max(0.0, float(c.get("in", 0.0)))
            c["out"] = float(c["out"])
            if c["out"] < c["in"] + 0.05:
                c["out"] = c["in"] + 0.05
            c.setdefault("id", uuid.uuid4().hex[:8])
            c["media_dur"] = float(c.get("media_dur", c["out"]))
            c["has_audio"] = bool(c.get("has_audio", False))
            fx = dict(DEFAULT_FX)
            fx.update(c.get("fx") or {})
            c["fx"] = fx
            good.append(c)
        except (KeyError, TypeError, ValueError):
            continue
    p["clips"] = good
    texts = []
    for t in _lst(p.get("texts")):
        try:
            t["start"], t["end"] = float(t["start"]), float(t["end"])
            t["text"] = str(t.get("text", ""))
            if t["end"] <= t["start"]:
                t["end"] = t["start"] + 0.2
            texts.append(t)
        except (KeyError, TypeError, ValueError):
            continue
    p["texts"] = texts
    aud = []
    for a in _lst(p.get("audio")):
        try:
            a["path"], a["start"] = str(a["path"]), max(0.0, float(a.get("start", 0)))
            a["in"], a["out"] = max(0.0, float(a.get("in", 0))), float(a["out"])
            a["out"] = max(a["out"], a["in"] + 0.05)
            a["name"] = a.get("name") or os.path.basename(a["path"])
            a["volume"] = float(a.get("volume", 1.0))
            aud.append(a)
        except (KeyError, TypeError, ValueError):
            continue
    p["audio"] = aud
    return p


def load_project(path):
    with open(path, "r", encoding="utf-8") as f:
        p = json.load(f)
    if not isinstance(p, dict):
        raise EngineError("Not a VelaCut project file.")
    base = new_project()
    base.update({k: p[k] for k in base if k in p})
    return sanitize(base)


def save_project(p, path):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f, indent=1)
    os.replace(tmp, path)


def missing_files(p):
    paths = [c["path"] for c in p["clips"]] + [a["path"] for a in p["audio"]]
    return sorted(set(x for x in paths if not os.path.isfile(x)))


# ------------------------------------------------------------------ filter graph
def video_chain(c, W, H, fps, d, still=False):
    """Filter chain (list of strings) for one clip. still=True omits timing filters."""
    fx = fx_of(c)
    f = []
    sp = 1.0 if c["kind"] == "image" else fx["speed"]
    if not still:
        f.append("setpts=(PTS-STARTPTS)/%s" % num(sp))
        f.append("fps=%s" % num(fps))
        if c["kind"] != "image":
            f.append("tpad=stop_mode=clone:stop_duration=1")
            f.append("trim=duration=%s" % num(d))
            f.append("setpts=PTS-STARTPTS")
    rot = int(fx["rotate"]) % 360
    if rot == 90:
        f.append("transpose=1")
    elif rot == 180:
        f.append("hflip,vflip")
    elif rot == 270:
        f.append("transpose=2")
    if fx["mirror"]:
        f.append("hflip")
    if fx["flip"]:
        f.append("vflip")
    if fx["denoise"]:
        f.append("hqdn3d=4:3:6:4.5")
    if fx["fill"]:
        f.append("scale=%d:%d:force_original_aspect_ratio=increase:flags=bicubic,crop=%d:%d" % (W, H, W, H))
    else:
        f.append("scale=%d:%d:force_original_aspect_ratio=decrease:flags=bicubic" % (W, H))
        f.append("pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black" % (W, H))
    z = min(4.0, max(1.0, float(fx["zoom"])))
    if z > 1.001:
        f.append("scale=%d:%d,crop=%d:%d" % (even(W * z), even(H * z), W, H))
    f.append("setsar=1")
    eq = []
    if abs(fx["brightness"]) > 1e-4:
        eq.append("brightness=%s" % num(fx["brightness"]))
    if abs(fx["contrast"] - 1) > 1e-4:
        eq.append("contrast=%s" % num(fx["contrast"]))
    if abs(fx["saturation"] - 1) > 1e-4:
        eq.append("saturation=%s" % num(fx["saturation"]))
    if abs(fx["gamma"] - 1) > 1e-4:
        eq.append("gamma=%s" % num(min(10, max(0.1, fx["gamma"]))))
    if eq:
        f.append("eq=" + ":".join(eq))
    if abs(fx["hue"]) > 1e-4:
        f.append("hue=h=%s" % num(fx["hue"]))
    if fx["grayscale"]:
        f.append("hue=s=0")
    if fx["sepia"]:
        f.append("colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131")
    if fx["negative"]:
        f.append("negate")
    if fx["blur"] > 0.01:
        f.append("gblur=sigma=%s" % num(fx["blur"]))
    if fx["sharpen"] > 0.01:
        f.append("unsharp=5:5:%s:5:5:0" % num(fx["sharpen"]))
    if fx["vignette"]:
        f.append("vignette=PI/4")
    if not still:
        fi = min(float(fx["fade_in"]), d)
        fo = min(float(fx["fade_out"]), d)
        if fi > 0.01:
            f.append("fade=t=in:st=0:d=%s" % num(fi))
        if fo > 0.01:
            f.append("fade=t=out:st=%s:d=%s" % (num(max(0, d - fo)), num(fo)))
    f.append("format=yuv420p")
    return f


def atempo_chain(sp):
    out = []
    while sp > 2.0:
        out.append("atempo=2.0")
        sp /= 2.0
    while sp < 0.5:
        out.append("atempo=0.5")
        sp *= 2.0
    if abs(sp - 1.0) > 1e-3:
        out.append("atempo=%s" % num(sp))
    return out


AFMT = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def audio_chain(c, d, has_audio):
    fx = fx_of(c)
    if c["kind"] == "video" and has_audio and not fx["mute"]:
        f = ["asetpts=PTS-STARTPTS"] + atempo_chain(fx["speed"])
        if abs(fx["volume"] - 1) > 1e-3:
            f.append("volume=%s" % num(fx["volume"]))
        f += [AFMT, "apad", "atrim=duration=%s" % num(d), "asetpts=PTS-STARTPTS"]
        fi, fo = min(float(fx["fade_in"]), d), min(float(fx["fade_out"]), d)
        if fi > 0.01:
            f.append("afade=t=in:st=0:d=%s" % num(fi))
        if fo > 0.01:
            f.append("afade=t=out:st=%s:d=%s" % (num(max(0, d - fo)), num(fo)))
        return True, f
    return False, ["atrim=duration=%s" % num(d), "asetpts=PTS-STARTPTS"]


def text_filters(texts, H, workdir, font_name, active_at=None):
    """drawtext filters; text lives in files inside workdir (relative names => no escaping issues)."""
    out = []
    for i, t in enumerate(texts):
        if not t.get("text", "").strip():
            continue
        if active_at is not None and not (t["start"] <= active_at <= t["end"]):
            continue
        fn = "t%d.txt" % i
        with open(os.path.join(workdir, fn), "w", encoding="utf-8") as fh:
            fh.write(t["text"])
        col = "0x" + (t.get("color", "#ffffff").lstrip("#") or "ffffff")[:6]
        size = max(8, int(H * float(t.get("size", 7)) / 100.0))
        p = ["textfile=%s" % fn, "fontsize=%d" % size, "fontcolor=%s" % col,
             "x=(w-text_w)*%s" % num(float(t.get("x", 50)) / 100.0),
             "y=(h-text_h)*%s" % num(float(t.get("y", 85)) / 100.0)]
        if font_name:
            p.insert(0, "fontfile=%s" % font_name)
        if t.get("box", True):
            p += ["box=1", "boxcolor=black@0.45", "boxborderw=%d" % max(4, size // 4)]
        if active_at is None:
            p.append("enable='between(t,%s,%s)'" % (num(t["start"]), num(t["end"])))
        out.append("drawtext=" + ":".join(p))
    return out


_caps = {}


def _cap(key, fn):
    if key not in _caps:
        try:
            _caps[key] = fn()
        except Exception:
            _caps[key] = False
    return _caps[key]


def amix_has_normalize():
    return _cap("amix", lambda: "normalize" in deps.run(
        [deps.ffmpeg(), "-hide_banner", "-h", "filter=amix"]).stdout)


def test_encoder(enc):
    def go():
        r = deps.run([deps.ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                      "color=c=black:s=320x240:d=0.2", "-frames:v", "2", "-c:v", enc, "-f", "null", "-"],
                     timeout=25)
        return r.returncode == 0
    return _cap("enc:" + enc, go)


def hw_encoder(codec):
    for suffix in ("nvenc", "qsv", "amf"):
        enc = "%s_%s" % (codec, suffix)
        if test_encoder(enc):
            return enc
    return None


CRF = {"draft": 28, "good": 23, "high": 19, "max": 16}
VP9_CRF = {"draft": 40, "good": 33, "high": 28, "max": 24}
ABR = {"draft": "128k", "good": "192k", "high": "256k", "max": "320k"}
X264_PRESET = {"ultra": "ultrafast", "fast": "veryfast", "balanced": "medium", "small": "slow"}


def codec_args(s, hw):
    fmt, q = s["fmt"], s.get("quality", "high")
    crf = CRF.get(q, 19)
    spd = X264_PRESET.get(s.get("speed", "balanced"), "medium")
    a = ["-c:a", "aac", "-b:a", ABR.get(q, "256k"), "-ar", "48000"]
    if fmt == "mp3":
        return ["-vn", "-c:a", "libmp3lame", "-b:a", ABR.get(q, "256k")]
    if fmt == "wav":
        return ["-vn", "-c:a", "pcm_s16le"]
    if fmt == "gif":
        return ["-an"]
    if fmt == "webm-vp9":
        return ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", str(VP9_CRF.get(q, 28)), "-row-mt", "1",
                "-deadline", "good", "-cpu-used", "2" if spd != "ultrafast" else "5", "-pix_fmt", "yuv420p",
                "-c:a", "libopus", "-b:a", ABR.get(q, "256k")]
    if fmt == "mov-prores":
        return ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0", "-pix_fmt", "yuv422p10le",
                "-c:a", "pcm_s16le"]
    hevc = fmt == "mp4-h265"
    if hw:
        v = ["-c:v", hw]
        if hw.endswith("nvenc"):
            v += ["-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
        elif hw.endswith("qsv"):
            v += ["-global_quality", str(crf)]
        else:
            v += ["-rc", "cqp", "-qp_i", str(crf), "-qp_p", str(crf), "-qp_b", str(crf)]
        v += ["-pix_fmt", "yuv420p"]
    elif hevc:
        v = ["-c:v", "libx265", "-crf", str(crf + 2), "-preset", spd, "-pix_fmt", "yuv420p",
             "-x265-params", "log-level=error"]
    else:
        v = ["-c:v", "libx264", "-crf", str(crf), "-preset", spd, "-pix_fmt", "yuv420p", "-profile:v", "high"]
    if hevc:
        v += ["-tag:v", "hvc1"]
    return v + a + ["-movflags", "+faststart"]


class Workdir(object):
    def __init__(self):
        self.path = tempfile.mkdtemp(prefix="velacut_", dir=deps.DATA_DIR)
        font = find_font()
        self.font = None
        if font:
            try:
                self.font = "font" + os.path.splitext(font)[1].lower()
                shutil.copy(font, os.path.join(self.path, self.font))
            except OSError:
                self.font = None

    def close(self):
        shutil.rmtree(self.path, ignore_errors=True)


def build_export(project, s, out_path, work, hw=None):
    """Return (argv, total_seconds)."""
    clips = project["clips"]
    if not clips:
        raise EngineError("The timeline is empty. Add some clips first.")
    sanitize(project)
    gone = missing_files(project)
    if gone:
        raise EngineError("Missing source files:\n" + "\n".join(gone[:8]))
    audio_only = s["fmt"] in ("mp3", "wav")
    no_audio = s["fmt"] == "gif"
    short = max(144, int(s.get("short", 1080)))
    W, H = out_size(project.get("canvas", "16:9"), short)
    fps = _fps(s.get("fps") or project.get("fps"))
    if s["fmt"] == "gif":
        fps = min(fps, 15)
    cmd = [deps.ffmpeg(), "-hide_banner", "-y", "-loglevel", "warning", "-progress", "pipe:1", "-nostats"]
    parts, labels = [], []
    total = 0.0
    for i, c in enumerate(clips):
        d = clip_duration(c)
        total += d
        if c["kind"] == "image":
            cmd += ["-loop", "1", "-framerate", num(fps), "-t", num(d), "-i", c["path"]]
        else:
            cmd += ["-ss", num(c["in"]), "-t", num(float(c["out"]) - float(c["in"])), "-i", c["path"]]
        if not audio_only:
            parts.append("[%d:v]%s[v%d]" % (i, ",".join(video_chain(c, W, H, fps, d)), i))
        if no_audio:
            labels.append("[v%d]" % i)
            continue
        has_a = c["kind"] == "video" and probe(c["path"])["has_audio"]
        real, chain = audio_chain(c, d, has_a)
        if real:
            parts.append("[%d:a]%s[a%d]" % (i, ",".join(chain), i))
        else:
            parts.append("anullsrc=r=48000:cl=stereo,%s[a%d]" % (",".join(chain), i))
        labels.append(("" if audio_only else "[v%d]" % i) + "[a%d]" % i)
    n = len(clips)
    outs = ("" if audio_only else "[vc]") + ("" if no_audio else "[ac]")
    parts.append("%sconcat=n=%d:v=%d:a=%d%s" % ("".join(labels), n, 0 if audio_only else 1,
                                                0 if no_audio else 1, outs))
    vlabel = "[vc]"
    if not audio_only:
        tf = text_filters(project.get("texts", []), H, work.path, work.font)
        if s["fmt"] == "gif":
            tf.append("split[g1][g2];[g1]palettegen=stats_mode=diff[pal];[g2][pal]paletteuse=dither=bayer:bayer_scale=4")
        if tf:
            parts.append("[vc]%s[vout]" % ",".join(tf))
            vlabel = "[vout]"
    # background audio tracks
    tracks = [] if no_audio else [a for a in project.get("audio", []) if os.path.isfile(a["path"])]
    alabel = "[ac]"
    if tracks:
        mix = ["[ac]"]
        for k, a in enumerate(tracks):
            idx = n + k
            cmd += ["-ss", num(a["in"]), "-t", num(float(a["out"]) - float(a["in"])), "-i", a["path"]]
            ms = int(max(0, a["start"]) * 1000)
            parts.append("[%d:a]asetpts=PTS-STARTPTS,volume=%s,%s,adelay=%d|%d[m%d]" % (
                idx, num(a.get("volume", 1.0)), AFMT, ms, ms, k))
            mix.append("[m%d]" % k)
        norm = ":normalize=0" if amix_has_normalize() else ""
        parts.append("%samix=inputs=%d:duration=first:dropout_transition=0%s[am]" % ("".join(mix), len(mix), norm))
        alabel = "[am]"
    if s.get("loudnorm") and not no_audio:
        parts.append("%sloudnorm=I=-16:TP=-1.5:LRA=11[aout]" % alabel)
        alabel = "[aout]"
    graph = ";".join(parts)
    if len(graph) > 18000:  # keep clear of Windows' 32k command-line limit
        gp = os.path.join(work.path, "graph.txt")
        with open(gp, "w", encoding="utf-8") as fh:
            fh.write(graph)
        cmd += ["-filter_complex_script", gp]
    else:
        cmd += ["-filter_complex", graph]
    if not audio_only:
        cmd += ["-map", vlabel, "-r", num(fps)]
    if s["fmt"] != "gif":
        cmd += ["-map", alabel]
    cmd += codec_args(s, hw)
    cmd += [out_path]
    return cmd, total


class ExportJob(object):
    """Runs an export synchronously (call from a worker thread). Hardware encode falls back to software."""

    def __init__(self, project, settings, out_path, on_progress=None):
        self.project = copy.deepcopy(project)
        self.s = dict(settings)
        self.out = out_path
        self.on_progress = on_progress or (lambda f, t: None)
        self._cancel = False
        self._proc = None
        self.log_tail = []

    def cancel(self):
        self._cancel = True
        p = self._proc
        if p and p.poll() is None:
            try:
                p.terminate()
            except OSError:
                pass

    def run(self):
        """Returns (ok, message)."""
        work = None
        try:
            hw = None
            if self.s.get("hw") and self.s["fmt"] in ("mp4-h264", "mp4-h265"):
                hw = hw_encoder("h264" if self.s["fmt"] == "mp4-h264" else "hevc")
            for attempt in (hw, None) if hw else (None,):
                work = Workdir()
                try:
                    cmd, total = build_export(self.project, self.s, self.out, work, attempt)
                    ok, msg = self._exec(cmd, total, work.path)
                finally:
                    work.close()
                if ok or self._cancel:
                    break
                if attempt:
                    self.on_progress(0.0, "GPU encoder failed - retrying on CPU...")
            if self._cancel:
                self._rm()
                return False, "Export cancelled."
            if not ok:
                self._rm()
            return ok, msg
        except EngineError as e:
            return False, str(e)
        except deps.MissingDependency as e:
            return False, str(e)
        except Exception as e:  # never let a worker thread die silently
            self._rm()
            return False, "Unexpected export error: %s" % e

    def _rm(self):
        try:
            if os.path.isfile(self.out):
                os.remove(self.out)
        except OSError:
            pass

    def _exec(self, cmd, total, cwd):
        self.log_tail = []
        self._proc = deps.popen(cmd, stdout=deps.subprocess.PIPE, stderr=deps.subprocess.STDOUT,
                                universal_newlines=True, encoding="utf-8", errors="replace",
                                cwd=cwd, bufsize=1)
        for line in self._proc.stdout:
            line = line.strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    secs = float(line.split("=", 1)[1]) / 1e6
                    self.on_progress(min(0.995, secs / max(total, 0.1)), "Rendering %s / %s" % (
                        fmt_time(secs), fmt_time(total)))
                except ValueError:
                    pass
            elif "=" not in line and line:
                self.log_tail = (self.log_tail + [line])[-25:]
        rc = self._proc.wait()
        if rc == 0 and os.path.isfile(self.out) and os.path.getsize(self.out) > 0:
            self.on_progress(1.0, "Done")
            return True, "Export finished: " + self.out
        return False, "FFmpeg failed (code %s).\n%s" % (rc, "\n".join(self.log_tail[-8:]))


# ------------------------------------------------------------------ stills (thumbnails, effect preview)
def clip_at(project, t):
    for st, d, c in layout(project):
        if st <= t < st + d or (c is project["clips"][-1] and t >= st):
            return st, d, c
    return None


def render_frame(project, t, out_png, height=360):
    """Render one frame of the timeline at time t with effects + titles. Returns (ok, msg)."""
    work = Workdir()
    try:
        W, H = out_size(project.get("canvas", "16:9"), height)
        hit = clip_at(project, t)
        cmd = [deps.ffmpeg(), "-hide_banner", "-y", "-loglevel", "error"]
        chain = []
        if hit and os.path.isfile(hit[2]["path"]):
            st, d, c = hit
            local = min(max(0.0, t - st), max(0.0, d - 0.05))
            if c["kind"] == "image":
                cmd += ["-i", c["path"]]
            else:
                cmd += ["-ss", num(c["in"] + local * fx_of(c)["speed"]), "-i", c["path"]]
            chain = video_chain(c, W, H, 30, d, still=True)
        else:
            cmd += ["-f", "lavfi", "-i", "color=c=black:s=%dx%d" % (W, H)]
        chain += text_filters(project.get("texts", []), H, work.path, work.font, active_at=t)
        if chain:
            cmd += ["-vf", ",".join(chain)]
        cmd += ["-frames:v", "1", out_png]
        r = deps.run(cmd, timeout=60, cwd=work.path)
        ok = r.returncode == 0 and os.path.isfile(out_png)
        return ok, (r.stderr or "")[-300:]
    finally:
        work.close()


def make_thumb(path, kind, dur, out_jpg):
    if kind == "audio":
        return False
    cmd = [deps.ffmpeg(), "-hide_banner", "-y", "-loglevel", "error"]
    if kind == "video":
        cmd += ["-ss", num(min(max(dur * 0.1, 0), 5))]
    cmd += ["-i", path, "-frames:v", "1", "-vf", "scale=-2:90", out_jpg]
    r = deps.run(cmd, timeout=40)
    return r.returncode == 0 and os.path.isfile(out_jpg)
