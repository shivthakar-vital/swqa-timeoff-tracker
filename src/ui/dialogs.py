"""
The two dialogs: adding or changing time off, and first-run setup.
"""

import os

from PyQt5.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDateEdit, QDialog, QFileDialog, QFormLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout, QWidget)
from PyQt5.QtCore import QDate, QThreadPool, Qt

from app_info import APP_TITLE
from data import config, identity, model, sheet
from data.model import KINDS
from ui.common import Task, small, title
from ui.theme import AMBER, BAD_BG, MUTED, PILLS, RED, SUBTLE, WARN_BG


def _qd(s):
    x = model.d(s)
    return QDate(x.year, x.month, x.day)


def _iso(qd):
    return f"{qd.year():04d}-{qd.month():02d}-{qd.day():02d}"


def _note(kind):
    bg, fg = {"warn": (WARN_BG, AMBER), "bad": (BAD_BG, RED)}.get(kind, PILLS["info"])
    lbl = QLabel("")
    lbl.setWordWrap(True)
    lbl.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:8px; padding:8px 10px; font-size:12px;")
    lbl.hide()
    return lbl


def ask_override(parent, team, me):
    """Ask for the override key before letting someone change who they are. True if it matched."""
    stored = team.settings.get("override_key") or ""
    if not stored:
        QMessageBox.information(
            parent, APP_TITLE,
            f"This Mac is set to {me}. Changing it needs the team's override key, and none has been "
            "set yet.\n\nAsk an admin to set one in Settings → Admins.")
        return False
    key, ok = QInputDialog.getText(parent, APP_TITLE,
                                   f"This Mac is set to {me}.\nEnter the override key to change it:",
                                   QLineEdit.Password)
    if not ok:
        return False
    if identity.check(key, stored):
        return True
    QMessageBox.warning(parent, APP_TITLE, "That isn't the override key.")
    return False


class TripDialog(QDialog):
    """Add or change one stretch of time off. `result` is (action, old, new)."""

    def __init__(self, parent, team, me, people, trip=None, person=None, start=None, end=None):
        super().__init__(parent)
        self.team, self.old = team, trip
        self.result_ = None
        self.setWindowTitle("Edit time off" if trip else "Add time off")
        self.setMinimumWidth(440)
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.addWidget(title("Edit time off" if trip else "Add time off", 18))

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignLeft)
        form.setVerticalSpacing(10)
        self.person = QComboBox()
        self.person.addItems(people)
        who = (trip or {}).get("person") or person or me
        if who in people:
            self.person.setCurrentText(who)
        self.person.setEnabled(len(people) > 1)
        form.addRow("Person", self.person)

        kinds = QWidget()
        kl = QHBoxLayout(kinds)
        kl.setContentsMargins(0, 0, 0, 0)
        kl.setSpacing(6)
        self.kind = QButtonGroup(self)
        for code, info in KINDS.items():
            b = QPushButton(info["label"])
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setProperty("code", code)
            self.kind.addButton(b)
            kl.addWidget(b)
            if code == (trip or {}).get("code", "V"):
                b.setChecked(True)
        kl.addStretch(1)
        form.addRow("Kind", kinds)

        dates = QHBoxLayout()
        self.start = QDateEdit(_qd((trip or {}).get("start") or start or model.today()))
        self.end = QDateEdit(_qd((trip or {}).get("end") or end or start or model.today()))
        for w in (self.start, self.end):
            w.setCalendarPopup(True)
            w.calendarWidget().setFirstDayOfWeek(Qt.Sunday)
            w.setDisplayFormat("ddd, MMM d, yyyy")
        dates.addWidget(self.start, 1)
        dates.addWidget(small("to", SUBTLE, 12))
        dates.addWidget(self.end, 1)
        form.addRow("Dates", dates)

        self.half = QCheckBox("Half day")
        self.half.setChecked(bool((trip or {}).get("half")))
        form.addRow("", self.half)
        self.note = QLineEdit((trip or {}).get("note", ""))
        self.note.setPlaceholderText("Optional, e.g. Banff trip, reachable on Slack")
        self.note.setMaxLength(120)
        form.addRow("Note", self.note)
        root.addLayout(form)

        self.info = _note("info")
        self.warn = _note("warn")
        self.err = _note("bad")
        for w in (self.info, self.warn, self.err):
            root.addWidget(w)

        buttons = QHBoxLayout()
        if trip:
            delete = QPushButton("Delete")
            delete.setObjectName("danger")
            delete.clicked.connect(self._delete)
            buttons.addWidget(delete)
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.save = QPushButton("Save")
        self.save.setObjectName("primary")
        self.save.setDefault(True)
        self.save.clicked.connect(self._save)
        buttons.addWidget(cancel)
        buttons.addWidget(self.save)
        root.addLayout(buttons)

        for sig in (self.start.dateChanged, self.end.dateChanged):
            sig.connect(self._check)
        self.start.dateChanged.connect(lambda d: self.end.setDate(d) if self.end.date() < d else None)
        self.kind.buttonClicked.connect(self._check)
        self.person.currentTextChanged.connect(self._check)
        self.half.toggled.connect(self._check)
        self._check()

    def values(self):
        code = self.kind.checkedButton().property("code")
        a, b = _iso(self.start.date()), _iso(self.end.date())
        return {"person": self.person.currentText(), "code": code, "start": a, "end": b,
                "half": self.half.isChecked() and a == b, "note": self.note.text().strip()}

    def _check(self, *_):
        v = self.values()
        self.half.setVisible(v["start"] == v["end"])
        h = self.team.holidays
        problem = ""
        if v["end"] < v["start"]:
            problem = "The last day is before the first."
        elif not any(model.workday(x, h) for x in model.days(v["start"], v["end"])):
            problem = "Those dates are all weekends or holidays, so there's nothing to mark."
        else:
            clash = self.team.overlaps_own(v["person"], v["start"], v["end"], ignore=self.old)
            if clash:
                problem = (f"{v['person'].split()[0]} already has {KINDS[clash['code']]['label'].lower()} "
                           f"{model.span(clash['start'], clash['end'])}. Change that one instead.")
        self.err.setText(problem)
        self.err.setVisible(bool(problem))
        self.save.setEnabled(not problem)
        if problem:
            self.info.hide()
            self.warn.hide()
            return
        first = next(x for x in model.days(v["start"], v["end"]) if model.workday(x, h))
        last = [x for x in model.days(v["start"], v["end"]) if model.workday(x, h)][-1]
        n = model.workdays(v, h)
        skipped = sum(1 for x in model.days(v["start"], v["end"]) if x in h)
        self.info.setText(f"{n:g} workday{'s' if n != 1 else ''}"
                          + (f" · {skipped} holiday{'s' if skipped != 1 else ''} not counted" if skipped else "")
                          + f" · back {model.short(model.next_workday(last, h))}"
                          + ("" if first == v["start"] else f" · starts {model.short(first)}"))
        self.info.show()
        days, who = self.team.clashes(v["person"], v["start"], v["end"], v["code"])
        self.warn.setText(f"Heads-up: on {days} workday{'s' if days != 1 else ''}, {self.team.thin} or more "
                          f"people would be out ({', '.join(who)}). You can still save." if days else "")
        self.warn.setVisible(bool(days))

    def _save(self):
        self.result_ = ("save", self.old, self.values())
        self.accept()

    def _delete(self):
        self.result_ = ("delete", self.old, None)
        self.accept()


class SetupDialog(QDialog):
    """First run, or Settings → Change: the sheet, the key, and which row is you.

    Each step checks itself before the next one opens, so nobody finishes setup
    with a link that doesn't work.
    """

    def __init__(self, parent, cfg):
        super().__init__(parent)
        self.cfg = dict(cfg)
        self.team = None
        self.pool = QThreadPool(self)
        self._task = None
        self.setWindowTitle(f"Set up {APP_TITLE}")
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setSpacing(12)
        root.addWidget(title(f"Welcome to {APP_TITLE}", 20))
        intro = small("Three things and you're in. Your manager can send you the sheet link and the key file.",
                      SUBTLE, 13)
        intro.setWordWrap(True)
        root.addWidget(intro)

        root.addWidget(title("1  ·  The team's Google Sheet", 14))
        self.url = QLineEdit(self.cfg.get("sheet_url", ""))
        self.url.setPlaceholderText("Paste the link from the browser's address bar")
        root.addWidget(self.url)

        root.addWidget(title("2  ·  The key file", 14))
        row = QHBoxLayout()
        self.key = config.found_key()
        self.key_label = small("", SUBTLE, 12)
        self.key_label.setWordWrap(True)
        choose = QPushButton("Choose key file…")
        choose.clicked.connect(self._choose)
        row.addWidget(self.key_label, 1)
        row.addWidget(choose)
        root.addLayout(row)
        self._show_key()

        self.connect_btn = QPushButton("Connect")
        self.connect_btn.setObjectName("primary")
        self.connect_btn.clicked.connect(self._connect)
        root.addWidget(self.connect_btn, 0, Qt.AlignLeft)
        self.status = _note("info")
        root.addWidget(self.status)

        self.step3 = QWidget()
        s3 = QVBoxLayout(self.step3)
        s3.setContentsMargins(0, 0, 0, 0)
        s3.addWidget(title("3  ·  Which one is you?", 14))
        s3.addWidget(small("Only you and a manager can change your time off. Everyone sees the whole team.",
                           MUTED, 12))
        s3.addWidget(small("Once you pick, your name stays set on this Mac.", MUTED, 12))
        pick = QHBoxLayout()
        self.me = QComboBox()
        pick.addWidget(self.me, 1)
        self.unlock = QPushButton("Not you? Unlock…")
        self.unlock.setObjectName("link")
        self.unlock.clicked.connect(self._unlock)
        pick.addWidget(self.unlock)
        s3.addLayout(pick)
        self.lock_note = small("", SUBTLE, 12)
        s3.addWidget(self.lock_note)
        self.add_me = QPushButton("Not on the list? Add yourself")
        self.add_me.setObjectName("link")
        self.add_me.clicked.connect(self._show_new)
        s3.addWidget(self.add_me, 0, Qt.AlignLeft)
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText("Your full name, as the team knows you")
        self.new_name.textChanged.connect(lambda t: self.me.setEnabled(not t.strip() and not self._locked))
        self.new_name.hide()
        s3.addWidget(self.new_name)
        self.new_note = small("You'll be added with no team. A manager or admin puts you on one.", SUBTLE, 12)
        self.new_note.hide()
        s3.addWidget(self.new_note)
        self._locked = False
        self._sheet = None
        self.step3.hide()
        root.addWidget(self.step3)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        self.done_btn = QPushButton("Start")
        self.done_btn.setObjectName("primary")
        self.done_btn.setEnabled(False)
        self.done_btn.clicked.connect(self._finish)
        buttons.addWidget(cancel)
        buttons.addWidget(self.done_btn)
        root.addLayout(buttons)

    def _show_key(self):
        if not self.key:
            self.key_label.setText("No key file yet. It's a small .json file.")
            return
        email = sheet.service_account_email(self.key)
        where = ("already set up" if self.key == config.CREDS_FILE else
                 "from The Armoury" if self.key in config.OTHER_KEYS else os.path.basename(self.key))
        self.key_label.setText(f"Using {email or 'a key file'} ({where})")

    def _choose(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choose the key file", os.path.expanduser("~/Downloads"),
                                              "Key file (*.json)")
        if not path:
            return
        if not sheet.service_account_email(path):
            self.status.setText("That file isn't a Google key file. It should be the .json your manager sent.")
            self.status.setStyleSheet(self.status.styleSheet().replace(PILLS["info"][0], BAD_BG))
            self.status.show()
            return
        self.key = path
        self._show_key()

    def _connect(self):
        url, key = self.url.text().strip(), self.key
        if not sheet.sheet_id_from(url):
            self._say("That doesn't look like a Google Sheet link.", bad=True)
            return
        if not key:
            self._say("Choose the key file first.", bad=True)
            return
        self.connect_btn.setEnabled(False)
        self._say("Connecting to the sheet…")

        def work():
            s = sheet.Sheet(url, key)
            self._sheet = s
            return s.load()

        self._task = Task(work)
        self._task.signals.done.connect(self._connected)
        self._task.signals.failed.connect(lambda e: (self._say(sheet.describe_error(e, key), bad=True),
                                                     self.connect_btn.setEnabled(True)))
        self.pool.start(self._task)

    def _connected(self, team):
        self.connect_btn.setEnabled(True)
        self.team = team
        if not team.names():
            self._say("Connected, but the sheet has no year tabs with names yet.", bad=True)
            return
        self._say(f"Connected. {len(team.names())} people, {len(team.trips)} stretches of time off.")
        self.me.clear()
        self.me.addItems(team.names())
        guess = self.cfg.get("me") or ""
        if guess in team.names():
            self.me.setCurrentText(guess)
        self._set_locked(identity.locked(self.cfg, team))
        self.step3.show()
        self.done_btn.setEnabled(True)
        self.adjustSize()

    def _set_locked(self, locked):
        self._locked = locked
        self.me.setEnabled(not locked)
        self.unlock.setVisible(locked)
        self.add_me.setVisible(not locked and self.new_name.isHidden())
        self.lock_note.setText(f"This Mac is set to {self.cfg.get('me')}." if locked else "")
        self.lock_note.setVisible(locked)

    def _unlock(self):
        if ask_override(self, self.team, self.cfg.get("me")):
            self._set_locked(False)

    def _show_new(self):
        self.add_me.hide()
        self.new_name.show()
        self.new_note.show()
        self.new_name.setFocus()
        self.adjustSize()

    def _say(self, text, bad=False):
        bg, fg = (BAD_BG, RED) if bad else PILLS["info"]
        self.status.setStyleSheet(f"background:{bg}; color:{fg}; border-radius:8px; padding:8px 10px; "
                                  "font-size:12px;")
        self.status.setText(text)
        self.status.show()

    def _finish(self):
        new = " ".join(self.new_name.text().split())
        if new and len(new) < 2:
            self._say("Type your full name.", bad=True)
            return
        existing = self.team.person(new) if new else None
        if existing:                              # already there, maybe typed in another case
            new, self.me_name = "", existing["name"]
        else:
            self.me_name = new or self.me.currentText()
        if not new:
            self._save_and_close()
            return
        # add a row for them first, so the app opens with them on the sheet
        self.done_btn.setEnabled(False)
        self._say(f"Adding {new} to the sheet…")
        people = [dict(p) for p in self.team.people] + [
            {"name": new, "team": "", "allowance": None, "manager": False}]
        s = self._sheet

        def work():
            return s.save_people(people)

        self._task = Task(work)
        self._task.signals.done.connect(lambda team: (setattr(self, "team", team), self._save_and_close()))
        self._task.signals.failed.connect(lambda e: (self._say(sheet.describe_error(e, self.key), bad=True),
                                                     self.done_btn.setEnabled(True)))
        self.pool.start(self._task)

    def _save_and_close(self):
        config.install_key(self.key)
        self.cfg.update(sheet_url=self.url.text().strip(), me=self.me_name)
        config.save(self.cfg)
        self.accept()
