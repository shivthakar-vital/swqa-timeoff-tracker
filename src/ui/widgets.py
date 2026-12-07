"""
The sidebar, page headers, stat cards and the toast: the frame every page sits in.
"""

from PyQt5.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)
from PyQt5.QtCore import Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPixmap

from app_info import APP_TITLE, APP_VERSION
from ui.common import Card, asset, small
from ui.theme import INK, MUTED, SIDEBAR_MUTED, SUBTLE

NAV = [("timeline", "▤", "Timeline"), ("calendar", "▦", "Calendar"), ("year", "◫", "Year"),
       ("reports", "◔", "Reports"), ("mine", "◉", "My time off")]


class Sidebar(QFrame):
    navigate       = pyqtSignal(str)
    install_update = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebar")
        self.setFixedWidth(228)
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 18, 14, 16)
        root.setSpacing(4)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        logo = QLabel()
        icon = asset("icon.png")
        if icon:
            pm = QPixmap(icon).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pm.setDevicePixelRatio(2.0)
            logo.setPixmap(pm)
        brand.addWidget(logo)
        names = QVBoxLayout()
        names.setSpacing(0)
        name = QLabel(APP_TITLE)
        name.setStyleSheet("color:#FFFFFF; font-size:17px; font-weight:700;")
        tag = QLabel("Team time off")
        tag.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px;")
        names.addWidget(name)
        names.addWidget(tag)
        brand.addLayout(names, 1)
        root.addLayout(brand)
        root.addSpacing(16)

        self.buttons = {}
        for key, glyph, label in NAV:
            root.addWidget(self._nav_button(key, glyph, label))
        root.addSpacing(18)
        section = QLabel("THIS MAC")
        section.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px; font-weight:600; "
                              "letter-spacing:1px; padding-left:12px;")
        root.addWidget(section)
        root.addSpacing(4)
        root.addWidget(self._nav_button("settings", "⚙", "Settings"))
        root.addSpacing(14)

        out = QFrame()
        out.setObjectName("sideCard")
        ol = QVBoxLayout(out)
        ol.setContentsMargins(12, 10, 12, 12)
        ol.setSpacing(4)
        self.out_title = QLabel("Out today")
        self.out_title.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px; font-weight:600;")
        ol.addWidget(self.out_title)
        self.out_list = QLabel("")
        self.out_list.setWordWrap(True)
        self.out_list.setTextFormat(Qt.RichText)
        self.out_list.setStyleSheet("color:#FFFFFF; font-size:12px;")
        ol.addWidget(self.out_list)
        root.addWidget(out)
        root.addStretch(1)

        status = QFrame()
        status.setObjectName("sideCard")
        st = QVBoxLayout(status)
        st.setContentsMargins(12, 10, 12, 12)
        st.setSpacing(3)
        self.state_title = QLabel("Connecting…")
        self.state_title.setStyleSheet("color:#FFFFFF; font-weight:600; font-size:12px;")
        self.state_sub = QLabel("")
        self.state_sub.setWordWrap(True)
        self.state_sub.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px;")
        st.addWidget(self.state_title)
        st.addWidget(self.state_sub)
        self.update_btn = QPushButton()
        self.update_btn.setObjectName("update")
        self.update_btn.hide()
        self.update_btn.clicked.connect(self.install_update.emit)
        st.addSpacing(4)
        st.addWidget(self.update_btn)
        root.addWidget(status)
        root.addSpacing(8)

        self.ver = QLabel(f"v{APP_VERSION}")
        self.ver.setStyleSheet(f"color:{SIDEBAR_MUTED}; font-size:11px; padding-left:4px;")
        root.addWidget(self.ver)

    def _nav_button(self, key, glyph, label):
        btn = QPushButton(f"  {glyph}   {label}")
        btn.setObjectName("nav")
        btn.setCheckable(True)
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda _, k=key: self.navigate.emit(k))
        self.buttons[key] = btn
        return btn

    def select(self, key):
        for name, btn in self.buttons.items():
            btn.setChecked(name == key)

    def set_state(self, text, sub="", color="#FFFFFF"):
        self.state_title.setText(text)
        self.state_title.setStyleSheet(f"color:{color}; font-weight:600; font-size:12px;")
        self.state_sub.setText(sub)

    def set_out_today(self, title_text, rows):
        """rows: [(colour, name, back)]"""
        self.out_title.setText(title_text)
        if not rows:
            self.out_list.setText(f"<span style='color:{SIDEBAR_MUTED}'>Everyone's at camp.</span>")
            return
        self.out_list.setText("<br>".join(
            f"<span style='color:{QColor(c).lighter(160).name()}'>●</span>&nbsp;{_esc(n)} "
            f"<span style='color:{SIDEBAR_MUTED}; font-size:11px'>back {_esc(b)}</span>"
            for c, n, b in rows))

    def show_update(self, tag):
        if tag:
            self.update_btn.setText(f"⬆  Update to {tag}")
            self.update_btn.show()
        else:
            self.update_btn.hide()


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class PageHeader(QWidget):
    """Big title, a muted line under it, and actions on the right."""

    def __init__(self, text, right=()):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        box = QVBoxLayout()
        box.setSpacing(2)
        self.title = QLabel(text)
        self.title.setStyleSheet(f"font-size:26px; font-weight:700; color:{INK};")
        self.sub = QLabel("")
        self.sub.setStyleSheet(f"color:{SUBTLE}; font-size:12px;")
        box.addWidget(self.title)
        box.addWidget(self.sub)
        lay.addLayout(box, 1)
        self.right = QHBoxLayout()
        self.right.setSpacing(8)
        for w in right:
            self.right.addWidget(w, 0, Qt.AlignVCenter)
        lay.addLayout(self.right)

    def set_sub(self, text):
        self.sub.setText(text)


class StatCard(Card):
    """A label, a big number, and a muted line under it."""

    def __init__(self, label):
        super().__init__(margins=(16, 12, 16, 12))
        self.body.setSpacing(2)
        self.label = small(label, SUBTLE, 12)
        self.value = QLabel("—")
        self.value.setStyleSheet(f"font-size:28px; font-weight:700; color:{INK};")
        self.sub = small("", MUTED, 11)
        for w in (self.label, self.value, self.sub):
            self.body.addWidget(w)

    def set(self, value, sub="", color=INK):
        self.value.show()
        self.sub.setTextFormat(Qt.AutoText)
        self.value.setText(str(value))
        self.value.setStyleSheet(f"font-size:28px; font-weight:700; color:{color};")
        self.sub.setText(sub)


    def set_rows(self, rows):
        """A short list instead of one big number: [(name, value, detail)]."""
        self.value.hide()
        self.sub.setTextFormat(Qt.RichText)
        self.sub.setText("<br>".join(
            f"<span style='color:{INK}; font-size:13px; font-weight:600'>{_esc(name)}</span>"
            f"&nbsp; <span style='color:{INK}; font-size:13px'>{_esc(value)}</span>"
            f"&nbsp; {_esc(detail)}" for name, value, detail in rows))


class Toast(QLabel):
    """A short message that floats at the bottom of the window, then goes away."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setStyleSheet("background:#263B52; color:#FFFFFF; border-radius:10px; "
                           "padding:10px 16px; font-size:13px;")
        self.hide()
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)

    def show_message(self, text, ms=4500):
        if not text:
            self.hide()
            return
        self.setText(text)
        self.adjustSize()
        p = self.parentWidget()
        self.move(max(12, (p.width() - self.width()) // 2), p.height() - self.height() - 22)
        self.raise_()
        self.show()
        self.timer.start(ms)
