"""
A stand-in for gspread's Spreadsheet, held in memory, so `Sheet` can be run end
to end — reads, writes, new year tabs, removed rows — without touching Google.

It answers only the calls `data.sheet.Sheet` makes, the way the Sheets API
answers them. Anything else raises, so a new call can't pass by accident.
"""

import re

from data import sheet as sheet_mod


def _col(letters):
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


class FakeBook:
    def __init__(self):
        self.sheets = []           # {"id", "title", "cells": {(r, c): [text, note]}, "codes": set()}
        self.calls = []

    # building one
    def add_tab(self, title, grid):
        tab = {"id": len(self.sheets) * 11 + 3, "title": title, "cells": {}, "codes": set()}
        for r, row in enumerate(grid):
            for c, cell in enumerate(row):
                text, note = cell if isinstance(cell, tuple) else (cell, "")
                if text or note:
                    tab["cells"][(r, c)] = [str(text), note]
        self.sheets.append(tab)
        return tab

    def tab(self, title=None, sid=None):
        return next(t for t in self.sheets if t["title"] == title or t["id"] == sid)

    def text(self, title, r, c):
        return self.tab(title)["cells"].get((r, c), ["", ""])[0]

    def note(self, title, r, c):
        return self.tab(title)["cells"].get((r, c), ["", ""])[1]

    # what Sheet calls
    def fetch_sheet_metadata(self, params=None):
        params = params or {}
        self.calls.append(("meta", params.get("ranges")))
        if "ranges" not in params:
            return {"sheets": [{"properties": {"title": t["title"], "sheetId": t["id"], "index": i}}
                               for i, t in enumerate(self.sheets)]}
        out = []
        for rng in params["ranges"]:
            title = re.match(r"'(.+)'!", rng).group(1)
            t = self.tab(title)
            rows = max([r for r, _ in t["cells"]] + [-1]) + 1
            data = []
            for r in range(rows):
                width = max([c for rr, c in t["cells"] if rr == r] + [-1]) + 1
                vals = []
                for c in range(width):
                    text, note = t["cells"].get((r, c), ["", ""])
                    v = {}
                    if text:
                        v["formattedValue"] = text
                    if note:
                        v["note"] = note
                    vals.append(v)
                data.append({"values": vals} if vals else {})
            rules = [{"booleanRule": {"condition": {"type": "TEXT_CONTAINS",
                                                    "values": [{"userEnteredValue": code}]}}}
                     for code in sorted(t["codes"])]
            out.append({"properties": {"sheetId": t["id"], "title": t["title"]},
                        "conditionalFormats": rules, "data": [{"rowData": data}]})
        return {"sheets": out}

    def values_get(self, rng):
        title = re.match(r"'(.+)'!", rng).group(1)
        t = self.tab(title)
        rows = max([r for r, _ in t["cells"]] + [-1]) + 1
        return {"values": [[t["cells"].get((r, c), [""])[0]
                            for c in range(max([cc for rr, cc in t["cells"] if rr == r] + [-1]) + 1)]
                           for r in range(rows)]}

    def values_update(self, rng, params=None, body=None):
        m = re.match(r"'(.+)'!([A-Z]+)(\d+)", rng)
        t, c0, r0 = self.tab(m.group(1)), _col(m.group(2)), int(m.group(3)) - 1
        for r, row in enumerate(body["values"]):
            for c, v in enumerate(row):
                key = (r0 + r, c0 + c)
                if v in ("", None):
                    t["cells"].pop(key, None)
                else:
                    t["cells"][key] = [str(v), t["cells"].get(key, ["", ""])[1]]

    def values_clear(self, rng):
        self.tab(re.match(r"'(.+)'!", rng).group(1))["cells"].clear()

    def batch_update(self, body):
        replies = []
        for req in body["requests"]:
            (kind, x), = req.items()
            self.calls.append((kind,))
            if kind == "updateCells":
                t = self.tab(sid=x["start"]["sheetId"])
                key = (x["start"]["rowIndex"], x["start"]["columnIndex"])
                value = x["rows"][0]["values"][0]
                cell = t["cells"].setdefault(key, ["", ""])
                if "userEnteredValue" in x["fields"]:
                    cell[0] = value.get("userEnteredValue", {}).get("stringValue", "")
                if "note" in x["fields"]:
                    cell[1] = value.get("note", "")
                if cell == ["", ""]:
                    t["cells"].pop(key)
                replies.append({})
            elif kind == "addSheet":
                tab = self.add_tab(x["properties"]["title"], [])
                replies.append({"addSheet": {"properties": {"sheetId": tab["id"]}}})
            elif kind == "deleteDimension":
                t = self.tab(sid=x["range"]["sheetId"])
                gone = x["range"]["startIndex"]
                t["cells"] = {((r - 1) if r > gone else r, c): v
                              for (r, c), v in t["cells"].items() if r != gone}
                replies.append({})
            elif kind == "addConditionalFormatRule":
                t = self.tab(sid=x["rule"]["ranges"][0]["sheetId"])
                t["codes"].add(x["rule"]["booleanRule"]["condition"]["values"][0]["userEnteredValue"])
                replies.append({})
            elif kind in ("updateDimensionProperties", "repeatCell", "mergeCells"):
                replies.append({})
            else:
                raise AssertionError(f"FakeBook doesn't know {kind}")
        return {"replies": replies}


class FakeSheet(sheet_mod.Sheet):
    """`Sheet` over a FakeBook instead of Google."""

    def __init__(self, book):
        self.book = book
        self.tabs, self.has_settings, self.team = [], False, sheet_mod.model.Team()
        self._settings_id = None
