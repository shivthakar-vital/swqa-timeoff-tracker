"""
What the app knows about time off, and the arithmetic on it. No Qt and no
Google here, so all of it can be tested on its own.

Dates are ISO strings ("2026-07-20") everywhere: they sort as text, compare as
text, and are what the sheet and the config already hold.

A *trip* is one stretch of time off for one person:

    {"person": "Shiv Thakar", "code": "V", "start": "2026-07-20",
     "end": "2026-07-31", "half": False, "note": ""}

Only workdays are ever marked in the sheet, so a trip's start and end are
always workdays, and a trip bridges the weekends and holidays inside it.
"""

from datetime import date, timedelta

# One letter per kind, as typed into the sheet. "off" is whether it counts as
# time off: work travel shows someone as away, but it isn't leave.
KINDS = {
    "V": {"key": "vacation", "label": "Vacation",    "off": True},
    "P": {"key": "personal", "label": "Personal",    "off": True},
    "S": {"key": "sick",     "label": "Sick",        "off": True},
    "T": {"key": "travel",   "label": "Work travel", "off": False},
}
HOLIDAY = "H"
HALF = "½"

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
MON = [m[:3] for m in MONTHS]


# ── dates ─────────────────────────────────────────────────────────────────────

def d(s):
    return date.fromisoformat(s)


def iso(x):
    return x.isoformat()


def today():
    return date.today().isoformat()


def col_of(s):
    """Where a date sits in a calendar week, Sunday first: Sun 0 … Sat 6."""
    return (d(s).weekday() + 1) % 7


def week_start(s):
    """The Sunday that starts the week `s` is in (calendars here start on Sunday)."""
    return add(s, -col_of(s))


def add(s, n):
    return iso(d(s) + timedelta(days=n))


def days(a, b):
    """Every date from a to b inclusive, as strings."""
    cur, end = d(a), d(b)
    while cur <= end:
        yield iso(cur)
        cur += timedelta(days=1)


def weekend(s):
    return d(s).weekday() >= 5


def workday(s, holidays):
    return not weekend(s) and s not in holidays


def next_workday(s, holidays):
    s = add(s, 1)
    while not workday(s, holidays):
        s = add(s, 1)
    return s


def short(s):
    """Mon, Jul 20"""
    x = d(s)
    return f"{x.strftime('%a')}, {MON[x.month - 1]} {x.day}"


def span(a, b):
    """Jul 20–31, or Jul 30 – Aug 2, or one date."""
    if a == b:
        return short(a)
    x, y = d(a), d(b)
    if (x.year, x.month) == (y.year, y.month):
        return f"{MON[x.month - 1]} {x.day}–{y.day}"
    return f"{MON[x.month - 1]} {x.day} – {MON[y.month - 1]} {y.day}"


# ── cells ─────────────────────────────────────────────────────────────────────

def parse_cell(text):
    """What a sheet cell says: (code, half) or (None, False) for nothing we know.

    People type these by hand, so be forgiving: "v", "V ", "V½", "½V" and "V/2"
    all read the way they look.
    """
    t = (text or "").strip().upper()
    if not t:
        return None, False
    half = HALF in t or "/2" in t or ".5" in t
    letter = next((ch for ch in t if ch.isalpha()), "")
    if letter in KINDS or letter == HOLIDAY:
        return letter, half and letter != HOLIDAY
    return None, False


def cell_text(code, half=False):
    return code + (HALF if half else "")


# ── trips ─────────────────────────────────────────────────────────────────────

def trips_from_days(person, marked, holidays):
    """Join one person's marked days into trips.

    `marked` maps date -> (code, half, note). Two marked days belong to the same
    trip when they have the same code and nothing but weekends and holidays sits
    between them; a half day is always a trip of its own.
    """
    out = []
    for day in sorted(marked):
        code, half, note = marked[day]
        prev = out[-1] if out else None
        if (prev and prev["code"] == code and not half and not prev["half"]
                and all(not workday(x, holidays) for x in days(add(prev["end"], 1), add(day, -1)))
                and add(prev["end"], 1) <= day):
            prev["end"] = day
            if note and note not in prev["note"]:
                prev["note"] = (prev["note"] + " · " + note).strip(" ·")
        else:
            out.append({"person": person, "code": code, "start": day, "end": day,
                        "half": bool(half), "note": note or ""})
    return out


def workdays(trip, holidays, lo="0000-00-00", hi="9999-99-99"):
    """Workdays a trip takes, optionally clipped to [lo, hi]. A half day is 0.5."""
    a, b = max(trip["start"], lo), min(trip["end"], hi)
    if a > b:
        return 0
    if trip.get("half") and trip["start"] == trip["end"]:
        return 0.5 if workday(trip["start"], holidays) else 0
    return sum(1 for x in days(a, b) if workday(x, holidays))


def marked_days(trip, holidays):
    """The dates a trip puts a letter on: its workdays."""
    return [x for x in days(trip["start"], trip["end"]) if workday(x, holidays)]


# ── who is out ────────────────────────────────────────────────────────────────

class Team:
    """Everything loaded from the sheet, with the questions the pages ask of it."""

    def __init__(self, people=(), trips=(), holidays=None, settings=None):
        self.people = list(people)            # [{"name", "team", "allowance", "manager"}]
        self.trips = list(trips)
        self.holidays = dict(holidays or {})  # date -> name
        self.settings = {"thin_crew": 2, "allowance": None, "admins": [], "override_key": ""}
        self.settings.update(settings or {})

    # people
    def names(self, team=None):
        return [p["name"] for p in self.people if team in (None, "", p.get("team") or "")]

    def person(self, name):
        key = (name or "").strip().lower()
        return next((p for p in self.people if p["name"].strip().lower() == key), None)

    def teams(self):
        return sorted({p.get("team") or "" for p in self.people})

    def is_manager(self, name):
        p = self.person(name)
        return bool(p and p.get("manager"))

    def is_admin(self, name):
        """Admins can change everything a manager can, without being one.

        For whoever looks after the app; they aren't shown as the team's manager.
        """
        key = (name or "").strip().lower()
        return bool(key) and key in {a.strip().lower() for a in self.settings.get("admins") or []}

    def can_manage(self, name):
        """May change anyone's time off, the team, holidays and rules."""
        return self.is_manager(name) or self.is_admin(name)

    def allowance(self, name):
        p = self.person(name)
        if p and p.get("allowance") not in (None, ""):
            return p["allowance"]
        return self.settings.get("allowance")

    def trips_of(self, name):
        key = (name or "").strip().lower()
        return sorted((t for t in self.trips if t["person"].strip().lower() == key),
                      key=lambda t: t["start"])

    # days
    @property
    def thin(self):
        try:
            return max(1, int(self.settings.get("thin_crew") or 2))
        except (TypeError, ValueError):
            return 2

    def workday(self, s):
        return workday(s, self.holidays)

    def out_on(self, s, names=None):
        """[(trip)] for everyone away on that date, work travel included."""
        return [t for t in self.trips if t["start"] <= s <= t["end"]
                and (names is None or t["person"] in names)]

    def index(self, a, b, names=None):
        """date -> [trips] over a range, for drawing a whole view in one pass."""
        ix = {}
        for t in self.trips:
            if t["end"] < a or t["start"] > b or (names is not None and t["person"] not in names):
                continue
            for x in days(max(a, t["start"]), min(b, t["end"])):
                ix.setdefault(x, []).append(t)
        return ix

    def off_count(self, ix, s):
        """People on leave that workday. Weekends and holidays count as nobody."""
        if not self.workday(s):
            return 0
        return len({t["person"] for t in ix.get(s, []) if KINDS[t["code"]]["off"]})

    def days_off(self, trip, lo="0000-00-00", hi="9999-99-99"):
        return workdays(trip, self.holidays, lo, hi) if KINDS[trip["code"]]["off"] else 0

    # what the editor warns about
    def clashes(self, name, start, end, code):
        """(workdays where the crew would be thin, the other people out then)."""
        if not KINDS[code]["off"] or end < start:
            return 0, []
        others = [n for n in self.names() if n.strip().lower() != name.strip().lower()]
        ix = self.index(start, end, set(others))
        n, who = 0, []
        for x in days(start, end):
            if self.off_count(ix, x) + 1 >= self.thin:
                n += 1
                for t in ix.get(x, []):
                    if KINDS[t["code"]]["off"] and t["person"] not in who:
                        who.append(t["person"])
        return n, who

    def overlaps_own(self, name, start, end, ignore=None):
        """Another trip of this person's that the new dates run into."""
        for t in self.trips_of(name):
            if ignore and same_trip(t, ignore):
                continue
            if t["start"] <= end and t["end"] >= start:
                return t
        return None

    # reports
    def busiest_by_team(self, year):
        """Each team's busiest day in `year`: [(team, (date, count) or None)], by team name.

        A team's own crunch shouldn't hide behind the whole group's numbers, so
        each team is counted on its own. People with no team are "" here.
        """
        return [(t, self.year_stats(year, self.names(t))["busiest"]) for t in self.teams()]

    def year_stats(self, year, names=None):
        a, b, now = f"{year}-01-01", f"{year}-12-31", today()
        names = names if names is not None else self.names()
        rows, by_kind, by_month = [], {}, [dict() for _ in range(12)]
        for n in names:
            taken = planned = count = 0
            for t in self.trips_of(n):
                total = self.days_off(t, a, b)
                if not total:
                    continue
                count += 1
                past = self.days_off(t, a, min(b, add(now, -1)))
                taken += past
                planned += total - past
                by_kind[t["code"]] = by_kind.get(t["code"], 0) + total
                for x in days(max(a, t["start"]), min(b, t["end"])):
                    if self.workday(x):
                        m = by_month[d(x).month - 1]
                        m[n] = m.get(n, 0) + (0.5 if t.get("half") else 1)
            rows.append({"name": n, "trips": count, "taken": taken, "planned": planned,
                         "allowance": self.allowance(n)})
        ix = self.index(a, b, set(names))
        busiest, thin_days, stretches, cur = None, 0, [], None
        for x in days(a, b):
            if not self.workday(x):
                continue
            c = self.off_count(ix, x)
            if c and (busiest is None or c > busiest[1]):
                busiest = (x, c)
            if c >= self.thin:
                thin_days += 1
                who = [t["person"] for t in ix.get(x, []) if KINDS[t["code"]]["off"]]
                if cur:
                    cur["end"], cur["most"] = x, max(cur["most"], c)
                    cur["who"] += [w for w in who if w not in cur["who"]]
                else:
                    cur = {"start": x, "end": x, "most": c, "who": list(dict.fromkeys(who))}
            elif cur:
                stretches.append(cur)
                cur = None
        if cur:
            stretches.append(cur)
        return {"people": rows, "by_kind": by_kind, "by_month": by_month,
                "busiest": busiest, "thin_days": thin_days, "stretches": stretches}

    # Slack
    def digest(self, on=None):
        """The Monday post: who is out this week, who leaves next week."""
        on = on or today()
        wd = d(on).weekday()
        mon = add(on, 0 if wd == 0 else 7 - wd)            # this Monday, or the next one
        fri, mon2, fri2 = add(mon, 4), add(mon, 7), add(mon, 11)

        def line(t):
            half = " (half day)" if t.get("half") else ""
            return (f"• {t['person']}: {KINDS[t['code']]['label'].lower()} "
                    f"{span(t['start'], t['end'])}{half}, back {short(next_workday(t['end'], self.holidays))}")

        this = [t for t in self.trips if t["start"] <= fri and t["end"] >= mon]
        nxt = [t for t in self.trips if t["start"] <= fri2 and t["end"] >= mon2 and t not in this]
        hol = [f"{n} ({short(x)})" for x, n in sorted(self.holidays.items()) if mon <= x <= fri2]
        out = [f"*Expedition: week of {MON[d(mon).month - 1]} {d(mon).day}*", "",
               ":palm_tree: *Out this week*"]
        out += [line(t) for t in sorted(this, key=lambda t: t["start"])] or ["• Everyone is in."]
        out += ["", f":calendar: *Heads-up for next week ({span(mon2, fri2)})*"]
        out += [line(t) for t in sorted(nxt, key=lambda t: t["start"])] or ["• No one new heading out."]
        if hol:
            out += ["", ":classical_building: Holidays: " + ", ".join(hol)]
        return "\n".join(out)


def holiday_runs(holidays):
    """Holidays grouped into runs: [(first, last, name, [days])].

    Days with the same name and nothing but weekends between them are one run,
    so a closure added as Dec 24 – Jan 1 reads as one line, not six.
    """
    runs = []
    for x, name in sorted(holidays.items()):
        last = runs[-1] if runs else None
        # "Holiday" is the name a day gets when nobody named it, so two of those
        # in a row are two holidays (Christmas, Boxing Day), not one closure
        if (last and last[2] == name and name != "Holiday"
                and all(weekend(y) for y in days(add(last[1], 1), add(x, -1)))):
            runs[-1] = (last[0], x, name, last[3] + [x])
        else:
            runs.append((x, x, name, [x]))
    return runs


def same_trip(a, b):
    return all(a.get(k) == b.get(k) for k in ("person", "code", "start", "end"))
