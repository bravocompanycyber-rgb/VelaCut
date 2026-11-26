# -*- coding: utf-8 -*-
"""Headless engine self-test: python tools/selftest.py <folder with a.mp4 b_noaudio.mp4 pic.png music.mp3>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from vela import engine as E

d = sys.argv[1] if len(sys.argv) > 1 else "."
P = lambda n: os.path.join(d, n)
p = E.new_project()
for n in ("a.mp4", "b_noaudio.mp4", "pic.png"):
    info = E.probe(P(n))
    c = E.new_clip(P(n), info)
    p["clips"].append(c)
    print(n, info["kind"], round(info["duration"], 2), info["has_audio"])
p["clips"][0]["fx"].update(saturation=1.5, contrast=1.1, vignette=True, fade_in=0.5, speed=1.5, sharpen=1.0)
p["clips"][0]["out"] = 3.0
p["clips"][1]["fx"].update(sepia=True, rotate=90, fill=True, zoom=1.3, mirror=True, fade_out=0.5, blur=2)
p["clips"][2]["out"] = 2.0
p["clips"][2]["fx"].update(negative=True)
p["texts"].append(E.new_text(0.5, 2.0, "It's VelaCut: test"))
p["audio"].append(E.new_audio(P("music.mp3"), E.probe(P("music.mp3")), 1.0))
print("timeline duration", round(E.total_duration(p), 2))
fails = 0
cases = [("480p h264", dict(short=480, fmt="mp4-h264", quality="draft", speed="fast")),
         ("720p h264 loudnorm", dict(short=720, fmt="mp4-h264", quality="good", speed="fast", loudnorm=True, hw=True)),
         ("1080p hevc", dict(short=1080, fmt="mp4-h265", quality="good", speed="fast")),
         ("webm", dict(short=480, fmt="webm-vp9", quality="draft", speed="fast")),
         ("prores", dict(short=480, fmt="mov-prores", quality="good")),
         ("gif", dict(short=480, fmt="gif")),
         ("mp3", dict(short=480, fmt="mp3", quality="good")),
         ("wav", dict(short=480, fmt="wav"))]
for canvas in ("16:9", "9:16"):
    p["canvas"] = canvas
    for name, s in cases:
        if canvas == "9:16" and name not in ("480p h264", "gif"):
            continue
        out = P("out_%s_%s%s" % (canvas.replace(":", "x"), name.split()[0], E.EXT[s["fmt"]]))
        last = []
        ok, msg = E.ExportJob(p, s, out, lambda f, t: last.append(f)).run()
        sz = os.path.getsize(out) if ok and os.path.isfile(out) else 0
        print("%-6s %-20s %s %s bytes progress_events=%d" % (canvas, name, "OK  " if ok else "FAIL", sz, len(last)))
        if not ok:
            fails += 1
            print(msg)
png = P("frame.png")
print("frame", E.render_frame(p, 1.0, png)[0], os.path.isfile(png))
print("thumb", E.make_thumb(P("a.mp4"), "video", 4, P("th.jpg")))
E.save_project(p, P("proj.vcut")); q = E.load_project(P("proj.vcut"))
print("save/load ok", len(q["clips"]) == 3)
sys.exit(1 if fails else 0)
