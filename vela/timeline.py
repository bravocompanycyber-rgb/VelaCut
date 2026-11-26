# -*- coding: utf-8 -*-
"""Custom multi-track timeline: ruler, video/image track, title track, music track."""
from PyQt5.QtCore import QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF
from PyQt5.QtCore import QPointF
from PyQt5.QtWidgets import QWidget

from . import engine as E
from . import theme as T

GUT = 8
RULER = 26
ROW_V, ROW_T, ROW_A = 64, 30, 40
GAP = 6
HEIGHT = RULER + GAP + ROW_V + GAP + ROW_T + GAP + ROW_A + GAP
EDGE = 7


class Timeline(QWidget):
    seek = pyqtSignal(float)
    selected = pyqtSignal(str, int)     # kind ('clip'|'text'|'audio'|''), index
    editStarted = pyqtSignal()          # first real change of a drag -> push undo
    edited = pyqtSignal()               # a drag finished

    def __init__(self, parent=None):
        super(Timeline, self).__init__(parent)
        self.project = E.new_project()
        self.pps = 70.0
        self.playhead = 0.0
        self.sel = ("", -1)
        self.thumbs = {}
        self.scroll = None
        self.drag = None
        self.setMouseTracking(True)
        self.setMinimumHeight(HEIGHT)
        self.setFixedHeight(HEIGHT)
        self.setFocusPolicy(Qt.NoFocus)
        self.resize_to_content()

    # ---- geometry
    def tx(self, t):
        return GUT + t * self.pps

    def xt(self, x):
        return max(0.0, (x - GUT) / self.pps)

    def row_y(self, row):
        return {"v": RULER + GAP, "t": RULER + GAP + ROW_V + GAP,
                "a": RULER + GAP + ROW_V + GAP + ROW_T + GAP}[row]

    def span(self):
        ends = [E.total_duration(self.project)]
        ends += [t["end"] for t in self.project["texts"]]
        ends += [a["start"] + (a["out"] - a["in"]) for a in self.project["audio"]]
        return max(ends + [10.0])

    def resize_to_content(self):
        w = int(self.tx(self.span() + 12))
        vw = self.scroll.viewport().width() if self.scroll else 800
        self.setFixedWidth(max(w, vw))

    def set_project(self, p):
        self.project = p
        self.resize_to_content()
        self.update()

    def set_zoom(self, pps):
        self.pps = min(600.0, max(6.0, pps))
        self.resize_to_content()
        self.update()

    def set_playhead(self, t):
        self.playhead = t
        self.update()

    def set_selection(self, kind, idx):
        self.sel = (kind, idx)
        self.update()

    def rects(self):
        """(kind, idx, QRectF)"""
        out = []
        for i, (st, d, c) in enumerate(E.layout(self.project)):
            out.append(("clip", i, QRectF(self.tx(st), self.row_y("v"), max(3.0, d * self.pps), ROW_V)))
        for i, t in enumerate(self.project["texts"]):
            out.append(("text", i, QRectF(self.tx(t["start"]), self.row_y("t"),
                                          max(3.0, (t["end"] - t["start"]) * self.pps), ROW_T)))
        for i, a in enumerate(self.project["audio"]):
            out.append(("audio", i, QRectF(self.tx(a["start"]), self.row_y("a"),
                                           max(3.0, (a["out"] - a["in"]) * self.pps), ROW_A)))
        return out

    # ---- painting
    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(T.PANEL))
        for row, h in (("v", ROW_V), ("t", ROW_T), ("a", ROW_A)):
            p.fillRect(QRectF(0, self.row_y(row), self.width(), h), QColor(T.BG))
        self._ruler(p)
        small = QFont(self.font())
        small.setPointSize(8)
        p.setFont(small)
        for kind, i, r in self.rects():
            if r.right() < ev.rect().left() - 5 or r.left() > ev.rect().right() + 5:
                continue
            self._block(p, kind, i, r)
        x = self.tx(self.playhead)
        p.setPen(QPen(QColor(T.DANGER), 2))
        p.drawLine(QPointF(x, 0), QPointF(x, self.height()))
        p.setBrush(QColor(T.DANGER))
        p.setPen(Qt.NoPen)
        p.drawPolygon(QPolygonF([QPointF(x - 6, 0), QPointF(x + 6, 0), QPointF(x, 11)]))
        p.end()

    def _ruler(self, p):
        steps = [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800, 3600]
        step = next((s for s in steps if s * self.pps >= 80), steps[-1])
        p.setPen(QColor(T.MUTED))
        f = QFont(self.font())
        f.setPointSize(8)
        p.setFont(f)
        t = 0.0
        end = self.width() / self.pps
        while t <= end:
            x = self.tx(t)
            p.setPen(QColor(T.BORDER))
            p.drawLine(QPointF(x, RULER - 9), QPointF(x, RULER))
            p.setPen(QColor(T.MUTED))
            p.drawText(QPointF(x + 4, RULER - 11), E.fmt_time(t, step < 1))
            t += step

    def _block(self, p, kind, i, r):
        sel = self.sel == (kind, i)
        if kind == "clip":
            c = self.project["clips"][i]
            base = QColor(T.ACCENT) if c["kind"] == "video" else QColor("#14a89a")
            g = QLinearGradient(r.topLeft(), r.bottomLeft())
            g.setColorAt(0, base.lighter(115))
            g.setColorAt(1, base.darker(160))
            p.setBrush(g)
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 6, 6)
            pm = self.thumbs.get(c["path"])
            if pm is not None and not pm.isNull() and r.width() > 40:
                p.save()
                p.setClipRect(r.adjusted(2, 2, -2, -22))
                tw = max(1, pm.width())
                x = r.left() + 2
                while x < r.right():
                    p.drawPixmap(int(x), int(r.top() + 2), pm)
                    x += tw
                p.restore()
            name = "%s  (%s)" % (c["path"].replace("\\", "/").split("/")[-1], E.fmt_time(E.clip_duration(c)))
            p.setPen(QColor("#fff"))
            p.drawText(r.adjusted(7, 0, -4, -4), Qt.AlignBottom | Qt.AlignLeft,
                       p.fontMetrics().elidedText(name, Qt.ElideRight, int(max(0, r.width() - 12))))
            fx = E.fx_of(c)
            if fx["speed"] != 1 and c["kind"] == "video":
                p.drawText(r.adjusted(0, 4, -6, 0), Qt.AlignTop | Qt.AlignRight, "%.2gx" % fx["speed"])
        elif kind == "text":
            t = self.project["texts"][i]
            p.setBrush(QColor(T.WARN).darker(130))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor("#1a1203"))
            p.drawText(r.adjusted(6, 0, -3, 0), Qt.AlignVCenter | Qt.AlignLeft,
                       p.fontMetrics().elidedText(t["text"].replace("\n", " "), Qt.ElideRight, int(max(0, r.width() - 9))))
        else:
            a = self.project["audio"][i]
            p.setBrush(QColor(T.OK).darker(180))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 5, 5)
            p.setPen(QColor(T.OK))
            for k in range(0, int(r.width()) - 8, 4):  # decorative bars
                hgt = 4 + (k * 7 % 17)
                p.drawLine(QPointF(r.left() + 4 + k, r.center().y() - hgt / 2), QPointF(r.left() + 4 + k, r.center().y() + hgt / 2))
            p.setPen(QColor("#fff"))
            p.drawText(r.adjusted(6, 2, -3, 0), Qt.AlignTop | Qt.AlignLeft,
                       p.fontMetrics().elidedText(a["name"], Qt.ElideRight, int(max(0, r.width() - 9))))
        if sel:
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T.ACCENT2), 2))
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 6, 6)

    # ---- interaction
    def _hit(self, pos):
        for kind, i, r in reversed(self.rects()):
            if r.contains(pos):
                mode = "move"
                if kind != "audio":
                    if pos.x() - r.left() < EDGE:
                        mode = "trim_l" if kind == "clip" else "none"
                    elif r.right() - pos.x() < EDGE:
                        mode = "trim_r"
                return kind, i, mode
        return None

    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        pos = ev.pos()
        pos = QPointF(pos.x(), pos.y())
        if pos.y() < RULER:
            self.drag = {"mode": "seek"}
            self.seek.emit(self.xt(pos.x()))
            return
        hit = self._hit(pos)
        if not hit:
            self.sel = ("", -1)
            self.selected.emit("", -1)
            self.drag = {"mode": "seek"}
            self.seek.emit(self.xt(pos.x()))
            self.update()
            return
        kind, i, mode = hit
        self.sel = (kind, i)
        self.selected.emit(kind, i)
        item = self.project[{"clip": "clips", "text": "texts", "audio": "audio"}[kind]][i]
        self.drag = {"mode": mode, "kind": kind, "i": i, "x0": pos.x(), "item": item,
                     "orig": dict((k, item[k]) for k in ("in", "out", "start", "end") if k in item),
                     "started": False, "dx": 0.0}
        self.update()

    def mouseMoveEvent(self, ev):
        pos = QPointF(ev.pos().x(), ev.pos().y())
        d = self.drag
        if d is None:
            hit = self._hit(pos) if pos.y() >= RULER else None
            self.setCursor(Qt.SizeHorCursor if hit and hit[2] in ("trim_l", "trim_r") else
                           Qt.OpenHandCursor if hit else Qt.ArrowCursor)
            return
        if d["mode"] == "seek":
            self.seek.emit(self.xt(pos.x()))
            return
        if d["mode"] == "none":
            return
        dx = pos.x() - d["x0"]
        if not d["started"]:
            if abs(dx) < 3:
                return
            d["started"] = True
            self.editStarted.emit()
        dt = dx / self.pps
        it, o, kind = d["item"], d["orig"], d["kind"]
        if d["mode"] == "move":
            d["dx"] = dx
            if kind == "text":
                ln = o["end"] - o["start"]
                it["start"] = max(0.0, o["start"] + dt)
                it["end"] = it["start"] + ln
            elif kind == "audio":
                it["start"] = max(0.0, o["start"] + dt)
        elif kind == "clip":
            sp = 1.0 if it["kind"] == "image" else E.fx_of(it)["speed"]
            if d["mode"] == "trim_r":
                hi = it["media_dur"] if it["kind"] != "image" else 3600.0
                it["out"] = min(hi, max(it["in"] + 0.1, o["out"] + dt * sp))
            else:
                it["in"] = min(it["out"] - 0.1, max(0.0, o["in"] + dt * sp)) if it["kind"] != "image" else 0.0
                if it["kind"] == "image":
                    it["out"] = max(0.1, o["out"] - dt)
        elif kind == "text" and d["mode"] == "trim_r":
            it["end"] = max(it["start"] + 0.2, o["end"] + dt)
        self.resize_to_content()
        self.update()

    def mouseReleaseEvent(self, ev):
        d, self.drag = self.drag, None
        if not d or d["mode"] in ("seek", "none"):
            return
        if d["started"]:
            if d["mode"] == "move" and d["kind"] == "clip":
                lay = E.layout(self.project)
                tcenter = self.xt(self.tx(lay[d["i"]][0]) + lay[d["i"]][1] * self.pps / 2.0 + d["dx"])
                clips = self.project["clips"]
                moved = clips.pop(d["i"])
                others = E.layout(dict(self.project, clips=clips))
                target = sum(1 for st, du, _c in others if st + du / 2.0 < tcenter)
                clips.insert(target, moved)
                self.sel = ("clip", target)
                self.selected.emit("clip", target)
            self.resize_to_content()
            self.edited.emit()
        self.update()

    def wheelEvent(self, ev):
        if ev.modifiers() & Qt.ControlModifier:
            self.set_zoom(self.pps * (1.18 if ev.angleDelta().y() > 0 else 1 / 1.18))
            ev.accept()
        elif self.scroll is not None:
            bar = self.scroll.horizontalScrollBar()
            bar.setValue(bar.value() - ev.angleDelta().y())
            ev.accept()
