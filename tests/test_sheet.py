"""
Checks for reading and writing the Gantt sheet, without Google.

The grid here has the shape of the team's real sheet: a "2026" tab that starts
on Friday May 1, weekends left blank, H across every row on a holiday. The
names are made up; the layout is not.

Run:  python3 tests/test_sheet.py
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from data import model, sheet          # noqa: E402

HOLIDAYS = {"2026-08-03", "2026-10-12", "2026-12-25", "2026-12-28"}


def grid_2026(rows):
    """A '2026' tab from May 1 to Dec 31. rows = {name: {date: text}}."""
    dates = list(model.days("2026-05-01", "2026-12-31"))
    months = [""] + [model.MONTHS[model.d(x).month - 1] if (model.d(x).day == 1) else "" for x in dates]
    week = [""] + ["MTWTFSS"[model.d(x).weekday()] for x in dates]
    nums = [""] + [str(model.d(x).day) for x in dates]
    grid = [[("NAMES", "")] + [("", "")] * len(dates),
            [(m, "") for m in months], [(w, "") for w in week], [(n, "") for n in nums]]
    for name, marks in rows.items():
        line = [(name, "")]
        for x in dates:
            text = "H" if x in HOLIDAYS else ""
            note = ""
            if x in marks:
                text, note = marks[x] if isinstance(marks[x], tuple) else (marks[x], "")
            line.append((text, note))
        grid.append(line)
    return grid


def weekdays(a, b, text="V"):
    return {x: text for x in model.days(a, b) if not model.weekend(x) and x not in HOLIDAYS}


class ReadTheGrid(unittest.TestCase):
    def setUp(self):
        self.rows = {
            "Ava Lin": {**weekdays("2026-07-20", "2026-07-31"),
                        "2026-11-09": ("V", "dentist")},
            "Ben Ortiz": weekdays("2026-12-21", "2026-12-31"),
            "Cy Park": {"2026-09-14": "P½", **weekdays("2026-09-15", "2026-09-16", "S")},
        }
        self.tab = sheet.parse_year("2026", 0, grid_2026(self.rows))
        self.team = sheet.build_team([self.tab], [])

    def test_columns_are_dates(self):
        self.assertEqual(self.tab.first, "2026-05-01")
        self.assertEqual(self.tab.last, "2026-12-31")
        self.assertEqual(self.tab.cols["2026-05-01"], 1)
        self.assertEqual(self.tab.cols["2026-12-31"], 245)

    def test_people_in_sheet_order(self):
        self.assertEqual(self.team.names(), ["Ava Lin", "Ben Ortiz", "Cy Park"])

    def test_holidays_come_from_H(self):
        self.assertEqual(set(self.team.holidays), HOLIDAYS)

    def test_weekends_and_holidays_bridge_a_trip(self):
        ben = self.team.trips_of("Ben Ortiz")
        self.assertEqual([(t["start"], t["end"]) for t in ben], [("2026-12-21", "2026-12-31")])
        # Christmas and the Boxing Day holiday don't count, nor the weekend.
        self.assertEqual(model.workdays(ben[0], self.team.holidays), 7)

    def test_two_weeks_is_one_trip(self):
        ava = self.team.trips_of("Ava Lin")
        self.assertEqual((ava[0]["start"], ava[0]["end"]), ("2026-07-20", "2026-07-31"))
        self.assertEqual(ava[1]["note"], "dentist")

    def test_half_days_and_kinds(self):
        cy = self.team.trips_of("Cy Park")
        self.assertEqual([(t["code"], t["half"], t["start"], t["end"]) for t in cy],
                         [("P", True, "2026-09-14", "2026-09-14"),
                          ("S", False, "2026-09-15", "2026-09-16")])
        self.assertEqual(self.team.days_off(cy[0]), 0.5)

    def test_cells_people_type_by_hand(self):
        for text, want in [("v", ("V", False)), (" V ", ("V", False)), ("V½", ("V", True)),
                           ("½v", ("V", True)), ("V/2", ("V", True)), ("h", ("H", False)),
                           ("?", (None, False)), ("", (None, False))]:
            self.assertEqual(model.parse_cell(text), want, text)

    def test_settings_tab_adds_team_and_manager(self):
        values = [["Name", "Team", "Days per year", "Manager", "", "Holiday date", "Holiday", "",
                   "Setting", "Value"],
                  ["Ava Lin", "Platform", "15", "yes", "", "2026-08-03", "BC Day", "", "thin_crew", "3"],
                  ["Dee New", "", "", "", "", "", "", "", "allowance", "20"]]
        team = sheet.build_team([self.tab], values)
        self.assertTrue(team.is_manager("ava lin"))
        self.assertFalse(team.is_manager("Ben Ortiz"))
        self.assertEqual(team.person("Ava Lin")["team"], "Platform")
        self.assertEqual(team.allowance("Ava Lin"), 15)
        self.assertEqual(team.allowance("Ben Ortiz"), 20)
        self.assertEqual(team.thin, 3)
        self.assertEqual(team.holidays["2026-08-03"], "BC Day")
        self.assertEqual(team.holidays["2026-10-12"], "Holiday")
        self.assertIn("Dee New", team.names())          # only in the Expedition tab

    def test_settings_round_trip(self):
        values = sheet.settings_rows(self.team)
        people, holidays, settings = sheet.parse_settings(values)
        self.assertEqual([p["name"] for p in people], self.team.names())
        self.assertEqual(set(holidays), HOLIDAYS)
        self.assertEqual(settings["thin_crew"], 2)
        self.assertEqual(settings["admins"], [])

    def test_admins_typed_by_hand(self):
        # someone types the setting straight into the sheet
        _, _, settings = sheet.parse_settings([["Setting", "Value"], ["admins", " Ava Lin ,, Cy Park "]])
        self.assertEqual(settings["admins"], ["Ava Lin", "Cy Park"])


class PlanWrites(unittest.TestCase):
    def setUp(self):
        self.tab = sheet.parse_year("2026", 7, grid_2026({
            "Ava Lin": weekdays("2026-07-20", "2026-07-24"), "Ben Ortiz": {}}))
        self.team = sheet.build_team([self.tab], [])

    def cells(self, writes):
        by_col = {c: x for x, c in self.tab.cols.items()}
        return {by_col[c]: (text, note) for _, r, c, text, note in writes}

    def test_new_trip_marks_workdays_only(self):
        new = {"person": "Ben Ortiz", "code": "V", "start": "2026-12-24", "end": "2026-12-29",
               "half": False, "note": "home"}
        writes, problems = sheet.plan_trip([self.tab], self.team, "Ben Ortiz", None, new)
        self.assertEqual(problems, [])
        self.assertEqual(self.cells(writes), {"2026-12-24": ("V", "home"),
                                              "2026-12-29": ("V", None)})

    def test_move_clears_old_and_writes_new(self):
        old = self.team.trips_of("Ava Lin")[0]
        new = dict(old, start="2026-07-23", end="2026-07-27", code="P")
        writes, _ = sheet.plan_trip([self.tab], self.team, "Ava Lin", old, new)
        got = self.cells(writes)
        self.assertEqual(got["2026-07-20"], ("", ""))
        self.assertEqual(got["2026-07-23"], ("P", ""))
        self.assertEqual(got["2026-07-27"], ("P", None))
        self.assertNotIn("2026-07-25", got)                # Saturday stays blank

    def test_delete_never_clears_a_holiday(self):
        old = {"person": "Ava Lin", "code": "V", "start": "2026-07-31", "end": "2026-08-04", "half": False}
        writes, _ = sheet.plan_trip([self.tab], self.team, "Ava Lin", old, None)
        self.assertNotIn("2026-08-03", self.cells(writes))

    def test_half_day_text(self):
        new = {"person": "Ben Ortiz", "code": "V", "start": "2026-06-05", "end": "2026-06-05", "half": True}
        writes, _ = sheet.plan_trip([self.tab], self.team, "Ben Ortiz", None, new)
        self.assertEqual(self.cells(writes), {"2026-06-05": ("V½", "")})

    def test_next_year_needs_a_tab(self):
        new = {"person": "Ben Ortiz", "code": "V", "start": "2027-01-04", "end": "2027-01-05", "half": False}
        _, problems = sheet.plan_trip([self.tab], self.team, "Ben Ortiz", None, new)
        self.assertEqual(problems, [("year", 2027)])

    def test_before_the_tab_starts_says_so(self):
        new = {"person": "Ben Ortiz", "code": "V", "start": "2026-04-06", "end": "2026-04-06", "half": False}
        with self.assertRaises(sheet.SheetError) as e:
            sheet.plan_trip([self.tab], self.team, "Ben Ortiz", None, new)
        self.assertIn("May 1", str(e.exception))

    def test_new_year_tab_reads_back(self):
        values, dates = sheet.new_year_values(2027, ["Ava Lin", "Ben Ortiz"])
        grid = [[(v, "") for v in row] for row in values]
        tab = sheet.parse_year("2027", 9, grid)
        self.assertEqual((tab.first, tab.last, len(tab.cols)), ("2027-01-01", "2027-12-31", 365))
        self.assertEqual(tab.names, ["Ava Lin", "Ben Ortiz"])

    def test_holiday_on_and_off(self):
        on = sheet.plan_holiday([self.tab], "2026-09-07", True)
        self.assertEqual(len(on), 2)
        off = sheet.plan_holiday([self.tab], "2026-08-03", False)
        self.assertEqual({w[3] for w in off}, {""})

    def test_sheet_links(self):
        self.assertEqual(sheet.sheet_id_from(
            "https://docs.google.com/spreadsheets/d/1abcDEF_ghi-JKLmnopqrstuvwx/edit?gid=0#gid=0"),
            "1abcDEF_ghi-JKLmnopqrstuvwx")
        self.assertEqual(sheet.sheet_id_from("not a link"), "")


class Reports(unittest.TestCase):
    def setUp(self):
        tab = sheet.parse_year("2026", 0, grid_2026({
            "Ava Lin": weekdays("2026-07-20", "2026-07-31"),
            "Ben Ortiz": weekdays("2026-07-27", "2026-08-07"),
            "Cy Park": {}}))
        self.team = sheet.build_team([tab], [])

    def test_thin_crew(self):
        stats = self.team.year_stats(2026)
        self.assertEqual(stats["thin_days"], 5)            # Jul 27-31 both out
        self.assertEqual(stats["busiest"], ("2026-07-27", 2))
        self.assertEqual([(s["start"], s["end"]) for s in stats["stretches"]],
                         [("2026-07-27", "2026-07-31")])

    def test_clash_warning(self):
        n, who = self.team.clashes("Cy Park", "2026-07-20", "2026-07-21", "V")
        self.assertEqual((n, who), (2, ["Ava Lin"]))
        self.assertEqual(self.team.clashes("Cy Park", "2026-07-20", "2026-07-21", "T"), (0, []))

    def test_digest(self):
        text = self.team.digest("2026-07-24")              # a Friday: next Monday's post
        self.assertIn("week of Jul 27", text)
        self.assertIn("Ava Lin: vacation Jul 20–31, back Mon, Aug 3".replace("Mon, Aug 3", "Tue, Aug 4"), text)
        self.assertIn("Ben Ortiz", text)


if __name__ == "__main__":
    unittest.main()
