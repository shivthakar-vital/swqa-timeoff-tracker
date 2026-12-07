"""
Small pieces every page uses: labels, cards, pills, and running work off the
UI thread. Same names and shapes as The Lore Keeper's, so the apps read alike.
"""

import os, re, sys

from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout
from PyQt5.QtCore import QObject, QRunnable, Qt, pyqtSignal

from ui.theme import BORDER, INK, MUTED, PILLS


def small(text, color=MUTED, size=11):
    lbl = QLabel(text)
    lbl.setStyleSheet(f"color:{color}; font-size:{size}px;")
    return lbl


def title(text, size=15):
    lbl = QLabel(text)
    lbl.setStyleSheet(f"font-size:{size}px; font-weight:600; color:{INK};")
    return lbl


def pill(text, kind="neutral", size=11):
    bg, fg = PILLS.get(kind, PILLS["neutral"])
    lbl = QLabel(text)
    lbl.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:9px; padding:2px 9px; "
                      f"font-size:{size}px; font-weight:600;")
    lbl.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    return lbl


def version_tuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "")[:3])


def asset(name):
    """A file from assets/ — bundled next to the app, or the repo when run from source."""
    roots = [getattr(sys, "_MEIPASS", ""),
             os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")]
    for root in roots:
        path = os.path.join(root, "assets", name)
        if root and os.path.exists(path):
            return path
    return ""


# ── background work ───────────────────────────────────────────────────────────
# Google takes a second or two even when it works, and longer when it doesn't.

class _TaskSignals(QObject):
    done   = pyqtSignal(object)
    failed = pyqtSignal(object)


class Task(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.setAutoDelete(False)
        self.fn = fn
        self.signals = _TaskSignals()

    def run(self):
        try:
            result = self.fn()
        except Exception as exc:          # handed to the page, which says it in words
            outcome = (self.signals.failed, exc)
        else:
            outcome = (self.signals.done, result)
        try:
            outcome[0].emit(outcome[1])
        except RuntimeError:              # the window closed while this was running
            pass


# ── cards ─────────────────────────────────────────────────────────────────────

class Card(QFrame):
    """A white rounded panel with an optional title row."""

    def __init__(self, title_text=None, subtitle=None, right=(), margins=(18, 16, 18, 16)):
        super().__init__()
        self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(10)
        if title_text:
            head = QHBoxLayout()
            text = QVBoxLayout()
            text.setSpacing(2)
            self.title = title(title_text)
            text.addWidget(self.title)
            if subtitle is not None:
                self.subtitle = small(subtitle, MUTED, 12)
                self.subtitle.setWordWrap(True)
                text.addWidget(self.subtitle)
            head.addLayout(text, 1)
            for w in right:
                head.addWidget(w, 0, Qt.AlignTop)
            self.body.addLayout(head)


def hline():
    line = QFrame()
    line.setObjectName("hline")
    return line


def vline():
    line = QFrame()
    line.setFixedWidth(1)
    line.setStyleSheet(f"background:{BORDER}; border:none;")
    return line


def clear(layout):
    """Empty a layout, deleting what was in it."""
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()               # gone now, not whenever Qt gets round to deleting it
            w.setParent(None)
            w.deleteLater()
        elif item.layout() is not None:
            clear(item.layout())
