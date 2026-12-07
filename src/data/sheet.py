"""
The shared Google Sheet: reading it into a Team, and writing changes back.

The sheet is the Gantt chart the team already kept by hand, and it stays one.
Each year has a tab named for it ("2026"):

    row 1   NAMES
    row 2   month names, over the first day of each month
    row 3   weekday letters
    row 4   day numbers
    row 5+  one person per row: name in column A, then a letter per day

    V vacation · P personal · S sick · T work travel · H holiday · V½ half day

Only workdays get a letter; weekends stay blank and holidays get H in every
row. The app reads and writes exactly that, so the sheet still reads the way it
always did and anyone can keep typing into it.

The things the grid has no room for (teams, managers, holiday names, the
thin-crew threshold) live in one more tab, "Expedition", which the app makes
the first time it needs it.

The layout code (parse_year, plan_*) is plain Python over lists, so it is
tested without Google. `Sheet` is the thin part that talks to the API.
"""

import json, os, re

from data import model
from data.model import HOLIDAY, KINDS, MONTHS

SETTINGS_TAB = "Expedition"
PEOPLE_HEAD = ["Name", "Team", "Days per year", "Manager"]
HOLIDAY_HEAD = ["Holiday date", "Holiday"]
SETTING_HEAD = ["Setting", "Value"]
HEAD_ROWS = 4                       # NAMES, months, weekdays, day numbers
GRID_RANGE = "A1:NF400"             # 1 name column + up to 366 days, 400 people

# Colours that match the sheet as it was made by hand, so a tab the app adds
# looks like the ones a person made.
WEEKEND = {"red": 0.7176471, "green": 0.7176471, "blue": 0.7176471}
CODE_COLOURS = {
    "V": {"red": 0.9019608, "green": 0.72156864, "blue": 0.6862745},
    "H": {"red": 0.7176471, "green": 0.88235295, "blue": 0.8039216},
    "P": {"red": 0.98, "green": 0.85, "blue": 0.6},
    "S": {"red": 0.85, "green": 0.8, "blue": 0.93},
    "T": {"red": 0.74, "green": 0.84, "blue": 0.95},
}
MONTH_COLOURS = ["#C9DAF8", "#D9EAD3", "#FCE5CD", "#EAD1DC", "#D5A6BD", "#FFF2CC",
                 "#D0E0E3", "#F4CCCC", "#D9D2E9", "#FCE5CD", "#CFE2F3", "#B6D7A8"]


class SheetError(Exception):
    """Something a person can fix, said in words they can act on."""


def sheet_id_from(url):
    m = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", url or "")
    if m:
        return m.group(1)
    return url.strip() if re.fullmatch(r"[A-Za-z0-9_-]{20,}", (url or "").strip()) else ""


def service_account_email(path):
    try:
        with open(path) as fh:
            return json.load(fh).get("client_email", "")
    except (OSError, ValueError, AttributeError):
        return ""


# ── reading a year tab ────────────────────────────────────────────────────────

class YearTab:
    def __init__(self, title, sheet_id, year):
        self.title, self.sheet_id, self.year = title, sheet_id, year
        self.cols = {}               # date -> column index
        self.rows = {}               # name.lower() -> row index
        self.row_name = {}           # row index -> name.lower()
        self.names = []              # in sheet order
        self.cells = {}              # (row, col) -> (text, note)
        self.last_row = HEAD_ROWS - 1
        self.codes = set()           # letters that already have a colour rule

    @property
    def first(self):
        return min(self.cols) if self.cols else ""

    @property
    def last(self):
        return max(self.cols) if self.cols else ""


def _month_of(text):
    t = (text or "").strip().lower()[:3]
    for i, m in enumerate(MONTHS):
        if t and m.lower().startswith(t):
            return i + 1
    return 0


def parse_year(title, sheet_id, grid):
    """A year tab from its cells: grid[row][col] = (text, note)."""
    tab = YearTab(title, sheet_id, int(title))
    cell = lambda r, c: grid[r][c] if r < len(grid) and c < len(grid[r]) else ("", "")
    month = 0
    width = max((len(r) for r in grid[:HEAD_ROWS]), default=0)
    for c in range(1, width):
        month = _month_of(cell(1, c)[0]) or month
        day = (cell(3, c)[0] or "").strip()
        if month and day.isdigit():
            try:
                tab.cols[model.iso(model.date(tab.year, month, int(day)))] = c
            except ValueError:
                pass                       # 31 June: a typo, not a day
    for r in range(HEAD_ROWS, len(grid)):
        name = (cell(r, 0)[0] or "").strip()
        if not name:
            continue
        tab.rows.setdefault(name.lower(), r)
        tab.row_name[r] = name.lower()
        tab.names.append(name)
        tab.last_row = r
        for c, (text, note) in enumerate(grid[r]):
            if c and (text or note):
                tab.cells[(r, c)] = (text or "", note or "")
    return tab


def parse_settings(rows):
    """(people, holidays, settings) from the Expedition tab's values."""
    head = [str(h).strip().lower() for h in (rows[0] if rows else [])]

    def col(name):
        return head.index(name.lower()) if name.lower() in head else -1

    def get(row, c):
        return str(row[c]).strip() if 0 <= c < len(row) else ""

    people, holidays, settings = [], {}, {}
    cn, ct, ca, cm = (col(h) for h in PEOPLE_HEAD)
    chd, chn = (col(h) for h in HOLIDAY_HEAD)
    ck, cv = (col(h) for h in SETTING_HEAD)
    for row in rows[1:]:
        if get(row, cn):
            allowance = get(row, ca)
            try:
                allowance = float(allowance) if allowance else None
                allowance = int(allowance) if allowance is not None and allowance.is_integer() else allowance
            except ValueError:
                allowance = None
            people.append({"name": get(row, cn), "team": get(row, ct), "allowance": allowance,
                           "manager": get(row, cm).lower() in ("yes", "y", "true", "x", "✓", "1")})
        day = get(row, chd)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            holidays[day] = get(row, chn) or "Holiday"
        key = get(row, ck)
        if key:
            settings[key] = get(row, cv)
    out = {"admins": [a.strip() for a in settings.get("admins", "").split(",") if a.strip()],
           "override_key": settings.get("override_key", "")}       # a hash; see data/identity.py
    if settings.get("thin_crew", "").isdigit():
        out["thin_crew"] = int(settings["thin_crew"])
    try:
        out["allowance"] = float(settings["allowance"]) if settings.get("allowance") else None
        if out["allowance"] is not None and out["allowance"].is_integer():
            out["allowance"] = int(out["allowance"])
    except ValueError:
        out["allowance"] = None
    return people, holidays, out


def settings_rows(team):
    """The Expedition tab's values from a Team, as written back."""
    left = [PEOPLE_HEAD] + [[p["name"], p.get("team") or "",
                             "" if p.get("allowance") in (None, "") else p["allowance"],
                             "yes" if p.get("manager") else ""] for p in team.people]
    mid = [HOLIDAY_HEAD] + [[k, v] for k, v in sorted(team.holidays.items())]
    right = [SETTING_HEAD, ["thin_crew", team.settings.get("thin_crew", 2)],
             ["allowance", "" if team.settings.get("allowance") is None else team.settings["allowance"]],
             ["admins", ", ".join(team.settings.get("admins") or [])],
             ["override_key", team.settings.get("override_key") or ""]]
    n = max(len(left), len(mid), len(right))
    pad = lambda block, w, i: block[i] if i < len(block) else [""] * w
    return [pad(left, 4, i) + [""] + pad(mid, 2, i) + [""] + pad(right, 2, i) for i in range(n)]


def build_team(tabs, settings_values):
    """Everything on the sheet as one Team."""
    people, named_holidays, settings = parse_settings(settings_values)
    holidays = dict(named_holidays)
    marked = {}                                   # name.lower() -> {date: (code, half, note)}
    display = {}
    for tab in sorted(tabs, key=lambda t: t.year):
        by_col = {c: x for x, c in tab.cols.items()}
        for name in tab.names:
            display.setdefault(name.lower(), name)
        for (r, c), (text, note) in tab.cells.items():
            day = by_col.get(c)
            if not day:
                continue
            code, half = model.parse_cell(text)
            if code == HOLIDAY:
                holidays.setdefault(day, "Holiday")
            elif code:
                name = tab.row_name.get(r)
                if not name:
                    continue
                marked.setdefault(name, {})[day] = (code, half, note)

    # People: the sheet's rows in order, newest tab first, then anyone only the
    # Expedition tab knows about. The Expedition tab adds team and manager.
    extra = {p["name"].strip().lower(): p for p in people}
    order = []
    for tab in sorted(tabs, key=lambda t: -t.year):
        for name in tab.names:
            if name.lower() not in [o.lower() for o in order]:
                order.append(name)
    for p in people:
        if p["name"].lower() not in [o.lower() for o in order]:
            order.append(p["name"])
    roster = []
    for name in order:
        info = extra.get(name.lower(), {})
        roster.append({"name": display.get(name.lower(), name), "team": info.get("team", ""),
                       "allowance": info.get("allowance"), "manager": info.get("manager", False)})

    trips = []
    for key, days_ in marked.items():
        trips += model.trips_from_days(display.get(key, key), days_, holidays)
    return model.Team(roster, trips, holidays, settings)


# ── planning writes ───────────────────────────────────────────────────────────

def tab_for(tabs, day):
    return next((t for t in tabs if day in t.cols), None)


def plan_trip(tabs, team, person, old=None, new=None):
    """The cells to change to turn `old` into `new` for one person.

    Returns (writes, problems): writes are (tab, row, col, text, note|None),
    where note None leaves the cell's note alone. Problems are things that must
    be fixed first: a year with no tab, or a person missing from a tab.
    """
    cells, problems = {}, []
    if old:
        for day in model.marked_days(old, team.holidays):
            tab = tab_for(tabs, day)
            row = tab.rows.get(person.lower()) if tab else None
            if row is None:
                continue
            text, _ = tab.cells.get((row, tab.cols[day]), ("", ""))
            code, _ = model.parse_cell(text)
            if code in KINDS:                       # never wipe someone's H by mistake
                cells[(tab.title, row, tab.cols[day])] = (tab, "", "")
    if new:
        first = True
        for day in model.marked_days(new, team.holidays):
            tab = tab_for(tabs, day)
            if not tab:
                year = int(day[:4])
                have = next((t for t in tabs if t.year == year), None)
                if have:
                    raise SheetError(f"The {year} tab only runs from {model.short(have.first)} "
                                     f"to {model.short(have.last)}, so {model.short(day)} can't go in it.")
                problems.append(("year", year))
                continue
            row = tab.rows.get(person.lower())
            if row is None:
                problems.append(("row", tab.title))
                continue
            note = (new.get("note") or "") if first else None
            cells[(tab.title, row, tab.cols[day])] = (tab, model.cell_text(new["code"], new.get("half")), note)
            first = False
    writes = [(tab, r, c, text, note) for (_, r, c), (tab, text, note) in sorted(cells.items(), key=lambda kv: kv[0])]
    return writes, list(dict.fromkeys(problems))


def plan_holiday(tabs, day, on):
    """H in every row on `day` (on) or cleared (off)."""
    tab = tab_for(tabs, day)
    if not tab:
        return []
    c = tab.cols[day]
    out = []
    for r in tab.rows.values():
        text, _ = tab.cells.get((r, c), ("", ""))
        code, _ = model.parse_cell(text)
        if on:
            out.append((tab, r, c, HOLIDAY, None))
        elif code == HOLIDAY:
            out.append((tab, r, c, "", None))
    return out


def cell_request(tab, row, col, text, note):
    value = {"userEnteredValue": {"stringValue": text}} if text else {}
    fields = "userEnteredValue"
    if note is not None:
        value["note"] = note
        fields += ",note"
    return {"updateCells": {"start": {"sheetId": tab.sheet_id, "rowIndex": row, "columnIndex": col},
                            "rows": [{"values": [value]}], "fields": fields}}


def colour_rule_requests(tab, codes):
    """Conditional-format rules for letters this tab doesn't colour yet."""
    out = []
    for code in sorted(set(codes) - tab.codes):
        if code not in CODE_COLOURS:
            continue
        out.append({"addConditionalFormatRule": {"index": 0, "rule": {
            "ranges": [{"sheetId": tab.sheet_id, "startRowIndex": HEAD_ROWS, "endRowIndex": 400,
                        "startColumnIndex": 1, "endColumnIndex": 1 + 366}],
            "booleanRule": {"condition": {"type": "TEXT_CONTAINS",
                                          "values": [{"userEnteredValue": code}]},
                            "format": {"backgroundColor": CODE_COLOURS[code]}}}}})
        tab.codes.add(code)
    return out


def new_year_values(year, names):
    """Rows 1-4 and the names for a fresh year tab running Jan 1 – Dec 31."""
    dates = list(model.days(f"{year}-01-01", f"{year}-12-31"))
    months = [""] + [MONTHS[model.d(x).month - 1] if model.d(x).day == 1 else "" for x in dates]
    week = [""] + ["MTWTFSS"[model.d(x).weekday()] for x in dates]
    nums = [""] + [str(model.d(x).day) for x in dates]
    return [["NAMES"] + [""] * len(dates), months, week, nums] + [[n] for n in names], dates


def _hex(c):
    c = c.lstrip("#")
    return {"red": int(c[0:2], 16) / 255, "green": int(c[2:4], 16) / 255, "blue": int(c[4:6], 16) / 255}


def new_year_format(sheet_id, dates, rows):
    """Weekend shading, month bands, bold headers and narrow day columns."""
    reqs = [
        {"updateDimensionProperties": {"range": {"sheetId": sheet_id, "dimension": "COLUMNS",
                                                 "startIndex": 0, "endIndex": 1},
                                       "properties": {"pixelSize": 105}, "fields": "pixelSize"}},
        {"updateDimensionProperties": {"range": {"sheetId": sheet_id, "dimension": "COLUMNS",
                                                 "startIndex": 1, "endIndex": 1 + len(dates)},
                                       "properties": {"pixelSize": 20}, "fields": "pixelSize"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": HEAD_ROWS},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True},
                                                       "horizontalAlignment": "CENTER"}},
                        "fields": "userEnteredFormat(textFormat,horizontalAlignment)"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startColumnIndex": 0, "endColumnIndex": 1},
                        "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                        "fields": "userEnteredFormat.textFormat"}},
        {"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": HEAD_ROWS, "endRowIndex": rows,
                                  "startColumnIndex": 1, "endColumnIndex": 1 + len(dates)},
                        "cell": {"userEnteredFormat": {"horizontalAlignment": "CENTER"}},
                        "fields": "userEnteredFormat.horizontalAlignment"}},
    ]
    for i, x in enumerate(dates):
        if model.weekend(x):
            reqs.append({"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": rows,
                                                  "startColumnIndex": 1 + i, "endColumnIndex": 2 + i},
                                        "cell": {"userEnteredFormat": {"backgroundColor": WEEKEND}},
                                        "fields": "userEnteredFormat.backgroundColor"}})
    start = 0
    for i, x in enumerate(dates + ["9999-12-31"]):
        if i and (i == len(dates) or model.d(x).day == 1):
            month = model.d(dates[start]).month
            reqs.append({"mergeCells": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 2,
                                                  "startColumnIndex": 1 + start, "endColumnIndex": 1 + i},
                                        "mergeType": "MERGE_ALL"}})
            reqs.append({"repeatCell": {"range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": 2,
                                                  "startColumnIndex": 1 + start, "endColumnIndex": 1 + i},
                                        "cell": {"userEnteredFormat": {"backgroundColor": _hex(MONTH_COLOURS[month - 1])}},
                                        "fields": "userEnteredFormat.backgroundColor"}})
            start = i
    return reqs


# ── talking to Google ─────────────────────────────────────────────────────────

def describe_error(exc, creds_path=""):
    """Any exception from here, as something a person can act on."""
    if isinstance(exc, SheetError):
        return str(exc)
    email = service_account_email(creds_path) if creds_path else ""
    share = f"\n\nShare the sheet with {email} as an Editor." if email else ""
    if isinstance(exc, FileNotFoundError):
        return "No key file yet. Choose one in Settings."
    try:
        import gspread
        import google.auth.exceptions as gauth
    except ImportError:
        return f"{type(exc).__name__}: {exc}"
    if isinstance(exc, (gspread.exceptions.SpreadsheetNotFound, gspread.exceptions.NoValidUrlKeyFound)):
        return "Couldn't find that Google Sheet. Check the link in Settings." + share
    if isinstance(exc, gspread.exceptions.APIError):
        code = getattr(exc.response, "status_code", 0)
        if code == 403:
            return "The key can read the sheet but not change it." + share
        if code == 404:
            return "Couldn't find that Google Sheet. Check the link in Settings." + share
        if code == 429:
            return "Google Sheets is busy. Wait a minute and try again."
        return f"Google Sheets said {code}."
    if isinstance(exc, gauth.RefreshError):
        return "Google rejected the key file. It may have been deleted. Choose a new one in Settings."
    if isinstance(exc, (gauth.TransportError, OSError)):
        return "Couldn't reach Google. Check your internet connection."
    return f"{type(exc).__name__}: {exc}"


class Sheet:
    """One open spreadsheet. Every method blocks: call them off the UI thread."""

    def __init__(self, url, creds_path):
        import gspread
        if not os.path.exists(creds_path):
            raise FileNotFoundError(creds_path)
        key = sheet_id_from(url)
        if not key:
            raise SheetError("That doesn't look like a Google Sheet link. Copy it from the "
                             "browser's address bar while the sheet is open.")
        self.book = gspread.service_account(filename=creds_path).open_by_key(key)
        self.tabs, self.has_settings, self.team = [], False, model.Team()
        self._settings_id = None

    # reading
    def load(self):
        meta = self.book.fetch_sheet_metadata(params={"fields": "sheets.properties(sheetId,title)"})
        titles = [(s["properties"]["title"], s["properties"]["sheetId"]) for s in meta.get("sheets", [])]
        years = [(t, i) for t, i in titles if re.fullmatch(r"\d{4}", t.strip())]
        self._settings_id = next((i for t, i in titles if t == SETTINGS_TAB), None)
        ranges = [f"'{t}'!{GRID_RANGE}" for t, _ in years]
        tabs = []
        if ranges:
            data = self.book.fetch_sheet_metadata(params={
                "ranges": ranges, "includeGridData": "true",
                "fields": "sheets(properties(sheetId,title),conditionalFormats(booleanRule(condition)),"
                          "data(rowData(values(formattedValue,note))))"})
            for s in data.get("sheets", []):
                grid = [[(v.get("formattedValue", ""), v.get("note", "")) for v in row.get("values", [])]
                        for row in (s.get("data") or [{}])[0].get("rowData", [])]
                tab = parse_year(s["properties"]["title"].strip(), s["properties"]["sheetId"], grid)
                for rule in s.get("conditionalFormats", []):
                    cond = rule.get("booleanRule", {}).get("condition", {})
                    if cond.get("type") == "TEXT_CONTAINS":
                        tab.codes |= {v.get("userEnteredValue", "").upper() for v in cond.get("values", [])}
                tabs.append(tab)
        settings = []
        if self._settings_id is not None:
            settings = self.book.values_get(f"'{SETTINGS_TAB}'!A1:J500").get("values", [])
        self.tabs, self.has_settings = tabs, self._settings_id is not None
        self.team = build_team(tabs, settings)
        return self.team

    # writing
    def _apply(self, writes, extra=()):
        reqs = list(extra)
        by_tab = {}
        for tab, r, c, text, note in writes:
            reqs.append(cell_request(tab, r, c, text, note))
            if text:
                by_tab.setdefault(tab.title, (tab, set()))[1].add(text[0])
        for tab, codes in by_tab.values():
            reqs = colour_rule_requests(tab, codes) + reqs
        if reqs:
            self.book.batch_update({"requests": reqs})

    def save_trip(self, person, old=None, new=None):
        """Replace `old` with `new` (either may be None) and reload."""
        self.load()
        if old:                               # find it again as the sheet has it now
            old = next((t for t in self.team.trips_of(person) if model.same_trip(t, old)), old)
        for _ in range(3):
            writes, problems = plan_trip(self.tabs, self.team, person, old, new)
            if not problems:
                break
            for kind, what in problems:
                if kind == "year":
                    self.add_year(what)
                else:
                    self._add_rows([t for t in self.tabs if t.title == what], person)
            self.load()
        else:
            raise SheetError("Couldn't make room for that in the sheet. Try again.")
        self._apply(writes)
        return self.load()

    def _add_rows(self, tabs, name):
        writes = []
        for tab in tabs:
            if name.lower() in tab.rows:
                continue
            tab.last_row += 1
            writes.append((tab, tab.last_row, 0, name, None))
            tab.rows[name.lower()] = tab.last_row
            tab.row_name[tab.last_row] = name.lower()
        self._apply(writes)

    def add_year(self, year):
        """A new year tab, Jan 1 to Dec 31, with everyone on it."""
        values, dates = new_year_values(year, [p["name"] for p in self.team.people])
        later = sorted((t for t in self.tabs if t.year > year), key=lambda t: t.year)
        index = None
        if later:
            meta = self.book.fetch_sheet_metadata(params={"fields": "sheets.properties(sheetId,index)"})
            index = next(s["properties"]["index"] for s in meta["sheets"]
                         if s["properties"]["sheetId"] == later[0].sheet_id)
        props = {"title": str(year), "gridProperties": {"rowCount": 400, "columnCount": 1 + len(dates),
                                                       "frozenColumnCount": 1}}
        if index is not None:
            props["index"] = index
        res = self.book.batch_update({"requests": [{"addSheet": {"properties": props}}]})
        sid = res["replies"][0]["addSheet"]["properties"]["sheetId"]
        self.book.values_update(f"'{year}'!A1", params={"valueInputOption": "RAW"}, body={"values": values})
        tab = YearTab(str(year), sid, year)
        fmt = new_year_format(sid, dates, len(values))
        self.book.batch_update({"requests": fmt + colour_rule_requests(tab, CODE_COLOURS)})
        return tab

    def save_settings(self, team):
        """Write the Expedition tab from `team` (people, holidays, settings)."""
        if self._settings_id is None:
            res = self.book.batch_update({"requests": [{"addSheet": {"properties": {
                "title": SETTINGS_TAB, "gridProperties": {"rowCount": 500, "columnCount": 10,
                                                          "frozenRowCount": 1}}}}]})
            self._settings_id = res["replies"][0]["addSheet"]["properties"]["sheetId"]
            self.book.batch_update({"requests": [{"repeatCell": {
                "range": {"sheetId": self._settings_id, "startRowIndex": 0, "endRowIndex": 1},
                "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                "fields": "userEnteredFormat.textFormat"}}]})
        self.book.values_clear(f"'{SETTINGS_TAB}'!A1:J500")
        self.book.values_update(f"'{SETTINGS_TAB}'!A1", params={"valueInputOption": "RAW"},
                                body={"values": settings_rows(team)})
        self.has_settings = True

    def set_holiday(self, day, name, on):
        return self.set_holidays([day], name, on)

    def set_holidays(self, days, name, on):
        """Add (on) or remove holidays on several days at once, e.g. a winter closure.

        Weekends are skipped: they're never workdays, so a holiday there means nothing.
        A range that runs into a year with no tab yet makes that tab first.
        """
        days = sorted({x for x in days if not model.weekend(x)})
        self.load()
        if on:
            missing = sorted({int(x[:4]) for x in days if not tab_for(self.tabs, x)})
            for year in missing:
                self.add_year(year)
            if missing:
                self.load()
        team = self.team
        writes = []
        for x in days:
            if on:
                team.holidays[x] = name or "Holiday"
            else:
                team.holidays.pop(x, None)
            writes += plan_holiday(self.tabs, x, on)
        self._apply(writes)
        self.save_settings(team)
        return self.load()

    def save_people(self, people, settings=None, renames=()):
        """The roster as edited in Settings: new rows, renames, removals, team info."""
        self.load()
        team = self.team
        this_year = model.today()[:4]
        current = [t for t in self.tabs if str(t.year) >= this_year]
        writes = []
        for old, new in renames:
            for tab in self.tabs:
                r = tab.rows.get(old.lower())
                if r is not None:
                    writes.append((tab, r, 0, new, None))
        self._apply(writes)
        self.load()
        wanted = {p["name"].lower() for p in people}
        for p in people:
            self._add_rows(current, p["name"])
        gone = [n for n in team.names() if n.lower() not in wanted]
        deletes = []
        for tab in current:
            for n in gone:
                r = tab.rows.get(n.lower())
                if r is not None:
                    deletes.append((tab.sheet_id, r))
        reqs = [{"deleteDimension": {"range": {"sheetId": sid, "dimension": "ROWS",
                                               "startIndex": r, "endIndex": r + 1}}}
                for sid, r in sorted(deletes, key=lambda x: -x[1])]
        if reqs:
            self.book.batch_update({"requests": reqs})
        team.people = [dict(p) for p in people]
        if settings:
            team.settings.update(settings)
        self.save_settings(team)
        return self.load()
