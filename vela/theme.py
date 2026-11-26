# -*- coding: utf-8 -*-
"""Colors, stylesheet and vector icons (drawn in code, so no icon files can go missing)."""
from PyQt5.QtCore import Qt, QPointF, QRectF
from PyQt5.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

BG, PANEL, PANEL2, BORDER = "#0d0f15", "#151822", "#1c2030", "#2a3044"
TEXT, MUTED = "#e9ecf6", "#8b93aa"
ACCENT, ACCENT2 = "#7c5cff", "#00d4ff"
OK, DANGER, WARN = "#2ee59d", "#ff5470", "#ffb84d"

QSS = """
* { font-family: "Segoe UI", "Segoe UI Variable", Arial, sans-serif; font-size: 13px; color: %(TEXT)s; }
QMainWindow, QDialog, QWidget#root { background: %(BG)s; }
QWidget { background: transparent; }
QDialog, QMessageBox, QProgressDialog { background: %(PANEL)s; }
QMenuBar { background: %(PANEL)s; border-bottom: 1px solid %(BORDER)s; }
QMenuBar::item { padding: 6px 12px; background: transparent; }
QMenuBar::item:selected { background: %(PANEL2)s; border-radius: 6px; }
QMenu { background: %(PANEL2)s; border: 1px solid %(BORDER)s; padding: 6px; }
QMenu::item { padding: 6px 26px 6px 14px; border-radius: 6px; }
QMenu::item:selected { background: %(ACCENT)s; }
QMenu::separator { height: 1px; background: %(BORDER)s; margin: 5px 6px; }
QToolTip { background: %(PANEL2)s; color: %(TEXT)s; border: 1px solid %(ACCENT)s; padding: 4px; }
QPushButton { background: %(PANEL2)s; border: 1px solid %(BORDER)s; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { border-color: %(ACCENT)s; background: #232842; }
QPushButton:pressed { background: %(ACCENT)s; }
QPushButton:disabled { color: #566; border-color: #232838; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 %(ACCENT)s, stop:1 %(ACCENT2)s);
  border: none; color: #07080c; font-weight: 600; padding: 8px 20px; }
QPushButton#primary:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #9179ff, stop:1 #4de0ff); }
QToolButton { background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 5px; }
QToolButton:hover { background: %(PANEL2)s; border-color: %(BORDER)s; }
QToolButton:pressed, QToolButton:checked { background: %(ACCENT)s; }
QTabWidget::pane { border: 1px solid %(BORDER)s; border-radius: 8px; background: %(PANEL)s; top: -1px; }
QTabBar::tab { background: transparent; padding: 7px 14px; color: %(MUTED)s; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: %(TEXT)s; border-bottom: 2px solid %(ACCENT2)s; }
QListWidget, QPlainTextEdit, QLineEdit, QTextBrowser { background: %(PANEL)s; border: 1px solid %(BORDER)s; border-radius: 8px; padding: 4px; }
QListWidget::item { border-radius: 8px; padding: 4px; }
QListWidget::item:selected { background: %(ACCENT)s; }
QListWidget::item:hover:!selected { background: %(PANEL2)s; }
QComboBox, QDoubleSpinBox, QSpinBox { background: %(PANEL2)s; border: 1px solid %(BORDER)s; border-radius: 6px; padding: 4px 8px; min-height: 20px; }
QComboBox:hover, QDoubleSpinBox:hover, QSpinBox:hover { border-color: %(ACCENT)s; }
QComboBox QAbstractItemView { background: %(PANEL2)s; selection-background-color: %(ACCENT)s; border: 1px solid %(BORDER)s; }
QSlider::groove:horizontal { height: 4px; background: %(BORDER)s; border-radius: 2px; }
QSlider::sub-page:horizontal { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 %(ACCENT)s, stop:1 %(ACCENT2)s); border-radius: 2px; }
QSlider::handle:horizontal { background: #fff; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }
QCheckBox { spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid %(BORDER)s; background: %(PANEL2)s; }
QCheckBox::indicator:checked { background: %(ACCENT)s; border-color: %(ACCENT2)s; }
QProgressBar { background: %(PANEL2)s; border: 1px solid %(BORDER)s; border-radius: 8px; text-align: center; height: 18px; }
QProgressBar::chunk { border-radius: 7px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 %(ACCENT)s, stop:1 %(ACCENT2)s); }
QScrollArea { border: none; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: %(BORDER)s; border-radius: 5px; min-height: 30px; }
QScrollBar:horizontal { background: transparent; height: 10px; }
QScrollBar::handle:horizontal { background: %(BORDER)s; border-radius: 5px; min-width: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QSplitter::handle { background: %(BG)s; }
QLabel#h { color: %(MUTED)s; font-size: 11px; letter-spacing: 1px; }
QLabel#time { font-family: Consolas, "Courier New", monospace; font-size: 15px; color: %(ACCENT2)s; }
QStatusBar { background: %(PANEL)s; color: %(MUTED)s; border-top: 1px solid %(BORDER)s; }
QFrame#card { background: %(PANEL)s; border: 1px solid %(BORDER)s; border-radius: 12px; }
""" % dict(BG=BG, PANEL=PANEL, PANEL2=PANEL2, BORDER=BORDER, TEXT=TEXT, MUTED=MUTED, ACCENT=ACCENT, ACCENT2=ACCENT2)


def icon(name, color=TEXT, size=32):
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 32.0, size / 32.0)
    pen = QPen(QColor(color), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    fill = QColor(color)
    P = QPointF
    if name == "play":
        p.setBrush(fill)
        p.drawPolygon(QPolygonF([P(10, 6), P(26, 16), P(10, 26)]))
    elif name == "pause":
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(8, 6, 5.5, 20), 1.5, 1.5)
        p.drawRoundedRect(QRectF(18.5, 6, 5.5, 20), 1.5, 1.5)
    elif name == "stop":
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(8, 8, 16, 16), 2, 2)
    elif name in ("prev", "next"):
        p.setBrush(fill)
        if name == "prev":
            p.drawLine(P(8, 7), P(8, 25))
            p.drawPolygon(QPolygonF([P(25, 7), P(11, 16), P(25, 25)]))
        else:
            p.drawLine(P(24, 7), P(24, 25))
            p.drawPolygon(QPolygonF([P(7, 7), P(21, 16), P(7, 25)]))
    elif name == "cut":
        p.drawLine(P(16, 4), P(16, 28))
        p.drawLine(P(16, 10), P(7, 5))
        p.drawLine(P(16, 22), P(7, 27))
        p.drawLine(P(16, 10), P(25, 5))
        p.drawLine(P(16, 22), P(25, 27))
    elif name == "trash":
        p.drawLine(P(6, 9), P(26, 9))
        p.drawLine(P(12, 9), P(12, 5))
        p.drawLine(P(12, 5), P(20, 5))
        p.drawLine(P(20, 5), P(20, 9))
        path = QPainterPath()
        path.moveTo(8, 9)
        path.lineTo(9.5, 27)
        path.lineTo(22.5, 27)
        path.lineTo(24, 9)
        p.drawPath(path)
    elif name == "plus":
        p.drawLine(P(16, 6), P(16, 26))
        p.drawLine(P(6, 16), P(26, 16))
    elif name == "export":
        p.drawLine(P(16, 20), P(16, 5))
        p.drawLine(P(10, 11), P(16, 5))
        p.drawLine(P(22, 11), P(16, 5))
        p.drawLine(P(6, 18), P(6, 27))
        p.drawLine(P(6, 27), P(26, 27))
        p.drawLine(P(26, 27), P(26, 18))
    elif name in ("undo", "redo"):
        if name == "redo":
            p.translate(32, 0)
            p.scale(-1, 1)
        path = QPainterPath()
        path.moveTo(9, 13)
        path.cubicTo(14, 8, 24, 9, 25, 18)
        path.cubicTo(25.5, 22, 22, 25, 17, 25)
        p.drawPath(path)
        p.drawLine(P(9, 13), P(9, 6))
        p.drawLine(P(9, 13), P(16, 13))
    elif name == "text":
        p.drawLine(P(7, 8), P(25, 8))
        p.drawLine(P(16, 8), P(16, 26))
        p.drawLine(P(12, 26), P(20, 26))
    elif name == "music":
        p.drawLine(P(21, 6), P(21, 22))
        p.drawLine(P(21, 6), P(11, 9))
        p.drawLine(P(11, 9), P(11, 24))
        p.setBrush(fill)
        p.drawEllipse(P(8.5, 24), 3.2, 2.6)
        p.drawEllipse(P(18.5, 22), 3.2, 2.6)
    elif name == "copy":
        p.drawRoundedRect(QRectF(11, 11, 15, 15), 3, 3)
        p.drawLine(P(7, 21), P(7, 9))
        p.drawLine(P(7, 9), P(9, 7))
        p.drawLine(P(9, 7), P(21, 7))
    elif name in ("zoomin", "zoomout"):
        p.drawEllipse(P(14, 14), 8, 8)
        p.drawLine(P(20, 20), P(27, 27))
        p.drawLine(P(10, 14), P(18, 14))
        if name == "zoomin":
            p.drawLine(P(14, 10), P(14, 18))
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(5, 24)
        path.lineTo(5, 8)
        path.lineTo(13, 8)
        path.lineTo(16, 11)
        path.lineTo(27, 11)
        path.lineTo(27, 24)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "save":
        p.drawRoundedRect(QRectF(6, 6, 20, 20), 3, 3)
        p.drawRect(QRectF(11, 6, 9, 7))
        p.drawRect(QRectF(10, 18, 12, 8))
    elif name == "film":
        p.drawRoundedRect(QRectF(5, 7, 22, 18), 3, 3)
        for y in (11, 16, 21):
            p.drawPoint(P(8, y))
            p.drawPoint(P(24, y))
    elif name == "wand":
        p.drawLine(P(7, 25), P(21, 11))
        p.drawLine(P(23, 5), P(23, 11))
        p.drawLine(P(20, 8), P(26, 8))
        p.drawLine(P(25, 17), P(25, 21))
        p.drawLine(P(23, 19), P(27, 19))
    p.end()
    return QIcon(pm)
