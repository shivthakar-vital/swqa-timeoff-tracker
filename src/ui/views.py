"""
The three drawn views: the Gantt timeline, the month calendar and the year.

They are painted rather than built from widgets because they are grids of a
few thousand small things, and because the timeline has to line every bar up to
the pixel with the day columns above it.

Each view only draws and reports clicks. Opening the editor, and deciding who
may change what, is the window's job.
"""

from PyQt5.QtWidgets import QSizePolicy, QToolTip, QWidget
from PyQt5.QtCore import QPoint, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen

from data import model
from data.model import KINDS, MON, MONTHS
from ui.theme import (ACCENT, AMBER, BORDER, CARD, DIVIDER, GREEN, HOLIDAY_BG, INK, MUTED,
                      RED, SHADE, SUBTLE, WARN_BG, BAD_BG, ACCENT_SOFT)


def _c(hex_, alpha=255):
    c = QColor(hex_)
    c.setAlpha(alpha)
    return c


def bar_path(rect, radius=6):
    p = QPainterPath()
    p.addRoundedRect(rect, radius, radius)
    return p


def paint_bar(p, rect, color, code, past=False, label=""):
    """One stretch of time off, styled by kind: vacation solid, personal striped,
    sick soft, work travel an outline."""
    alpha = 140 if past else 255
    path = bar_path(rect, min(6, rect.height() / 2))
    if code == "T":
        p.setPen(QPen(_c(color, alpha), 1.6, Qt.DashLine))
        p.setBrush(_c(CARD))
        p.drawPath(path)
        text = _c(color, alpha)
    elif code == "S":
        p.setPen(Qt.NoPen)
        p.setBrush(_c(color, 110 if past else 150))
        p.drawPath(path)
        text = _c(INK, alpha)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(_c(color, alpha))
        p.drawPath(path)
        if code == "P":
            p.save()
            p.setClipPath(path)
            p.setBrush(QBrush(_c("#FFFFFF", 90), Qt.BDiagPattern))
            p.drawRect(rect)
            p.restore()
        text = _c("#FFFFFF", 255 if not past else 220)
    if label and rect.width() > 46:
        p.setPen(text)
        p.drawText(rect.adjusted(7, 0, -4, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(label, Qt.ElideRight, int(rect.width() - 11)))


class Gantt(QWidget):
    """People down the side, days along the top, time off as bars."""

    edit_trip = pyqtSignal(dict)
    new_trip  = pyqtSignal(str, str, str)          # person, start, end

    NAME_W, MONTH_H, DAY_H, COUNT_H, ROW_H, GROUP_H = 190, 26, 30, 26, 38, 26

    def __init__(self):
        super().__init__()
        self.team = model.Team()
        self.start, self.n = model.today(), 90
        self.rows = []                 # [("group", team) | ("person", name, colour)]
        self.me, self.can_edit = "", (lambda name: False)
        self.drag = None               # (row_name, first_index, last_index)
        self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_data(self, team, start, n, rows, me, can_edit):
        self.team, self.start, self.n, self.rows = team, start, n, rows
        self.me, self.can_edit = me, can_edit
        self.setFixedHeight(self.MONTH_H + self.DAY_H + self.COUNT_H +
                            sum(self.GROUP_H if r[0] == "group" else self.ROW_H for r in rows) + 2)
        self.update()

    # geometry
    @property
    def dw(self):
        return max(3.0, (self.width() - self.NAME_W) / max(1, self.n))

    def x_of(self, i):
        return self.NAME_W + i * self.dw

    def index_at(self, x):
        return max(0, min(self.n - 1, int((x - self.NAME_W) // self.dw)))

    def date_at(self, i):
        return model.add(self.start, i)

    def row_at(self, y):
        top = self.MONTH_H + self.DAY_H + self.COUNT_H
        for r in self.rows:
            h = self.GROUP_H if r[0] == "group" else self.ROW_H
            if top <= y < top + h:
                return r, top
            top += h
        return None, 0

    def bar_rects(self):
        """[(QRectF, trip)] for everything drawn, so clicks and tips can find it."""
        out, top = [], self.MONTH_H + self.DAY_H + self.COUNT_H
        end = model.add(self.start, self.n - 1)
        for r in self.rows:
            if r[0] == "group":
                top += self.GROUP_H
                continue
            for t in self.team.trips_of(r[1]):
                if t["end"] < self.start or t["start"] > end:
                    continue
                a = model.d(max(t["start"], self.start)) - model.d(self.start)
                b = model.d(min(t["end"], end)) - model.d(self.start)
                w = (b.days - a.days + 1) * self.dw * (0.5 if t.get("half") else 1)
                out.append((QRectF(self.x_of(a.days) + 1, top + 7, max(4, w - 2), self.ROW_H - 14), t, r[2]))
            top += self.ROW_H
        return out

    # drawing
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        W, H, dw = self.width(), self.height(), self.dw
        end = model.add(self.start, self.n - 1)
        dates = list(model.days(self.start, end))
        head = self.MONTH_H + self.DAY_H + self.COUNT_H
        p.fillRect(self.rect(), _c(CARD))

        # weekend and holiday columns, under everything
        for i, x in enumerate(dates):
            if not self.team.workday(x):
                p.fillRect(QRectF(self.x_of(i), 0, dw, H), _c(HOLIDAY_BG if x in self.team.holidays else SHADE))

        # month band
        f = p.font()
        bold = QFont(f)
        bold.setBold(True)
        p.setFont(bold)
        i = 0
        while i < len(dates):
            x0 = model.d(dates[i])
            j = i
            while j < len(dates) and model.d(dates[j]).month == x0.month:
                j += 1
            r = QRectF(self.x_of(i), 0, (j - i) * dw, self.MONTH_H)
            p.setPen(_c(BORDER))
            p.drawLine(int(r.left()), 0, int(r.left()), H)
            p.setPen(_c(INK))
            label = f"{MONTHS[x0.month - 1]} {x0.year}" if r.width() > 120 else MON[x0.month - 1]
            p.drawText(r.adjusted(8, 0, -2, 0), Qt.AlignVCenter | Qt.AlignLeft, label)
            i = j

        # day numbers
        small = QFont(f)
        small.setPointSizeF(max(8.0, f.pointSizeF() - 3))
        p.setFont(small)
        for i, x in enumerate(dates):
            day = model.d(x)
            if dw >= 18:
                text = f"{'MTWTFSS'[day.weekday()]}\n{day.day}"
            elif dw >= 8:
                text = str(day.day) if day.weekday() == 6 else ""     # a tick each Sunday
            else:
                text = ""
            if text:
                p.setPen(_c(RED if x == model.today() else MUTED))
                p.drawText(QRectF(self.x_of(i) - 6, self.MONTH_H, dw + 12, self.DAY_H),
                           Qt.AlignCenter, text)

        # how many are out each day
        ix = self.team.index(self.start, end, {r[1] for r in self.rows if r[0] == "person"})
        p.setFont(bold if dw >= 14 else small)
        for i, x in enumerate(dates):
            n = self.team.off_count(ix, x)
            if not n:
                continue
            bg, fg = ((BAD_BG, RED) if n > self.team.thin else (WARN_BG, AMBER) if n >= self.team.thin
                      else ("#EEECE7", SUBTLE))      # an ordinary day stays grey; yellow is the brand
            r = QRectF(self.x_of(i) + 1, self.MONTH_H + self.DAY_H + 3, max(2, dw - 2), self.COUNT_H - 6)
            p.setPen(Qt.NoPen)
            p.setBrush(_c(bg))
            p.drawRoundedRect(r, 3, 3)
            if dw >= 13:
                p.setPen(_c(fg))
                p.drawText(r, Qt.AlignCenter, str(n))

        # rows
        p.setFont(f)
        top = head
        for r in self.rows:
            if r[0] == "group":
                p.fillRect(QRectF(0, top, W, self.GROUP_H), _c("#F7F5EF"))
                p.setPen(_c(SUBTLE))
                p.setFont(bold)
                p.drawText(QRectF(12, top, self.NAME_W - 12, self.GROUP_H), Qt.AlignVCenter, r[1] or "No team")
                p.setFont(f)
                top += self.GROUP_H
                continue
            p.setPen(_c(DIVIDER))
            p.drawLine(0, int(top + self.ROW_H), W, int(top + self.ROW_H))
            top += self.ROW_H
        p.setPen(_c(DIVIDER))
        p.drawLine(0, head, W, head)

        # bars
        now = model.today()
        for rect, t, colour in self.bar_rects():
            label = model.span(t["start"], t["end"]) if rect.width() > 90 else (
                str(model.d(t["start"]).day) if rect.width() > 26 else "")
            paint_bar(p, rect, colour, t["code"], past=t["end"] < now, label=label)

        # the drag that is about to become a trip
        if self.drag:
            name, a, b = self.drag
            row_top = self._row_top(name)
            if row_top is not None:
                lo, hi = min(a, b), max(a, b)
                r = QRectF(self.x_of(lo) + 1, row_top + 7, (hi - lo + 1) * dw - 2, self.ROW_H - 14)
                p.setPen(QPen(_c(ACCENT), 1.5, Qt.DashLine))
                p.setBrush(_c(ACCENT_SOFT))
                p.drawRoundedRect(r, 6, 6)

        # today
        if self.start <= now <= end:
            i = (model.d(now) - model.d(self.start)).days
            p.setPen(QPen(_c(RED, 190), 2))
            x = int(self.x_of(i) + dw / 2)
            p.drawLine(x, self.MONTH_H, x, H)

        # names, over the shading so they always read
        p.fillRect(QRectF(0, 0, self.NAME_W, H), _c(CARD))
        p.setPen(_c(BORDER))
        p.drawLine(self.NAME_W, 0, self.NAME_W, H)
        p.setPen(_c(MUTED))
        p.setFont(small)
        p.drawText(QRectF(12, self.MONTH_H, self.NAME_W - 12, self.DAY_H), Qt.AlignVCenter,
                   f"{sum(1 for r in self.rows if r[0] == 'person')} people")
        p.setFont(bold)
        p.setPen(_c(SUBTLE))
        p.drawText(QRectF(12, self.MONTH_H + self.DAY_H, self.NAME_W - 12, self.COUNT_H), Qt.AlignVCenter, "Out")
        p.setFont(f)
        top = head
        for r in self.rows:
            if r[0] == "group":
                p.fillRect(QRectF(0, top, self.NAME_W, self.GROUP_H), _c("#F7F5EF"))
                p.setPen(_c(SUBTLE))
                p.setFont(bold)
                p.drawText(QRectF(12, top, self.NAME_W - 12, self.GROUP_H), Qt.AlignVCenter, r[1] or "No team")
                p.setFont(f)
                top += self.GROUP_H
                continue
            p.setPen(Qt.NoPen)
            p.setBrush(_c(r[2]))
            p.drawEllipse(QRectF(12, top + self.ROW_H / 2 - 5, 10, 10))
            you = r[1].lower() == (self.me or "").lower()
            p.setPen(_c(INK))
            name = p.fontMetrics().elidedText(r[1], Qt.ElideRight, self.NAME_W - 40 - (30 if you else 0))
            p.drawText(QRectF(30, top, self.NAME_W - 34, self.ROW_H), Qt.AlignVCenter, name)
            if you:
                p.setPen(_c(MUTED))
                p.drawText(QRectF(34 + p.fontMetrics().horizontalAdvance(name), top, 40, self.ROW_H),
                           Qt.AlignVCenter, "you")
            top += self.ROW_H
        p.end()

    def _row_top(self, name):
        top = self.MONTH_H + self.DAY_H + self.COUNT_H
        for r in self.rows:
            if r[0] == "person" and r[1] == name:
                return top
            top += self.GROUP_H if r[0] == "group" else self.ROW_H
        return None

    # mouse
    def _bar_at(self, pos):
        return next(((rect, t) for rect, t, _ in self.bar_rects() if rect.contains(pos)), (None, None))

    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton or e.x() < self.NAME_W:
            return
        rect, t = self._bar_at(e.pos())
        if t:
            self.edit_trip.emit(t)
            return
        row, _ = self.row_at(e.y())
        if row and row[0] == "person" and self.can_edit(row[1]):
            i = self.index_at(e.x())
            self.drag = (row[1], i, i)
            self.update()

    def mouseMoveEvent(self, e):
        if self.drag:
            self.drag = (self.drag[0], self.drag[1], self.index_at(e.x()))
            self.update()
            return
        rect, t = self._bar_at(e.pos())
        if t:
            k = KINDS[t["code"]]["label"]
            n = model.workdays(t, self.team.holidays)
            tip = (f"<b>{t['person']}</b><br>{k} · {model.span(t['start'], t['end'])}"
                   f"{' (half day)' if t.get('half') else ''}<br>{n:g} workday{'s' if n != 1 else ''}"
                   f"{'<br>' + t['note'] if t.get('note') else ''}")
            QToolTip.showText(e.globalPos(), tip, self)
            self.setCursor(Qt.PointingHandCursor)
            return
        row, _ = self.row_at(e.y())
        if e.x() > self.NAME_W and self.MONTH_H + self.DAY_H <= e.y() < self.MONTH_H + self.DAY_H + self.COUNT_H:
            x = self.date_at(self.index_at(e.x()))
            who = sorted({t["person"] for t in self.team.out_on(x) if KINDS[t["code"]]["off"]})
            QToolTip.showText(e.globalPos(), f"<b>{model.short(x)}</b><br>"
                              + (", ".join(who) if who and self.team.workday(x) else "Nobody out"), self)
        else:
            QToolTip.hideText()
        self.setCursor(Qt.CrossCursor if row and row[0] == "person" and e.x() > self.NAME_W
                       and self.can_edit(row[1]) else Qt.ArrowCursor)

    def mouseReleaseEvent(self, e):
        if not self.drag:
            return
        name, a, b = self.drag
        self.drag = None
        self.update()
        lo, hi = min(a, b), max(a, b)
        self.new_trip.emit(name, self.date_at(lo), self.date_at(hi))


class MonthGrid(QWidget):
    """A month, Sunday first, with a chip for each person out each day.

    With `week` set it shows just that week (Sunday to Saturday), tall enough for
    everyone's full name and what kind of day off it is.
    """

    edit_trip = pyqtSignal(dict)
    new_trip  = pyqtSignal(str)                    # date
    HEAD_H, CHIP_H, MAX_CHIPS = 28, 20, 4

    def __init__(self):
        super().__init__()
        self.team, self.first, self.names, self.colours = model.Team(), model.today()[:8] + "01", None, {}
        self.setMouseTracking(True)
        self.setMinimumHeight(560)
        self._chips = []

    def set_data(self, team, first, names, colours, week=None):
        self.team, self.first, self.names, self.colours = team, first, names, colours
        self.week = week                                # a Sunday, or None for the whole month
        self.setMinimumHeight(420 if week else 560)
        self.update()

    def _weeks(self):
        if getattr(self, "week", None):
            return self.week, model.add(self.week, 6), 1
        f = model.d(self.first)
        start = model.week_start(self.first)
        last = model.iso(model.date(f.year + (f.month == 12), f.month % 12 + 1, 1))
        end = model.add(last, -1)
        end = model.add(end, 6 - model.col_of(end))
        return start, end, ((model.d(end) - model.d(start)).days + 1) // 7

    def cell_rect(self, i, weeks):
        w = self.width() / 7
        h = (self.height() - self.HEAD_H) / weeks
        return QRectF((i % 7) * w, self.HEAD_H + (i // 7) * h, w, h)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        start, end, weeks = self._weeks()
        p.fillRect(self.rect(), _c(CARD))
        f = p.font()
        bold = QFont(f)
        bold.setBold(True)
        p.setFont(bold)
        p.setPen(_c(MUTED))
        for i, n in enumerate(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]):
            p.drawText(QRectF(i * self.width() / 7 + 8, 0, self.width() / 7, self.HEAD_H), Qt.AlignVCenter, n)
        ix = self.team.index(start, end, set(self.names) if self.names is not None else None)
        month = model.d(self.first).month
        self._chips = []
        for i, x in enumerate(model.days(start, end)):
            r = self.cell_rect(i, weeks)
            other = model.d(x).month != month and not getattr(self, "week", None)
            bg = HOLIDAY_BG if x in self.team.holidays else SHADE if model.weekend(x) else CARD
            p.fillRect(r, _c(bg))
            p.setBrush(Qt.NoBrush)
            p.setPen(_c(DIVIDER))
            p.drawRect(r)
            n = self.team.off_count(ix, x)
            if n >= self.team.thin:
                p.setPen(QPen(_c(AMBER), 2))
                p.drawRect(r.adjusted(1, 1, -1, -1))
            # date, today circled
            p.setFont(bold)
            num = QRectF(r.left() + 6, r.top() + 4, 26, 18)
            if x == model.today():
                p.setPen(Qt.NoPen)
                p.setBrush(_c(RED))
                p.drawRoundedRect(num, 9, 9)
                p.setPen(_c("#FFFFFF"))
            else:
                p.setPen(_c(MUTED if other else SUBTLE))
            p.drawText(num, Qt.AlignCenter, str(model.d(x).day))
            p.setFont(f)
            side = self.team.holidays.get(x) or (f"{n} out" if n >= self.team.thin else "")
            if side:
                p.setPen(_c(GREEN if x in self.team.holidays else AMBER))
                p.drawText(r.adjusted(34, 4, -6, 0), Qt.AlignRight | Qt.AlignTop,
                           p.fontMetrics().elidedText(side, Qt.ElideRight, int(r.width() - 40)))
            trips = sorted(ix.get(x, []), key=lambda t: t["person"])
            y = r.top() + 26
            room = max(1, int((r.height() - 30) // (self.CHIP_H + 3)))
            week = getattr(self, "week", None)
            most = room if week else self.MAX_CHIPS
            shown = trips[:min(most, room if len(trips) <= room else room - 1)]
            for t in shown:
                chip = QRectF(r.left() + 4, y, r.width() - 8, self.CHIP_H)
                if week:      # room for the full name and the kind
                    first = f"{t['person']} · {KINDS[t['code']]['label']}" + (" ½" if t.get("half") else "")
                else:
                    first = t["person"].split()[0] + (" ½" if t.get("half") else "")
                p.save()
                if other:
                    p.setOpacity(0.5)
                paint_bar(p, chip, self.colours.get(t["person"], ACCENT), t["code"], label=first)
                p.restore()
                self._chips.append((chip, t))
                y += self.CHIP_H + 3
            if len(trips) > len(shown):
                p.setPen(_c(SUBTLE))
                p.drawText(QRectF(r.left() + 6, y, r.width(), 16), Qt.AlignVCenter,
                           f"+{len(trips) - len(shown)} more")
        p.end()

    def _at(self, pos):
        chip = next((t for r, t in self._chips if r.contains(pos)), None)
        start, _, weeks = self._weeks()
        for i in range(weeks * 7):
            if self.cell_rect(i, weeks).contains(pos):
                return chip, model.add(start, i)
        return chip, None

    def mousePressEvent(self, e):
        chip, day = self._at(e.pos())
        if chip:
            self.edit_trip.emit(chip)
        elif day:
            self.new_trip.emit(day)

    def mouseMoveEvent(self, e):
        chip, day = self._at(e.pos())
        if chip:
            QToolTip.showText(e.globalPos(), f"<b>{chip['person']}</b><br>{KINDS[chip['code']]['label']} · "
                              f"{model.span(chip['start'], chip['end'])}", self)
        elif day:
            who = sorted({t["person"] for t in self.team.out_on(day)})
            QToolTip.showText(e.globalPos(), f"<b>{model.short(day)}</b><br>"
                              + (", ".join(who) or "Nobody out"), self)


class YearGrid(QWidget):
    """Twelve small months, each day shaded by how many people are out."""

    open_month = pyqtSignal(str)                   # first of the month

    def __init__(self):
        super().__init__()
        self.team, self.year, self.names = model.Team(), int(model.today()[:4]), None
        self.setMouseTracking(True)
        self.setMinimumHeight(640)

    def set_data(self, team, year, names):
        self.team, self.year, self.names = team, year, names
        self.update()

    def month_rect(self, m):
        cols = 4 if self.width() > 900 else 3
        w = (self.width() - (cols - 1) * 14) / cols
        rows = 12 // cols
        h = (self.height() - (rows - 1) * 14) / rows
        return QRectF((m % cols) * (w + 14), (m // cols) * (h + 14), w, h)

    def day_rects(self, m):
        r = self.month_rect(m)
        first = model.date(self.year, m + 1, 1)
        size = min((r.width() - 24) / 7, (r.height() - 44) / 6)
        out = []
        x = first
        while x.month == m + 1:
            i = model.col_of(model.iso(first)) + x.day - 1
            out.append((QRectF(r.left() + 12 + (i % 7) * size, r.top() + 36 + (i // 7) * size,
                               size - 2, size - 2), model.iso(x)))
            x = model.date.fromordinal(x.toordinal() + 1)
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        ix = self.team.index(f"{self.year}-01-01", f"{self.year}-12-31",
                             set(self.names) if self.names is not None else None)
        f = p.font()
        bold = QFont(f)
        bold.setBold(True)
        small = QFont(f)
        small.setPointSizeF(max(7.5, f.pointSizeF() - 4))
        for m in range(12):
            r = self.month_rect(m)
            p.setPen(_c(BORDER))
            p.setBrush(_c(CARD))
            p.drawRoundedRect(r, 12, 12)
            total = sum(self.team.off_count(ix, x) for _, x in self.day_rects(m))
            p.setFont(bold)
            p.setPen(_c(INK))
            p.drawText(QRectF(r.left() + 12, r.top() + 8, r.width(), 22), Qt.AlignVCenter, MONTHS[m])
            if total:
                p.setFont(f)
                p.setPen(_c(MUTED))
                p.drawText(QRectF(r.left(), r.top() + 8, r.width() - 12, 22), Qt.AlignVCenter | Qt.AlignRight,
                           f"{total} person-day{'s' if total != 1 else ''}")
            p.setFont(small)
            for cell, x in self.day_rects(m):
                n = self.team.off_count(ix, x)
                if x in self.team.holidays:
                    bg, fg = HOLIDAY_BG, GREEN
                elif model.weekend(x):
                    bg, fg = None, MUTED
                elif n > self.team.thin:
                    bg, fg = RED, "#FFFFFF"
                elif n >= self.team.thin:
                    bg, fg = AMBER, "#FFFFFF"
                elif n:
                    bg, fg = ("#9DBCDB" if n == 1 else "#5E92C6"), "#FFFFFF"
                else:
                    bg, fg = DIVIDER, MUTED
                if bg:
                    p.setPen(Qt.NoPen)
                    p.setBrush(_c(bg))
                    p.drawRoundedRect(cell, 3, 3)
                if x == model.today():
                    p.setPen(QPen(_c(INK), 1.5))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(cell, 3, 3)
                p.setPen(_c(fg))
                p.drawText(cell, Qt.AlignCenter, str(model.d(x).day))
        p.end()

    def mousePressEvent(self, e):
        for m in range(12):
            if self.month_rect(m).contains(e.pos()):
                self.open_month.emit(f"{self.year}-{m + 1:02d}-01")
                return

    def mouseMoveEvent(self, e):
        for m in range(12):
            for cell, x in self.day_rects(m):
                if cell.contains(e.pos()):
                    who = sorted({t["person"] for t in self.team.out_on(x)
                                  if KINDS[t["code"]]["off"] and (self.names is None or t["person"] in self.names)})
                    extra = self.team.holidays.get(x, "")
                    QToolTip.showText(e.globalPos(), f"<b>{model.short(x)}</b>"
                                      + (f"<br>{extra}" if extra else "")
                                      + (f"<br>{', '.join(who)}" if who and self.team.workday(x) else ""), self)
                    self.setCursor(Qt.PointingHandCursor)
                    return
        self.setCursor(Qt.PointingHandCursor if any(self.month_rect(m).contains(e.pos()) for m in range(12))
                       else Qt.ArrowCursor)


class MonthBars(QWidget):
    """Person-days off per month, stacked by person, for the Timeline page's stats."""

    def __init__(self):
        super().__init__()
        self.by_month, self.colours = [dict() for _ in range(12)], {}
        self.setMinimumHeight(200)

    def set_data(self, by_month, colours):
        self.by_month, self.colours = by_month, colours
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        top, bottom = 18, 20
        h = self.height() - top - bottom
        w = self.width() / 12
        most = max([sum(m.values()) for m in self.by_month] + [1])
        f = p.font()
        for i, m in enumerate(self.by_month):
            x, y = i * w + w * 0.18, self.height() - bottom
            for name, v in sorted(m.items()):
                bh = v / most * h
                p.fillRect(QRectF(x, y - bh, w * 0.64, bh - 1), _c(self.colours.get(name, ACCENT)))
                y -= bh
            total = sum(m.values())
            p.setPen(_c(SUBTLE))
            if total:
                p.drawText(QRectF(i * w, y - 18, w, 16), Qt.AlignCenter, f"{total:g}")
            p.setPen(_c(MUTED))
            p.drawText(QRectF(i * w, self.height() - bottom + 2, w, bottom), Qt.AlignCenter, MON[i])
        p.setFont(f)
        p.end()
