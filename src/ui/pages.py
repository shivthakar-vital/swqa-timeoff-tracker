"""
The pages: Timeline (with the year's stats), Calendar (week, month, year, list) and My time off.

Every page gets `refresh()` when the sheet reloads or the page is shown, and
reads what it needs from the window: `win.team`, `win.me`, `win.colours`.
"""

from PyQt5.QtWidgets import (
    QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QStackedWidget,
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
    """Who's out when, and the year's numbers, on one page.

    Everything here follows the team picker, and the numbers follow the year
    you're looking at, so moving the timeline into January moves the stats too.
    """

    def __init__(self, win):
        super().__init__(win, "Timeline")
        self.teams = self.team_filter()
        self.header.right.addWidget(self.teams)
        self.header.right.addWidget(self.add_button())
        self.header.set_sub("Who's out when. Drag across your own row to add time off; click a bar to change it.")
        self.zoom = win.cfg.get("zoom", "quarter")
        self.start = first_of(model.today(), -1 if self.zoom != "month" else 0)

        self.stats = TeamStats(self)
        self.col.addLayout(self.stats.tiles)

        bar = QHBoxLayout()
        nav, self.label = nav_buttons(lambda: self.move(-1), self.go_today, lambda: self.move(1))
        bar.addLayout(nav)
        bar.addStretch(1)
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
        self.col.addSpacing(6)
        self.col.addLayout(self.stats.cards)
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

    def year_in_view(self):
        """The year the middle of the timeline falls in: Nov – Jan reads as the year just ending."""
        n = self.months()
        return model.d(first_of(self.start, n // 2) if n > 1 else self.start).year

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
        self.stats.refresh(names, self.year_in_view(), all_teams=self.teams.currentIndex() <= 0)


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

CAL_VIEWS = [("week", "Week"), ("month", "Month"), ("year", "Year"), ("list", "List")]
CAL_SUBS = {
    "week": "One week, everyone's name and what kind of day off. Click a day to add time off.",
    "month": "A month at a glance. Click a day to add time off; click a name to see or change it.",
    "year": "Darker days have more people out. Amber and red mean the crew is thin. Click a month to open it.",
    "list": "Everyone's time off this month, in order.",
}


class CalendarPage(Page):
    """Week, month, year and a list, one switch apart.

    All four look at the same day (`anchor`), so going from a week to its month
    to its year keeps your place.
    """

    def __init__(self, win):
        super().__init__(win, "Calendar")
        self.teams = self.team_filter()
        self.header.right.addWidget(self.teams)
        self.header.right.addWidget(self.add_button())
        self.view = win.cfg.get("cal_view", "month")
        self.view = self.view if self.view in dict(CAL_VIEWS) else "month"
        self.anchor = model.today()

        bar = QHBoxLayout()
        nav, self.label = nav_buttons(lambda: self.move(-1), self.go_today, lambda: self.move(1))
        bar.addLayout(nav)
        bar.addStretch(1)
        self.view_buttons = {}
        for key, text in CAL_VIEWS:
            b = QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.clicked.connect(lambda _, k=key: self.set_view(k))
            self.view_buttons[key] = b
            bar.addWidget(b)
        self.col.addLayout(bar)

        self.stack = QStackedWidget()
        self.grid_card = Card(margins=(0, 0, 0, 0))
        self.grid = MonthGrid()
        self.grid.edit_trip.connect(win.edit_trip)
        self.grid.new_trip.connect(lambda day: win.add_trip(None, day, day))
        self.grid_card.body.addWidget(self.grid)
        self.year_grid = YearGrid()
        self.year_grid.open_month.connect(self.open_month)
        self.list_card = Card()
        self.list_rows = QVBoxLayout()
        self.list_rows.setSpacing(10)
        self.list_card.body.addLayout(self.list_rows)
        self.list_card.body.addStretch(1)
        for w in (self.grid_card, self.year_grid, self.list_card):
            self.stack.addWidget(w)
        self.col.addWidget(self.stack, 1)
        self.legend = legend()
        self.col.addWidget(self.legend)

    # where we are
    def monday(self):
        return model.add(self.anchor, -model.d(self.anchor).weekday())

    def period(self):
        """The first and last day of what's on screen."""
        if self.view == "week":
            return self.monday(), model.add(self.monday(), 6)
        if self.view == "year":
            y = self.anchor[:4]
            return f"{y}-01-01", f"{y}-12-31"
        first = first_of(self.anchor)
        return first, model.add(first_of(first, 1), -1)

    # moving
    def move(self, step):
        if self.view == "week":
            self.anchor = model.add(self.anchor, 7 * step)
        elif self.view == "year":
            x = model.d(self.anchor)
            self.anchor = f"{x.year + step}-{x.month:02d}-01"
        else:
            self.anchor = first_of(self.anchor, step)
        self.refresh()

    def go_today(self):
        self.anchor = model.today()
        self.refresh()

    def set_view(self, key):
        self.view = key
        self.win.cfg["cal_view"] = key
        self.win.save_cfg()
        self.refresh()

    def open_month(self, first):
        self.anchor = first
        self.set_view("month")

    def show_month(self, first):          # older name, kept for callers
        self.open_month(first)

    # drawing
    def refresh(self):
        for k, b in self.view_buttons.items():
            b.setChecked(k == self.view)
        self.header.set_sub(CAL_SUBS[self.view])
        self.fill_teams(self.teams)
        names = self.names(self.teams)
        colours = {n: self.win.colour(n) for n in names}
        team = self.win.team
        lo, hi = self.period()
        x, y = model.d(lo), model.d(hi)
        if self.view == "week":
            self.label.setText(model.span(lo, hi) + f", {y.year}")
        elif self.view == "year":
            self.label.setText(str(x.year))
        else:
            self.label.setText(f"{MONTHS[x.month - 1]} {x.year}")
        self.legend.setVisible(self.view in ("week", "month"))

        if self.view in ("week", "month"):
            self.stack.setCurrentWidget(self.grid_card)
            self.grid.set_data(team, first_of(self.anchor), names, colours,
                               week=self.monday() if self.view == "week" else None)
        elif self.view == "year":
            self.stack.setCurrentWidget(self.year_grid)
            self.year_grid.set_data(team, x.year, names)
        else:
            self.stack.setCurrentWidget(self.list_card)
            self._fill_list(lo, hi, set(names), colours)

    def _fill_list(self, lo, hi, names, colours):
        clear(self.list_rows)
        team = self.win.team
        trips = sorted((t for t in team.trips if t["person"] in names and t["start"] <= hi and t["end"] >= lo),
                       key=lambda t: (t["start"], t["person"]))
        hols = [(d, n) for d, n in sorted(team.holidays.items()) if lo <= d <= hi]
        if not trips and not hols:
            self.list_rows.addWidget(small("Nobody is off this month.", SUBTLE, 13))
        for t in trips:
            row = QHBoxLayout()
            dot = QLabel("●")
            dot.setStyleSheet(f"color:{colours.get(t['person'], INK)}; font-size:14px;")
            row.addWidget(dot)
            text = QVBoxLayout()
            text.setSpacing(1)
            head = QLabel(f"{_esc(t['person'])}  ·  {model.span(t['start'], t['end'])}"
                          + (" · half day" if t.get("half") else ""))
            head.setStyleSheet("font-weight:600; font-size:14px;")
            n = model.workdays(t, team.holidays)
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
            self.list_rows.addLayout(row)
        for d, n in hols:
            row = QHBoxLayout()
            dot = QLabel("●")
            dot.setStyleSheet("color:#2E8B6E; font-size:14px;")
            row.addWidget(dot)
            lbl = QLabel(f"<b>{_esc(n)}</b>  ·  {model.short(d)}  <span style='color:{SUBTLE}'>holiday</span>")
            row.addWidget(lbl, 1)
            self.list_rows.addLayout(row)


# ── the year's numbers (shown on the Timeline page) ─────────────────────────

class TeamStats:
    """The year's numbers: four tiles, and the cards with the detail.

    Not a page of its own: the Timeline page puts the tiles above the chart and
    the cards below it, and tells this which people and which year to count.
    """

    def __init__(self, page):
        self.win = page.win
        self.tiles = tiles = QHBoxLayout()
        tiles.setSpacing(12)
        self.t_days, self.t_today = StatCard("Days off"), StatCard("Out today")
        self.t_busy, self.t_thin = StatCard("Busiest day"), StatCard("Thin-crew days")
        for t in (self.t_days, self.t_today, self.t_busy, self.t_thin):
            tiles.addWidget(t)

        self.cards = grid = QGridLayout()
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
        grid.addWidget(self.people_card, 0, 0)
        grid.addWidget(self.month_card, 0, 1)
        grid.addWidget(self.thin_card, 1, 0, 1, 2)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

    def refresh(self, names, y, all_teams=True):
        team = self.win.team
        st = team.year_stats(y, names)
        self.t_days.label.setText(f"Days off in {y}")
        self.people_card.title.setText(f"Per person, {y}")
        self.month_card.title.setText(f"By month, {y}")
        taken = sum(r["taken"] for r in st["people"])
        planned = sum(r["planned"] for r in st["people"])
        self.t_days.set(f"{taken + planned:g}", f"{taken:g} taken · {planned:g} planned")
        ix = team.index(model.today(), model.today(), set(names))
        self.t_today.set(team.off_count(ix, model.today()), f"of {len(names)} people")
        if all_teams and len(team.teams()) > 1:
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
