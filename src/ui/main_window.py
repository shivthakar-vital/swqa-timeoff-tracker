"""
The main window: the sidebar, the pages, and what they share — the team as the
sheet last said, who you are, writing changes back, and update checks.

Every Google call runs off the UI thread. Reads go on one pool and writes on a
single-threaded one, so two quick edits land in the order they were made.
"""

import time
from datetime import datetime

from PyQt5.QtWidgets import (QApplication, QDialog, QHBoxLayout, QMainWindow, QMessageBox,
                             QStackedWidget, QVBoxLayout, QWidget)
from PyQt5.QtCore import QByteArray, QThreadPool, QTimer

from app_info import APP_TITLE, APP_VERSION, INSTALL_CMD, REFRESH_MS
from data import config, model, sheet
from ui import updates as ota
from ui.common import Task
from ui.dialogs import SetupDialog, TripDialog
from ui.pages import CalendarPage, MinePage, ReportsPage, TimelinePage, YearPage
from ui.settings_page import SettingsPage
from ui.theme import person_color
from ui.widgets import Sidebar, Toast


class MainWindow(QMainWindow):
    PAGES = ["timeline", "calendar", "year", "reports", "mine", "settings"]

    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1320, 860)
        self.setMinimumSize(1080, 700)

        self.cfg = config.load()
        self.team = model.Team()
        self.sheet = None
        self.sync_text = "Not connected yet."
        self.pool = QThreadPool(self)
        self.write_pool = QThreadPool(self)
        self.write_pool.setMaxThreadCount(1)
        self.net_pool = QThreadPool(self)
        self._tasks = set()
        self._loading = False
        self._writes = 0

        self.latest_tag, self.latest_notes, self.latest_asset = "", "", ""
        self._staged = None
        self._asking = self._updating = False
        self._snooze_until = 0.0

        self._build_ui()
        ota.tidy_after_update()
        self._resume_after_update()

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.reload)
        self.refresh_timer.start(REFRESH_MS)
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(lambda: self.check_for_update(manual=False))
        self.update_timer.start(3600 * 1000)
        self.ota_timer = QTimer(self)
        self.ota_timer.timeout.connect(self._offer_update)
        self.ota_timer.start(5 * 60 * 1000)
        QTimer.singleShot(1500, lambda: self.check_for_update(manual=False))
        QTimer.singleShot(200, self._start)

    # ── layout ────────────────────────────────────────────────────────────────

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.sidebar = Sidebar()
        self.sidebar.navigate.connect(self.show_page)
        self.sidebar.install_update.connect(lambda: self._offer_update(force=True))
        row.addWidget(self.sidebar)
        self.content = QWidget()
        self.content.setObjectName("content")
        col = QVBoxLayout(self.content)
        col.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        col.addWidget(self.stack)
        row.addWidget(self.content, 1)
        self.pages = {"timeline": TimelinePage(self), "calendar": CalendarPage(self),
                      "year": YearPage(self), "reports": ReportsPage(self), "mine": MinePage(self),
                      "settings": SettingsPage(self)}
        for key in self.PAGES:
            self.stack.addWidget(self.pages[key])
        self.toast = Toast(self.content)

    def current_page(self):
        current = self.stack.currentWidget()
        return next((k for k, p in self.pages.items() if p is current), "timeline")

    def show_page(self, key):
        key = key if key in self.pages else "timeline"
        self.sidebar.select(key)
        self.stack.setCurrentWidget(self.pages[key])
        self.pages[key].refresh()
        if self.cfg.get("page") != key:
            self.cfg["page"] = key
            self.save_cfg()

    def open_month(self, first):
        self.pages["calendar"].first = first
        self.show_page("calendar")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.toast.isVisible():
            self.toast.show_message(self.toast.text(), self.toast.timer.remainingTime())

    def save_cfg(self):
        config.save(self.cfg)

    # ── who may do what ───────────────────────────────────────────────────────

    @property
    def me(self):
        return self.cfg.get("me", "")

    def set_me(self, name):
        self.cfg["me"] = name
        self.save_cfg()
        self._refresh_all()
        self.toast.show_message(f"You're {name} on this Mac.")

    def can_edit(self, name):
        if not self.sheet or not self.me:
            return False
        return name.strip().lower() == self.me.strip().lower() or self.team.can_manage(self.me)

    def colour(self, name):
        names = [n.lower() for n in self.team.names()]
        key = (name or "").lower()
        return person_color(names.index(key) if key in names else len(names))

    # ── the sheet ─────────────────────────────────────────────────────────────

    def _start(self):
        if not config.ready(self.cfg):
            self.run_setup(first=True)
        else:
            self.connect_sheet()

    def run_setup(self, first=False):
        dlg = SetupDialog(self, self.cfg)
        if dlg.exec_() == QDialog.Accepted:
            self.cfg = config.load()
            if dlg.team is not None:
                self.team = dlg.team
            self.connect_sheet()
        elif first:
            self.sidebar.set_state("Not set up", "Open Settings to connect to the team's sheet.")
            self.sync_text = "Not set up yet. Press Change… to connect."
            self._refresh_all()

    def _run(self, fn, on_done, on_error=None, pool=None):
        task = Task(fn)

        def finished(result):
            self._tasks.discard(task)
            on_done(result)

        def failed(exc):
            self._tasks.discard(task)
            (on_error or self._failed)(exc)

        task.signals.done.connect(finished)
        task.signals.failed.connect(failed)
        self._tasks.add(task)
        (pool or self.pool).start(task)

    def _failed(self, exc):
        msg = sheet.describe_error(exc, config.CREDS_FILE)
        self.sidebar.set_state("Couldn't reach the sheet", msg.split("\n")[0], "#FFD7D2")
        self.sync_text = msg
        self.toast.show_message(msg.split("\n")[0], 7000)
        self._loading = False
        self._refresh_all()

    def connect_sheet(self):
        self.sidebar.set_state("Connecting…", "")
        url = self.cfg.get("sheet_url", "")

        def work():
            s = sheet.Sheet(url, config.CREDS_FILE)
            s.load()
            return s

        def done(s):
            self.sheet = s
            self._loaded(s.team)

        self._loading = True
        self._run(work, done)

    def reload(self):
        """Pull the sheet again; skipped while a write is on its way."""
        if not self.sheet or self._loading or self._writes:
            return
        self._loading = True
        self._run(self.sheet.load, self._loaded)

    def _loaded(self, team):
        self._loading = False
        self.team = team
        stamp = datetime.now().strftime("%-I:%M %p")
        self.sidebar.set_state("● Google Sheets · synced", f"Last checked {stamp}")
        self.sync_text = f"Connected. {len(team.names())} people. Last checked {stamp}."
        if self.me and not team.person(self.me):
            self.sidebar.set_state("Who are you?", f"{self.me} isn't in the sheet any more. "
                                                  "Pick your name in Settings.", "#FFE3A3")
        self._refresh_all()

    def _refresh_all(self):
        h = self.team.holidays
        today = model.today()
        rows = [(self.colour(t["person"]), t["person"], model.short(model.next_workday(t["end"], h)))
                for t in sorted(self.team.out_on(today), key=lambda t: t["person"])]
        self.sidebar.set_out_today("Out today" + (f" · {h[today]}" if today in h else ""), rows)
        page = self.stack.currentWidget()
        if page is not None:
            page.refresh()

    def _write(self, fn, note):
        """Run a change against the sheet, then show what the sheet says now."""
        if not self.sheet:
            self.toast.show_message("Not connected to the sheet yet.")
            return
        self._writes += 1
        self.sidebar.set_state("Saving…", "")

        def done(team):
            self._writes -= 1
            self._loaded(team)
            self.toast.show_message(note)

        def failed(exc):
            self._writes -= 1
            self._failed(exc)
            QMessageBox.warning(self, APP_TITLE, "That change wasn't saved.\n\n"
                                + sheet.describe_error(exc, config.CREDS_FILE))

        self._run(fn, done, failed, pool=self.write_pool)

    # ── time off ──────────────────────────────────────────────────────────────

    def _editable_people(self):
        if self.team.can_manage(self.me):
            return self.team.names()
        return [self.me] if self.team.person(self.me) else []

    def add_trip(self, person=None, start=None, end=None):
        people = self._editable_people()
        if not people:
            self.toast.show_message("Pick your name in Settings first.")
            return
        person = person if person in people else (self.me if self.me in people else people[0])
        self._open_editor(None, person, start, end)

    def edit_trip(self, trip):
        if not self.can_edit(trip["person"]):
            k = model.KINDS[trip["code"]]["label"]
            self.toast.show_message(f"{trip['person']}: {k.lower()} {model.span(trip['start'], trip['end'])}"
                                    + (f" · {trip['note']}" if trip.get("note") else ""))
            return
        self._open_editor(trip, trip["person"])

    def _open_editor(self, trip, person, start=None, end=None):
        dlg = TripDialog(self, self.team, self.me, self._editable_people(), trip, person, start, end)
        if dlg.exec_() != QDialog.Accepted or not dlg.result_:
            return
        action, old, new = dlg.result_
        if action == "delete":
            note = f"Deleted {model.span(old['start'], old['end'])} for {old['person']}."
            self._write(lambda: self.sheet.save_trip(old["person"], old, None), note)
            return
        label = model.KINDS[new["code"]]["label"].lower()
        note = f"Saved {label} {model.span(new['start'], new['end'])} for {new['person']}."
        if old and old["person"] != new["person"]:
            def move():
                self.sheet.save_trip(old["person"], old, None)
                return self.sheet.save_trip(new["person"], None, new)
            self._write(move, note)
        else:
            self._write(lambda: self.sheet.save_trip(new["person"], old, new), note)

    # ── shared settings (managers) ────────────────────────────────────────────

    def save_people(self, people, settings=None, renames=(), note="Saved."):
        if renames and any(old.lower() == self.me.lower() for old, _ in renames):
            new = next(n for o, n in renames if o.lower() == self.me.lower())
            self.cfg["me"] = new
            self.save_cfg()
        self._write(lambda: self.sheet.save_people(people, settings, renames), note)

    def set_holidays(self, days, name, on):
        if len(days) == 1:
            return self.set_holiday(days[0], name, on)
        span = model.span(days[0], days[-1])
        note = (f"Added {name}, {span} ({len(days)} workdays)." if on else f"Removed {name}, {span}.")
        self._write(lambda: self.sheet.set_holidays(days, name, on), note)

    def set_holiday(self, day, name, on):
        note = (f"Added {name} on {model.short(day)}." if on else f"Removed the holiday on {model.short(day)}.")
        self._write(lambda: self.sheet.set_holiday(day, name, on), note)

    def save_admins(self, admins):
        people = [dict(p) for p in self.team.people]
        self._write(lambda: self.sheet.save_people(people, settings={"admins": admins}),
                    "Admins saved." if admins else "Admins cleared.")

    def make_me_manager(self):
        if any(p.get("manager") for p in self.team.people) or not self.team.person(self.me):
            return
        people = [dict(p, manager=p["name"].lower() == self.me.lower()) for p in self.team.people]
        self._write(lambda: self.sheet.save_people(people), "You're the manager now.")

    # ── updates ───────────────────────────────────────────────────────────────
    #
    # The same shape as The Lore Keeper and The Armoury: check on launch and
    # hourly, download in the background, then ask. Nothing is installed
    # without someone pressing the button.

    def auto_update(self):
        return bool(self.cfg.get("auto_update", True))

    def set_auto_update(self, on):
        self.cfg["auto_update"] = bool(on)
        self.save_cfg()
        if on:
            self.check_for_update(manual=False)

    def check_for_update(self, manual=False):
        settings = self.pages["settings"]
        if manual:
            settings.set_update_note("Checking…")
        elif not self.auto_update():
            return

        def done(result):
            tag, notes, asset, error = result
            self.latest_tag, self.latest_notes, self.latest_asset = tag, notes, asset
            if error:
                settings.set_update_note(error)
                if manual:
                    QMessageBox.information(self, APP_TITLE, error)
                return
            if not ota.is_newer(tag):
                self.sidebar.show_update("")
                if tag and ota.version_newer(APP_VERSION, tag):
                    settings.set_update_note(f"This is v{APP_VERSION}; the latest published release is {tag}.")
                else:
                    settings.set_update_note(f"Up to date. {tag or 'v' + APP_VERSION} is the latest.")
                return
            self.sidebar.show_update(tag)
            settings.set_update_note(f"{tag} is available. You have v{APP_VERSION}.")
            if not ota.can_update_itself():
                if manual:
                    self._install_update()
                return
            self._download(tag, asset, manual)

        self._run(ota.latest_release, done, on_error=lambda e: settings.set_update_note(str(e)),
                  pool=self.net_pool)

    def _download(self, tag, asset, manual):
        if self._staged and self._staged[0] == tag:
            self._offer_update(force=manual)
            return
        settings = self.pages["settings"]
        settings.set_update_note(f"Downloading {tag}…")

        def done(app_path):
            self._staged = (tag, app_path, self.latest_notes)
            settings.set_update_note(f"{tag} is downloaded and ready to install.")
            self._offer_update(force=manual)

        def failed(exc):
            settings.set_update_note(f"Couldn't download {tag}: {exc}")
            if manual:
                QMessageBox.warning(self, APP_TITLE, f"Couldn't download {tag}.\n\n{exc}")
                self._install_update()

        self._run(lambda: ota.download_update(tag, asset), done, on_error=failed, pool=self.net_pool)

    def _offer_update(self, force=False):
        if self._asking or self._updating:
            return
        if not self._staged:
            if force:
                self.check_for_update(manual=True)
            return
        if not force:
            if not self.auto_update():
                return
            if time.time() < self._snooze_until or QApplication.activeModalWidget() is not None \
                    or self._writes:
                return
        tag, _, notes = self._staged
        self._asking = True
        try:
            answer = ota.UpdateOfferDialog(self, tag, notes).exec_()
        finally:
            self._asking = False
        if answer == QDialog.Accepted:
            self._apply_staged()
        else:
            self._snooze_until = time.time() + ota.LATER_HOURS * 3600
            self.toast.show_message(f"{tag} will be offered again in {ota.LATER_HOURS} hours. "
                                    f"The ⬆ button installs it sooner.")

    def _apply_staged(self):
        if not self._staged or self._updating:
            return
        self._updating = True
        tag, new_app, _ = self._staged
        self.cfg["resume"] = {"geometry": bytes(self.saveGeometry().toBase64()).decode(),
                              "page": self.current_page(), "from": APP_VERSION}
        self.save_cfg()
        ota.apply_update(new_app, relaunch=True)
        self.sidebar.set_state("Updating…", f"Updating to {tag}. It reopens by itself.")
        QTimer.singleShot(300, QApplication.quit)

    def _resume_after_update(self):
        resume = self.cfg.pop("resume", None)
        if not resume:
            self.show_page(self.cfg.get("page", "timeline"))
            return
        self.save_cfg()
        if resume.get("geometry"):
            self.restoreGeometry(QByteArray.fromBase64(resume["geometry"].encode()))
        self.show_page(resume.get("page", "timeline"))
        came_from = resume.get("from")
        if came_from and came_from != APP_VERSION:
            QTimer.singleShot(600, lambda: self.toast.show_message(
                f"Updated from v{came_from} to v{APP_VERSION}."))

    def _install_update(self):
        """For a copy that can't replace itself: hand over the command instead."""
        QApplication.clipboard().setText(INSTALL_CMD)
        QMessageBox.information(
            self, APP_TITLE,
            "This copy can't replace itself, so the install command is on your clipboard "
            f"instead. Paste it into a Terminal window:\n\n    {INSTALL_CMD}")
