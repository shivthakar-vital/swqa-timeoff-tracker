"""
Settings: the connection, who you are, and, for managers, the team, holidays and
rules. Everyone sees all of it; only managers can change the shared parts.
"""

import os

from PyQt5.QtWidgets import (
    QApplication, QCheckBox, QPlainTextEdit, QComboBox, QDateEdit, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QSpinBox, QVBoxLayout)
from PyQt5.QtCore import QDate, Qt, QUrl
from PyQt5.QtGui import QDesktopServices

from app_info import APP_VERSION, REPO
from data import config, identity, model, sheet
from ui.common import Card, clear, hline, pill, small
from ui.dialogs import ask_override
from ui.pages import Page
from ui.theme import INK, MUTED, SUBTLE


class SettingsPage(Page):
    def __init__(self, win):
        super().__init__(win, "Settings")
        self.header.set_sub("This Mac's connection, and the team's shared settings.")

        # connection
        change = QPushButton("Change…")
        change.clicked.connect(win.run_setup)
        self.conn = Card("The sheet", "", right=[change])
        self.conn_status = small("", SUBTLE, 12)
        self.conn_status.setWordWrap(True)
        self.conn.body.addWidget(self.conn_status)
        links = QHBoxLayout()
        open_sheet = QPushButton("Open the sheet")
        open_sheet.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(win.cfg.get("sheet_url", ""))))
        links.addWidget(open_sheet)
        links.addStretch(1)
        self.conn.body.addLayout(links)
        self.col.addWidget(self.conn)

        # who you are
        self.you = Card("You", "Which row in the sheet is you. You can change your own time off; "
                        "managers can change anyone's. Once set, changing it needs the override key.")
        row = QHBoxLayout()
        self.me = QComboBox()
        self.me.activated.connect(self._set_me)
        row.addWidget(self.me)
        self.role = pill("Member")
        row.addWidget(self.role)
        self.change_me = QPushButton("Change…")
        self.change_me.setObjectName("link")
        self.change_me.clicked.connect(self._unlock_me)
        row.addWidget(self.change_me)
        row.addStretch(1)
        self.you.body.addLayout(row)
        self.bootstrap = QPushButton("I'm the manager")
        self.bootstrap.clicked.connect(win.make_me_manager)
        self.boot_note = small("Nobody is a manager yet. The first manager can then add others under Team.",
                               SUBTLE, 12)
        self.you.body.addWidget(self.boot_note)
        self.you.body.addWidget(self.bootstrap)
        self.col.addWidget(self.you)

        # team
        self.save_team = QPushButton("Save changes")
        self.save_team.setObjectName("primary")
        self.save_team.clicked.connect(self._save_team)
        self.team_card = Card("Team", "Grouped by team. A team with a manager shows just them; open it to see everyone. "
                              "Days per year is optional; leave it blank to not track an allowance.",
                              right=[self.save_team])
        self.team_grid = QGridLayout()
        self.team_grid.setHorizontalSpacing(10)
        self.team_grid.setVerticalSpacing(6)
        self.team_card.body.addLayout(self.team_grid)
        add = QHBoxLayout()
        self.new_name = QLineEdit()
        self.new_name.setPlaceholderText("New teammate's name")
        self.new_btn = QPushButton("Add person")
        self.new_btn.clicked.connect(self._add_person)
        add.addWidget(self.new_name, 1)
        add.addWidget(self.new_btn)
        self.team_card.body.addLayout(add)
        self.col.addWidget(self.team_card)

        # holidays
        self.hol_card = Card("Holidays", "Every row gets an H on these days, and they never count as days off. "
                             "For a closure, pick a range: weekends in it are skipped.")
        self.hol_rows = QVBoxLayout()
        self.hol_card.body.addLayout(self.hol_rows)
        hrow = QHBoxLayout()
        self.hol_date = QDateEdit(QDate.currentDate())
        self.hol_end = QDateEdit(QDate.currentDate())
        for w in (self.hol_date, self.hol_end):
            w.setCalendarPopup(True)
            w.calendarWidget().setFirstDayOfWeek(Qt.Sunday)
            w.setDisplayFormat("ddd, MMM d, yyyy")
        # moving the start drags the end along, so a one-day holiday is one pick
        self._hol_start = self.hol_date.date()
        self.hol_date.dateChanged.connect(self._hol_start_moved)
        self.hol_name = QLineEdit()
        self.hol_name.setPlaceholderText("Name, e.g. Family Day")
        self.hol_btn = QPushButton("Add holiday")
        self.hol_btn.clicked.connect(self._add_holiday)
        hrow.addWidget(self.hol_date)
        hrow.addWidget(QLabel("to"))
        hrow.addWidget(self.hol_end)
        hrow.addWidget(self.hol_name, 1)
        hrow.addWidget(self.hol_btn)
        self.hol_card.body.addLayout(hrow)
        self.col.addWidget(self.hol_card)

        # rules
        self.rules_save = QPushButton("Save")
        self.rules_save.clicked.connect(self._save_rules)
        self.rules = Card("Rules", "", right=[self.rules_save])
        grid = QGridLayout()
        self.thin = QSpinBox()
        self.thin.setRange(1, 20)
        self.allow = QDoubleSpinBox()
        self.allow.setRange(0, 60)
        self.allow.setDecimals(1)
        self.allow.setSpecialValueText("Not tracked")
        grid.addWidget(QLabel("Flag a thin crew when this many are out"), 0, 0)
        grid.addWidget(self.thin, 0, 1)
        grid.addWidget(QLabel("Default days per year"), 1, 0)
        grid.addWidget(self.allow, 1, 1)
        grid.setColumnStretch(2, 1)
        self.rules.body.addLayout(grid)
        self.col.addWidget(self.rules)

        # admins
        self.admins_save = QPushButton("Save")
        self.admins_save.clicked.connect(self._save_admins)
        self.admins_card = Card("Admins", "Admins can change everything a manager can, but aren't the "
                                "team's manager. Meant for whoever looks after the app. Only admins "
                                "can change this list.", right=[self.admins_save])
        self.admins = QLineEdit()
        self.admins.setPlaceholderText("Names, separated by commas")
        self.admins_card.body.addWidget(self.admins)
        self.admins_note = small("", SUBTLE, 12)
        self.admins_note.setWordWrap(True)
        self.admins_card.body.addWidget(self.admins_note)
        self.admins_card.body.addWidget(hline())
        okey = QHBoxLayout()
        okey_text = QVBoxLayout()
        okey_text.setSpacing(2)
        okey_text.addWidget(small("Override key", INK, 13))
        self.okey_note = small("", SUBTLE, 12)
        self.okey_note.setWordWrap(True)
        okey_text.addWidget(self.okey_note)
        okey.addLayout(okey_text, 1)
        self.okey = QLineEdit()
        self.okey.setEchoMode(QLineEdit.Password)
        self.okey.setPlaceholderText("New override key")
        self.okey.setMaximumWidth(220)
        self.okey_btn = QPushButton("Set key")
        self.okey_btn.clicked.connect(self._set_override)
        okey.addWidget(self.okey)
        okey.addWidget(self.okey_btn)
        self.admins_card.body.addLayout(okey)
        self.col.addWidget(self.admins_card)

        # updates
        self.updates = Card("Updates", f"You have v{APP_VERSION}.")
        urow = QHBoxLayout()
        self.auto = QCheckBox("Update automatically: installs when you switch away, and reopens where you were")
        self.auto.setChecked(win.auto_update())
        self.auto.toggled.connect(win.set_auto_update)
        check = QPushButton("Check now")
        check.clicked.connect(lambda: win.check_for_update(manual=True))
        urow.addWidget(self.auto)
        urow.addStretch(1)
        urow.addWidget(check)
        self.updates.body.addLayout(urow)
        self.update_note = small("", SUBTLE, 12)
        self.updates.body.addWidget(self.update_note)
        self.col.addWidget(self.updates)

        # slack
        guide = QPushButton("How to set it up")
        guide.clicked.connect(lambda: QDesktopServices.openUrl(
            QUrl(f"https://github.com/{REPO}#slack-reminders")))
        copy = QPushButton("Copy message")
        copy.clicked.connect(self._copy_digest)
        slack = Card("Slack reminders", "Every Monday morning the sheet itself posts who is out that week and "
                     "who leaves the week after. It runs inside the Google Sheet, so it works even when "
                     "nobody has the app open. Below is what the next post will say.",
                     right=[guide, copy])
        self.digest = QPlainTextEdit()
        self.digest.setReadOnly(True)
        self.digest.setMinimumHeight(170)
        self.digest.setStyleSheet("font-family: Menlo, monospace; font-size: 12px; background:#F7F5EF; "
                                  "border:1px solid #E5E3DD; border-radius:8px; padding:8px;")
        slack.body.addWidget(self.digest)
        self.col.addWidget(slack)
        self.col.addStretch(1)
        self._rows = []
        self._open_teams = set()
        self._unlocked = False

    def set_update_note(self, text):
        self.update_note.setText(text)

    # ── refresh ───────────────────────────────────────────────────────────────

    def refresh(self):
        win, team = self.win, self.win.team
        email = sheet.service_account_email(config.CREDS_FILE)
        self.conn_status.setText(f"{win.sync_text}\nKey: {email or 'none'}")
        self.me.clear()
        self.me.addItems(team.names())
        self.me.setCurrentText(win.me)
        locked = identity.locked(win.cfg, team) and not self._unlocked
        self.me.setEnabled(not locked)
        self.change_me.setVisible(locked)
        manager = team.can_manage(win.me)
        admin = team.is_admin(win.me)
        self.role.setText("Admin" if admin else "Manager" if manager else "Member")
        nobody = not any(p.get("manager") for p in team.people)
        self.bootstrap.setVisible(nobody and bool(win.me))
        self.boot_note.setVisible(nobody)

        clear(self.team_grid)
        self._rows = []
        for c, h in enumerate(["Name", "Team", "Days per year", "Manager", ""]):
            self.team_grid.addWidget(small(h, MUTED, 11), 0, c)
        # Build every row in sheet order (that order is what keeps each
        # person's colour), then lay them out grouped by team.
        groups = {}
        for p in team.people:
            name, grp = QLineEdit(p["name"]), QLineEdit(p.get("team") or "")
            days = QLineEdit("" if p.get("allowance") in (None, "") else f"{p['allowance']:g}")
            days.setPlaceholderText("—")
            days.setMaximumWidth(90)
            boss = QCheckBox()
            boss.setChecked(bool(p.get("manager")))
            remove = QPushButton("Remove")
            remove.setObjectName("link")
            row = {"orig": p["name"], "name": name, "team": grp, "days": days, "manager": boss,
                   "remove": remove, "gone": False, "widgets": (name, grp, days, boss, remove)}
            remove.clicked.connect(lambda _, r=row: self._toggle_remove(r))
            for w in row["widgets"]:
                w.setEnabled(manager)
            self._rows.append(row)
            groups.setdefault(p.get("team") or "", []).append((row, bool(p.get("manager"))))

        # A team with a manager shows just its manager; the rest fold away
        # behind "Show N teammates". A team with no manager shows everyone.
        r = 1
        for key, members in groups.items():
            bosses = [m for m, is_boss in members if is_boss]
            others = [m for m, is_boss in members if not is_boss]
            head = QHBoxLayout()
            head.setSpacing(12)
            head.setContentsMargins(0, 10 if r > 1 else 2, 0, 0)
            label = small(f"{key or 'No team'}  ·  {len(members)} {'person' if len(members) == 1 else 'people'}",
                          INK, 12)
            label.setStyleSheet(label.styleSheet() + "font-weight:600;")
            head.addWidget(label)
            if bosses and others:
                toggle = QPushButton()
                toggle.setObjectName("link")
                toggle.clicked.connect(lambda _, k=key, o=others, t=toggle: self._toggle_team(k, o, t))
                head.addWidget(toggle)
            elif not bosses:
                head.addWidget(small("No manager yet, so everyone is listed.", SUBTLE, 11))
            head.addStretch(1)
            self.team_grid.addLayout(head, r, 0, 1, 5)
            r += 1
            for m in bosses + others:
                for c, w in enumerate(m["widgets"]):
                    self.team_grid.addWidget(w, r, c)
                r += 1
            if bosses and others:
                self._show_team(key, others, toggle, key in self._open_teams)
        self.team_grid.setColumnStretch(0, 2)
        self.team_grid.setColumnStretch(1, 1)
        for w in (self.save_team, self.new_name, self.new_btn, self.hol_date, self.hol_end, self.hol_name,
                  self.hol_btn,
                  self.rules_save, self.thin, self.allow):
            w.setEnabled(manager)

        names = team.settings.get("admins") or []
        self.admins.setText(", ".join(names))
        self.admins.setEnabled(admin)
        self.admins_save.setEnabled(admin)
        self.admins_note.setText(
            "" if admin else
            "No admins yet. Add one by hand: in the sheet's Expedition tab, put admins under Setting "
            "and the names under Value." if not names else "Only an admin can change this.")
        self.admins_note.setVisible(bool(self.admins_note.text()))
        has_key = bool(team.settings.get("override_key"))
        self.okey_note.setText(
            ("A key is set. " if has_key else "No key yet, so nobody can change their name once it's set. ")
            + "People need it to change which name is theirs on a Mac. Only a scrambled copy is kept "
              "in the sheet, so write it down somewhere safe.")
        self.okey.setEnabled(admin)
        self.okey_btn.setEnabled(admin)
        self.okey_btn.setText("Change key" if has_key else "Set key")

        clear(self.hol_rows)
        for first, last, name, days in model.holiday_runs(team.holidays):
            if last < f"{int(model.today()[:4]) - 1}-01-01":
                continue
            row = QHBoxLayout()
            when = (model.short(first) + f", {first[:4]}" if first == last else
                    f"{model.span(first, last)}, {last[:4]}")
            d = QLabel(when)
            d.setStyleSheet("font-weight:600;")
            d.setMinimumWidth(190)
            row.addWidget(d)
            row.addWidget(QLabel(name + (f"  ·  {len(days)} workdays" if len(days) > 1 else "")), 1)
            rm = QPushButton("Remove")
            rm.setObjectName("link")
            rm.setEnabled(manager)
            rm.clicked.connect(lambda _, x=days, n=name: win.set_holidays(x, n, False))
            row.addWidget(rm)
            self.hol_rows.addLayout(row)
        if not team.holidays:
            self.hol_rows.addWidget(small("No holidays yet.", SUBTLE, 12))

        self.digest.setPlainText(team.digest())
        self.thin.setValue(team.thin)
        self.allow.setValue(float(team.settings.get("allowance") or 0))

    # ── actions ───────────────────────────────────────────────────────────────

    def _copy_digest(self):
        QApplication.clipboard().setText(self.digest.toPlainText())
        self.win.toast.show_message("Copied. Paste it into Slack.")

    def _unlock_me(self):
        if ask_override(self, self.win.team, self.win.me):
            self._unlocked = True               # for one change; picking a name locks it again
            self.me.setEnabled(True)
            self.change_me.hide()
            self.me.showPopup()

    def _set_me(self):
        name = self.me.currentText()
        self._unlocked = False
        if name and name != self.win.me:
            self.win.set_me(name)
        else:
            self.refresh()

    def _set_override(self):
        key = self.okey.text()
        if len(key) < 6:
            self.win.toast.show_message("Use at least 6 characters.")
            return
        self.okey.clear()
        self.win.save_override_key(identity.make_hash(key))

    def _toggle_team(self, key, others, toggle):
        self._show_team(key, others, toggle, key not in self._open_teams)

    def _show_team(self, key, others, toggle, show):
        """Fold a team's non-managers away, or open them up. Hidden rows still save."""
        (self._open_teams.add if show else self._open_teams.discard)(key)
        for row in others:
            for w in row["widgets"]:
                w.setVisible(show)
        n = len(others)
        toggle.setText("Hide teammates" if show else f"Show {n} teammate{'s' if n != 1 else ''}")

    def _toggle_remove(self, row):
        row["gone"] = not row["gone"]
        row["remove"].setText("Undo" if row["gone"] else "Remove")
        for k in ("name", "team", "days"):
            row[k].setStyleSheet("text-decoration: line-through; color:#B4B2AC;" if row["gone"] else "")

    def _people(self):
        people, renames = [], []
        for r in self._rows:
            if r["gone"]:
                continue
            name = r["name"].text().strip() or r["orig"]
            if name != r["orig"]:
                renames.append((r["orig"], name))
            try:
                days = float(r["days"].text()) if r["days"].text().strip() else None
            except ValueError:
                days = None
            people.append({"name": name, "team": r["team"].text().strip(), "allowance": days,
                           "manager": r["manager"].isChecked()})
        return people, renames

    def _save_team(self):
        people, renames = self._people()
        if not any(p["manager"] for p in people) and not self.win.team.settings.get("admins"):
            self.win.toast.show_message("Keep at least one manager.")
            return
        gone = [r["orig"] for r in self._rows if r["gone"]]
        self.win.save_people(people, renames=renames,
                             note=(f"Removed {', '.join(gone)}. Their rows are gone from this year's tab on."
                                   if gone else "Team saved."))

    def _add_person(self):
        name = self.new_name.text().strip()
        if not name:
            return
        if self.win.team.person(name):
            self.win.toast.show_message(f"{name} is already on the team.")
            return
        people, renames = self._people()
        people.append({"name": name, "team": "", "allowance": None, "manager": False})
        self.new_name.clear()
        self.win.save_people(people, renames=renames, note=f"Added {name}.")

    def _hol_start_moved(self, new):
        if self.hol_end.date() == self._hol_start or self.hol_end.date() < new:
            self.hol_end.setDate(new)
        self._hol_start = new

    def _add_holiday(self):
        iso = lambda d: f"{d.year():04d}-{d.month():02d}-{d.day():02d}"
        first, last = iso(self.hol_date.date()), iso(self.hol_end.date())
        if last < first:
            self.win.toast.show_message("The end is before the start.")
            return
        days = [x for x in model.days(first, last) if not model.weekend(x)]
        if not days:
            self.win.toast.show_message("That's all weekend. Holidays go on workdays.")
            return
        if len(days) > 40:
            self.win.toast.show_message("That's more than 40 workdays. Check the dates.")
            return
        self.win.set_holidays(days, self.hol_name.text().strip() or "Holiday", True)
        self.hol_name.clear()

    def _save_admins(self):
        names, seen = [], set()
        for n in self.admins.text().split(","):
            n = n.strip()
            if n and n.lower() not in seen:
                seen.add(n.lower())
                names.append(n)
        if self.win.me.strip().lower() not in seen:
            self.win.toast.show_message("You can't remove yourself. Ask another admin, or edit the sheet.")
            return
        self.win.save_admins(names)

    def _save_rules(self):
        allowance = self.allow.value() or None
        if allowance is not None and float(allowance).is_integer():
            allowance = int(allowance)
        people, renames = self._people()
        self.win.save_people(people, settings={"thin_crew": self.thin.value(), "allowance": allowance},
                             renames=renames, note="Rules saved.")
