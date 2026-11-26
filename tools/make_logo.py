# -*- coding: utf-8 -*-
"""Regenerates assets/logo.png and assets/logo.ico (pure Python, no dependencies).
Replace those two files with your own artwork any time - the app just loads them."""
import math
import os
import struct
import zlib

N, SS = 512, 2
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets")


def seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def sample(x, y):
    """RGBA (0-255 floats, premultiplied-free) at point in 0..512 space."""
    # rounded square mask
    r, m = 112.0, 18.0
    qx, qy = abs(x - N / 2.0) - (N / 2.0 - m - r), abs(y - N / 2.0) - (N / 2.0 - m - r)
    d = math.hypot(max(qx, 0), max(qy, 0)) + min(max(qx, qy), 0) - r
    if d > 0.0:
        return (0, 0, 0, 0)
    t = (x + y) / (2.0 * N)
    c0, c1 = (124, 92, 255), (0, 212, 255)
    col = [c0[i] + (c1[i] - c0[i]) * t for i in range(3)]
    # soft inner vignette for depth
    k = 1.0 - 0.18 * max(0.0, (math.hypot(x - 180, y - 140) - 260) / 260.0)
    col = [v * k for v in col]
    # V glyph
    dv = min(seg_dist(x, y, 140, 140, 256, 382), seg_dist(x, y, 372, 140, 256, 382))
    if dv <= 36:
        # diagonal cut gap
        gap = abs((x - 96) * (-0.28) - (y - 350)) / math.hypot(0.28, 1) if True else 0
        along = x
        if gap < 11 and 120 < along < 400:
            return (col[0], col[1], col[2], 255)
        a = 255 if dv < 35 else 255 * (36 - dv)
        return (255, 255, 255, a)
    return (col[0], col[1], col[2], 255)


def render():
    big = [[0.0] * 4 for _ in range(N * N)]
    for j in range(N):
        for i in range(N):
            acc = [0.0, 0.0, 0.0, 0.0]
            for sj in range(SS):
                for si in range(SS):
                    r, g, b, a = sample(i + (si + 0.5) / SS, j + (sj + 0.5) / SS)
                    acc[0] += r * a
                    acc[1] += g * a
                    acc[2] += b * a
                    acc[3] += a
            if acc[3] > 0:
                big[j * N + i] = [acc[0] / acc[3], acc[1] / acc[3], acc[2] / acc[3], acc[3] / (SS * SS)]
    return big


def shrink(px, size):
    f = N // size
    out = []
    for j in range(size):
        for i in range(size):
            r = g = b = a = 0.0
            for dj in range(f):
                for di in range(f):
                    p = px[(j * f + dj) * N + i * f + di]
                    r += p[0] * p[3]
                    g += p[1] * p[3]
                    b += p[2] * p[3]
                    a += p[3]
            out.append([r / a, g / a, b / a, a / (f * f)] if a > 0 else [0, 0, 0, 0])
    return out


def png_bytes(px, size):
    raw = bytearray()
    for j in range(size):
        raw.append(0)
        for i in range(size):
            r, g, b, a = px[j * size + i]
            raw += bytes((int(round(r)) & 255, int(round(g)) & 255, int(round(b)) & 255, int(round(a)) & 255))

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def main():
    os.makedirs(OUT, exist_ok=True)
    px = render()
    with open(os.path.join(OUT, "logo.png"), "wb") as f:
        f.write(png_bytes(px, N))
    sizes = [256, 128, 64, 32, 16]
    imgs = [png_bytes(shrink(px, s), s) for s in sizes]
    head = struct.pack("<HHH", 0, 1, len(sizes))
    off = 6 + 16 * len(sizes)
    ents = b""
    for s, data in zip(sizes, imgs):
        ents += struct.pack("<BBBBHHII", 0 if s >= 256 else s, 0 if s >= 256 else s, 0, 0, 1, 32, len(data), off)
        off += len(data)
    with open(os.path.join(OUT, "logo.ico"), "wb") as f:
        f.write(head + ents + b"".join(imgs))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
