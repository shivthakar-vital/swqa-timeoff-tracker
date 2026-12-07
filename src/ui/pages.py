"""
The pages: Timeline, Calendar, Year, Reports and My time off.

Every page gets `refresh()` when the sheet reloads or the page is shown, and
reads what it needs from the window: `win.team`, `win.me`, `win.colours`.
"""

from PyQt5.QtWidgets import (
    QApplication, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QPlainTextEdit,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget)
from PyQt5.QtCore import Qt

from data import model
from data.model import KINDS, MONTHS
from ui.common import Card, clear, hline, pill, small, title
from ui.theme import AMBER, INK, KIND_COLORS, MUTED, RED, SUBTLE
from ui.views import Gantt, MonthBars, MonthGrid, YearGrid
from ui.widgets import PageHeader, StatCard


class Page(QWidget):
    """A scrolling page with a header, like every page in The Lore Keeper."""

    def __init__(self, win, heading, right=()):
        super().__init__()
        self.win = win
        self.setObjectName("page")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("page")
        self.col = QVBoxLayout(inner)
        self.col.setContentsMargins(28, 24, 28, 28)
        self.col.setSpacing(14)
        self.header = PageHeader(heading, right)
        self.col.addWidget(self.header)
        scroll.setWidget(inner)
        outer.addWidget(scroll)

    def add_button(self):
        b = QPushButton("+  Add time off")
        b.setObjectName("primary")
        b.clicked.connect(lambda: self.win.add_trip())
        return b

    def team_filter(self):
        box = QComboBox()
        box.currentIndexChanged.connect(lambda _: self.refresh())
        box.setVisible(False)
        return box

    def fill_teams(self, box):
        teams = self.win.team.teams()
        current = box.currentData()
        box.blockSignals(True)
        box.clear()
        box.addItem("All teams", None)
        for t in teams:
            box.addItem(t or "No team", t)
        i = box.findData(current)
        box.setCurrentIndex(max(0, i))
        box.blockSignals(False)
        box.setVisible(len(teams) > 1)

    def names(self, box):
        t = box.currentData()
        return self.win.team.names(t) if box.currentIndex() > 0 else self.win.team.names()


def nav_buttons(on_prev, on_today, on_next):
    row = QHBoxLayout()
    row.setSpacing(6)
    for text, fn in (("◀", on_prev), ("Today", on_today), ("▶", on_next)):
        b = QPushButton(text)
        b.clicked.connect(fn)
        row.addWidget(b)
    label = QLabel("")
    label.setStyleSheet(f"font-weight:600; color:{INK}; padding-left:8px; min-width:150px;")
    row.addWidget(label)
    return row, label


def first_of(s, months=0):
    x = model.d(s)
    m = x.month - 1 + months
    return f"{x.year + m // 12}-{m % 12 + 1:02d}-01"


# ── timeline ──────────────────────────────────────────────────────────────────

ZOOMS = [("month", "Month", 1), ("quarter", "3 months", 3), ("half", "6 months", 6)]


class TimelinePage(Page):
    def __init__(self, win):
        super().__init__(win, "Timeline")
        self.header.right.addWidget(self.add_button())
        self.header.set_sub("Who's out when. Drag across your own row to add time off; click a bar to change it.")
        self.zoom = win.cfg.get("zoom", "quarter")
        self.start = first_of(model.today(), -1 if self.zoom != "month" else 0)

        bar = QHBoxLayout()
        nav, self.label = nav_buttons(lambda: self.move(-1), self.go_today, lambda: self.move(1))
        bar.addLayout(nav)
        bar.addStretch(1)
        self.teams = self.team_filter()
        bar.addWidget(self.teams)
        self.zoom_buttons = {}
        for key, text, _ in ZOOMS:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.clicked.connect(lambda _, k=key: self.set_zoom(k))
            self.zoom_buttons[key] = b
            bar.addWidget(b)
        self.col.addLayout(bar)

        card = Card(margins=(0, 0, 0, 0))
        self.gantt = Gantt()
        self.gantt.edit_trip.connect(win.edit_trip)
        self.gantt.new_trip.connect(lambda who, a, b: win.add_trip(who, a, b))
        card.body.addWidget(self.gantt)
        self.col.addWidget(card)
        self.col.addWidget(legend())
        self.col.addStretch(1)

    def months(self):
        return next(n for k, _, n in ZOOMS if k == self.zoom)

    def move(self, step):
        self.start = first_of(self.start, step * (1 if self.zoom != "half" else 3))
        self.refresh()

    def go_today(self):
        self.start = first_of(model.today(), -1 if self.zoom != "month" else 0)
        self.refresh()

    def set_zoom(self, key):
        self.zoom = key
        self.win.cfg["zoom"] = key
        self.win.save_cfg()
        self.refresh()

    def refresh(self):
        for k, b in self.zoom_buttons.items():
            b.setChecked(k == self.zoom)
        self.fill_teams(self.teams)
        end = model.add(first_of(self.start, self.months()), -1)
        n = (model.d(end) - model.d(self.start)).days + 1
        a, b = model.d(self.start), model.d(end)
        self.label.setText(f"{MONTHS[a.month - 1]} {a.year}" if self.months() == 1 else
                           f"{MONTHS[a.month - 1][:3]} – {MONTHS[b.month - 1][:3]} {b.year}")
        names = self.names(self.teams)
        rows, grouped, last = [], len(self.win.team.teams()) > 1 and self.teams.currentIndex() == 0, None
        people = sorted(names, key=lambda n: (self.win.team.person(n) or {}).get("team") or "") \
            if grouped else names
        for name in people:
            team = (self.win.team.person(name) or {}).get("team") or ""
            if grouped and team != last:
                rows.append(("group", team))
                last = team
            rows.append(("person", name, self.win.colour(name)))
        self.gantt.set_data(self.win.team, self.start, n, rows, self.win.me, self.win.can_edit)


def legend():
    row = QHBoxLayout()
    row.setSpacing(16)
    for code, info in KINDS.items():
        sw = QLabel()
        c = KIND_COLORS[code]
        style = (f"border:2px dashed {c}; background:transparent;" if code == "T" else f"background:{c};")
        sw.setStyleSheet(style + "border-radius:3px;")
        sw.setFixedSize(22, 11)
        item = QHBoxLayout()
        item.setSpacing(6)
        item.addWidget(sw)
        item.addWidget(small(info["label"], SUBTLE, 12))
        row.addLayout(item)
    for colour, text in (("#E6F2EC", "Holiday"), ("#FBEFD5", "Thin crew")):
        sw = QLabel()
        sw.setStyleSheet(f"background:{colour}; border-radius:3px;")
        sw.setFixedSize(22, 11)
        item = QHBoxLayout()
        item.setSpacing(6)
        item.addWidget(sw)
        item.addWidget(small(text, SUBTLE, 12))
        row.addLayout(item)
    row.addStretch(1)
    w = QWidget()
    w.setLayout(row)
    return w


# ── calendar ──────────────────────────────────────────────────────────────────

class CalendarPage(Page):
    def __init__(self, win):
        super().__init__(win, "Calendar")
        self.header.right.addWidget(self.add_button())
        self.header.set_sub("A month at a glance. Click a day to add time off; click a name to see or change it.")
        self.first = first_of(model.today())
        bar = QHBoxLayout()
        nav, self.label = nav_buttons(lambda: self.move(-1), lambda: self.show_month(first_of(model.today())),
                                      lambda: self.move(1))
        bar.addLayout(nav)
        bar.addStretch(1)
        self.teams = self.team_filter()
        bar.addWidget(self.teams)
        self.col.addLayout(bar)
        card = Card(margins=(0, 0, 0, 0))
        self.grid = MonthGrid()
        self.grid.edit_trip.connect(win.edit_trip)
        self.grid.new_trip.connect(lambda day: win.add_trip(None, day, day))
        card.body.addWidget(self.grid)
        self.col.addWidget(card, 1)
        self.col.addWidget(legend())

    def move(self, step):
        self.show_month(first_of(self.first, step))

    def show_month(self, first):
        self.first = first
        self.refresh()

    def refresh(self):
        self.fill_teams(self.teams)
        x = model.d(self.first)
        self.label.setText(f"{MONTHS[x.month - 1]} {x.year}")
        names = self.names(self.teams)
        self.grid.set_data(self.win.team, self.first, names, {n: self.win.colour(n) for n in names})


class YearPage(Page):
    def __init__(self, win):
        super().__init__(win, "Year")
        self.header.set_sub("Darker days have more people out. Amber and red mean the crew is thin. "
                            "Click a month to open it.")
        self.year = int(model.today()[:4])
        bar = QHBoxLayout()
        for text, step in (("◀", -1), ("▶", 1)):
            b = QPushButton(text)
            b.clicked.connect(lambda _, s=step: self.move(s))
            bar.addWidget(b)
        self.label = QLabel("")
        self.label.setStyleSheet(f"font-weight:600; color:{INK}; padding-left:8px;")
        bar.insertWidget(1, self.label)
        bar.addStretch(1)
        self.teams = self.team_filter()
        bar.addWidget(self.teams)
        self.col.addLayout(bar)
        self.grid = YearGrid()
        self.grid.open_month.connect(win.open_month)
        self.col.addWidget(self.grid, 1)

    def move(self, step):
        self.year += step
        self.refresh()

    def refresh(self):
        self.fill_teams(self.teams)
        self.label.setText(str(self.year))
        self.grid.set_data(self.win.team, self.year, self.names(self.teams))


# ── reports ───────────────────────────────────────────────────────────────────

class ReportsPage(Page):
    def __init__(self, win):
        super().__init__(win, "Reports")
        self.year = int(model.today()[:4])
        self.year_box = QComboBox()
        self.year_box.currentIndexChanged.connect(self._year_changed)
        self.teams = self.team_filter()
        self.header.right.addWidget(self.teams)
        self.header.right.addWidget(self.year_box)

        tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.t_days, self.t_today = StatCard("Days off this year"), StatCard("Out today")
        self.t_busy, self.t_thin = StatCard("Busiest day"), StatCard("Thin-crew days")
        for t in (self.t_days, self.t_today, self.t_busy, self.t_thin):
            tiles.addWidget(t)
        self.col.addLayout(tiles)

        grid = QGridLayout()
        grid.setSpacing(14)
        self.people_card = Card("Per person", "Workdays off. Weekends and holidays don't count.")
        self.people_rows = QGridLayout()
        self.people_rows.setHorizontalSpacing(14)
        self.people_rows.setVerticalSpacing(8)
        self.people_card.body.addLayout(self.people_rows)
        self.people_card.body.addStretch(1)
        self.month_card = Card("By month", "Person-days off, stacked by person.")
        self.bars = MonthBars()
        self.month_card.body.addWidget(self.bars)
        self.kinds = small("", SUBTLE, 12)
        self.month_card.body.addWidget(self.kinds)
        self.month_card.body.addStretch(1)
        self.thin_card = Card("Thin-crew stretches", "")
        self.thin_rows = QVBoxLayout()
        self.thin_card.body.addLayout(self.thin_rows)
        self.thin_card.body.addStretch(1)
        copy = QPushButton("Copy message")
        copy.clicked.connect(self._copy)
        self.slack_card = Card("Slack digest", "What Monday's post will say: who is out that week, and a "
                               "heads-up for anyone leaving the week after.", right=[copy])
        self.digest = QPlainTextEdit()
        self.digest.setReadOnly(True)
        self.digest.setMinimumHeight(170)
        self.digest.setStyleSheet("font-family: Menlo, monospace; font-size: 12px; background:#F7F5EF; "
                                  "border:1px solid #E5E3DD; border-radius:8px; padding:8px;")
        self.slack_card.body.addWidget(self.digest)
        grid.addWidget(self.people_card, 0, 0)
        grid.addWidget(self.month_card, 0, 1)
        grid.addWidget(self.thin_card, 1, 0)
        grid.addWidget(self.slack_card, 1, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.col.addLayout(grid)
        self.col.addStretch(1)

    def _year_changed(self):
        if self.year_box.currentData():
            self.year = self.year_box.currentData()
            self.refresh()

    def _copy(self):
        QApplication.clipboard().setText(self.digest.toPlainText())
        self.win.toast.show_message("Copied. Paste it into Slack.")

    def refresh(self):
        team, y = self.win.team, self.year
        self.fill_teams(self.teams)
        years = sorted({int(t["start"][:4]) for t in team.trips} | {int(model.today()[:4])})
        self.year_box.blockSignals(True)
        self.year_box.clear()
        for v in years:
            self.year_box.addItem(str(v), v)
        self.year_box.setCurrentIndex(max(0, self.year_box.findData(y)))
        self.year_box.blockSignals(False)
        names = self.names(self.teams)
        self.header.set_sub(f"{y} · {len(names)} people")
        st = team.year_stats(y, names)
        taken = sum(r["taken"] for r in st["people"])
        planned = sum(r["planned"] for r in st["people"])
        self.t_days.set(f"{taken + planned:g}", f"{taken:g} taken · {planned:g} planned")
        ix = team.index(model.today(), model.today(), set(names))
        self.t_today.set(team.off_count(ix, model.today()), f"of {len(names)} people")
        if self.teams.currentIndex() <= 0 and len(team.teams()) > 1:
            # all teams at once: each team's own busiest day, not one merged count
            self.t_busy.label.setText("Busiest day by team")
            self.t_busy.set_rows([(t or "No team", f"{b[1]} out" if b else "—",
                                   model.short(b[0]) if b else "")
                                  for t, b in team.busiest_by_team(y)])
        else:
            b = st["busiest"]
            self.t_busy.label.setText("Busiest day")
            self.t_busy.set(f"{b[1]} out" if b else "—", model.short(b[0]) if b else "No time off yet")
        self.t_thin.set(st["thin_days"], f"workdays with {team.thin}+ out", AMBER if st["thin_days"] else INK)

        clear(self.people_rows)
        for c, h in enumerate(["Person", "Trips", "Taken", "Planned", "Allowance"]):
            lbl = small(h, MUTED, 11)
            self.people_rows.addWidget(lbl, 0, c, Qt.AlignRight if 0 < c < 4 else Qt.AlignLeft)
        for i, r in enumerate(st["people"], 1):
            name = QLabel(f"<span style='color:{self.win.colour(r['name'])}'>●</span>&nbsp; {_esc(r['name'])}")
            self.people_rows.addWidget(name, i, 0)
            for c, v in enumerate((r["trips"], r["taken"], r["planned"]), 1):
                self.people_rows.addWidget(QLabel(f"{v:g}"), i, c, Qt.AlignRight)
            al = r["allowance"]
            if al:
                used = r["taken"] + r["planned"]
                left = al - used
                self.people_rows.addWidget(pill(f"{left:g} of {al:g} left" if left >= 0 else f"{-left:g} over",
                                                "ok" if left > 2 else "warn" if left >= 0 else "bad"), i, 4)
            else:
                self.people_rows.addWidget(small("Not set", MUTED, 12), i, 4)

        self.bars.set_data(st["by_month"], {n: self.win.colour(n) for n in names})
        self.kinds.setText("   ".join(f"<span style='color:{KIND_COLORS[k]}'>■</span> {KINDS[k]['label']} "
                                       f"{v:g} days" for k, v in st["by_kind"].items()) or "No time off yet.")
        self.kinds.setTextFormat(Qt.RichText)

        self.thin_card.subtitle.setText(f"{team.thin} or more people out on the same workday.")
        clear(self.thin_rows)
        if not st["stretches"]:
            self.thin_rows.addWidget(small(f"No days in {y} with {team.thin} or more people out.", SUBTLE, 12))
        for s in st["stretches"]:
            row = QHBoxLayout()
            d = QLabel(model.span(s["start"], s["end"]))
            d.setStyleSheet("font-weight:600;")
            d.setMinimumWidth(110)
            who = QLabel(", ".join(s["who"]))
            who.setWordWrap(True)
            row.addWidget(d)
            row.addWidget(who, 1)
            past = s["end"] < model.today()
            row.addWidget(pill("past" if past else f"{s['most']} out",
                               "neutral" if past else "bad" if s["most"] > team.thin else "warn"))
            self.thin_rows.addLayout(row)
        self.digest.setPlainText(team.digest())


def _esc(s):
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── my time off ───────────────────────────────────────────────────────────────

class MinePage(Page):
    def __init__(self, win):
        super().__init__(win, "My time off")
        self.person = QComboBox()
        self.person.currentIndexChanged.connect(lambda _: self.refresh())
        self.header.right.addWidget(self.person)
        self.add = QPushButton("+  Add time off")
        self.add.setObjectName("primary")
        self.add.clicked.connect(lambda: win.add_trip(self.who()))
        self.header.right.addWidget(self.add)
        self.up_card = Card("Coming up")
        self.up = QVBoxLayout()
        self.up_card.body.addLayout(self.up)
        self.past_card = Card("Earlier")
        self.past = QVBoxLayout()
        self.past_card.body.addLayout(self.past)
        self.col.addWidget(self.up_card)
        self.col.addWidget(self.past_card)
        self.col.addStretch(1)

    def who(self):
        return self.person.currentText() or self.win.me

    def refresh(self):
        team, me = self.win.team, self.win.me
        manager = team.can_manage(me)
        self.person.blockSignals(True)
        current = self.person.currentText() or me
        self.person.clear()
        self.person.addItems(team.names() if manager else [me])
        self.person.setCurrentText(current if manager else me)
        self.person.setVisible(manager)
        self.person.blockSignals(False)
        who = self.who()
        self.header.title.setText("My time off" if who == me else f"{who}'s time off")
        y = model.today()[:4]
        trips = team.trips_of(who)
        used = sum(team.days_off(t, f"{y}-01-01", f"{y}-12-31") for t in trips)
        al = team.allowance(who)
        self.header.set_sub(f"{used:g} workday{'s' if used != 1 else ''} off in {y}"
                            + (f" · {al - used:g} of {al:g} left" if al else ""))
        self.add.setEnabled(self.win.can_edit(who))
        now = model.today()
        for layout, items, empty in ((self.up, [t for t in trips if t["end"] >= now],
                                      "Nothing planned. Every adventurer needs a long rest."),
                                     (self.past, [t for t in reversed(trips) if t["end"] < now], "Nothing yet.")):
            clear(layout)
            if not items:
                layout.addWidget(small(empty, SUBTLE, 13))
            for i, t in enumerate(items):
                if i:
                    layout.addWidget(hline())
                layout.addLayout(self._row(t))

    def _row(self, t):
        row = QHBoxLayout()
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{KIND_COLORS[t['code']]}; font-size:14px;")
        row.addWidget(dot)
        text = QVBoxLayout()
        text.setSpacing(1)
        head = QLabel(model.span(t["start"], t["end"]) + (" · half day" if t.get("half") else ""))
        head.setStyleSheet("font-weight:600; font-size:14px;")
        n = model.workdays(t, self.win.team.holidays)
        sub = small(f"{KINDS[t['code']]['label']} · {n:g} workday{'s' if n != 1 else ''}"
                    + (f" · {t['note']}" if t.get("note") else ""), SUBTLE, 12)
        text.addWidget(head)
        text.addWidget(sub)
        row.addLayout(text, 1)
        if t["start"] <= model.today() <= t["end"]:
            row.addWidget(pill("Out now", "ok"))
        edit = QPushButton("Edit")
        edit.clicked.connect(lambda _, trip=t: self.win.edit_trip(trip))
        edit.setEnabled(self.win.can_edit(t["person"]))
        row.addWidget(edit)
        return row
