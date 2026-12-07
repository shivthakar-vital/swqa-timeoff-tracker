"""
End-to-end checks of writing to the sheet: `Sheet` against an in-memory book
shaped like the team's real one. These are the changes people make every day,
so each test reads the sheet back the way the app would and checks the cells.

Run:  python3 tests/test_writes.py
"""

import os
import sys
import unittest

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)

from data import identity, model, sheet        # noqa: E402
from fake_sheet import FakeBook, FakeSheet     # noqa: E402
from test_sheet import grid_2026, weekdays     # noqa: E402


class Writes(unittest.TestCase):
    def setUp(self):
        self.book = FakeBook()
        self.book.add_tab("2026", grid_2026({"Ava Lin": weekdays("2026-07-20", "2026-07-24"),
                                             "Ben Ortiz": {}}))
        self.book.tab("2026")["codes"] = {"V", "H"}
        self.s = FakeSheet(self.book)
        self.team = self.s.load()
        self.col = {x: c for x, c in self.s.tabs[0].cols.items()}

    def trips(self, name):
        return [(t["code"], t["start"], t["end"], t.get("half"), t.get("note"))
                for t in self.s.team.trips_of(name)]

    def test_add_then_read_back(self):
        new = {"person": "Ben Ortiz", "code": "P", "start": "2026-09-10", "end": "2026-09-14",
               "half": False, "note": "moving house"}
        self.s.save_trip("Ben Ortiz", None, new)
        self.assertEqual(self.trips("Ben Ortiz"), [("P", "2026-09-10", "2026-09-14", False, "moving house")])
        self.assertEqual(self.book.text("2026", 5, self.col["2026-09-12"]), "")     # Saturday
        self.assertIn("P", self.book.tab("2026")["codes"])                        # colour rule added

    def test_change_and_delete(self):
        old = self.s.team.trips_of("Ava Lin")[0]
        self.s.save_trip("Ava Lin", old, dict(old, start="2026-07-22", end="2026-07-28"))
        self.assertEqual(self.trips("Ava Lin"), [("V", "2026-07-22", "2026-07-28", False, "")])
        self.s.save_trip("Ava Lin", self.s.team.trips_of("Ava Lin")[0], None)
        self.assertEqual(self.trips("Ava Lin"), [])
        self.assertEqual(self.book.text("2026", 4, self.col["2026-08-03"]), "H")    # holiday kept

    def test_next_year_makes_a_tab(self):
        new = {"person": "Ben Ortiz", "code": "V", "start": "2027-01-04", "end": "2027-01-08", "half": False}
        self.s.save_trip("Ben Ortiz", None, new)
        self.assertIn("2027", [t["title"] for t in self.book.sheets])
        self.assertEqual(self.trips("Ben Ortiz"), [("V", "2027-01-04", "2027-01-08", False, "")])
        self.assertEqual(self.s.team.names(), ["Ava Lin", "Ben Ortiz"])

    def test_holiday_on_off_and_settings_tab(self):
        self.s.set_holiday("2026-09-07", "Labour Day", True)
        self.assertEqual(self.s.team.holidays["2026-09-07"], "Labour Day")
        self.assertEqual(self.book.text("2026", 4, self.col["2026-09-07"]), "H")
        self.assertIn(sheet.SETTINGS_TAB, [t["title"] for t in self.book.sheets])
        self.s.set_holiday("2026-09-07", "", False)
        self.assertNotIn("2026-09-07", self.s.team.holidays)
        self.assertEqual(self.book.text("2026", 5, self.col["2026-09-07"]), "")

    def test_people_add_rename_remove(self):
        people = [{"name": "Ava Lin", "team": "Platform", "allowance": 15, "manager": True},
                  {"name": "Ben O.", "team": "", "allowance": None, "manager": False},
                  {"name": "Cy Park", "team": "Platform", "allowance": None, "manager": False}]
        self.s.save_people(people, {"thin_crew": 3}, renames=[("Ben Ortiz", "Ben O.")])
        t = self.s.team
        self.assertEqual(t.names(), ["Ava Lin", "Ben O.", "Cy Park"])
        self.assertTrue(t.is_manager("Ava Lin"))
        self.assertEqual(t.thin, 3)
        self.assertEqual(t.allowance("Ava Lin"), 15)
        self.s.save_people(people[:2])                     # Cy removed
        self.assertEqual(self.s.team.names(), ["Ava Lin", "Ben O."])
        self.assertEqual(self.trips("Ava Lin")[0][1:3], ("2026-07-20", "2026-07-24"))   # rows didn't shift

    def test_admins_round_trip_and_permissions(self):
        self.s.save_people([dict(p) for p in self.s.team.people], {"admins": ["ben ortiz"]})
        t = self.s.team
        self.assertEqual(t.settings["admins"], ["ben ortiz"])
        self.assertTrue(t.is_admin("Ben Ortiz"))            # any case
        self.assertTrue(t.can_manage("Ben Ortiz"))
        self.assertFalse(t.is_manager("Ben Ortiz"))         # not the team's manager
        self.assertFalse(t.can_manage("Ava Lin"))
        # a later save that doesn't mention admins keeps them
        self.s.save_people([dict(p) for p in t.people], {"thin_crew": 4})
        self.assertEqual(self.s.team.settings["admins"], ["ben ortiz"])
        self.s.save_people([dict(p) for p in self.s.team.people], {"admins": []})
        self.assertFalse(self.s.team.can_manage("Ben Ortiz"))

    def test_busiest_day_per_team(self):
        people = [{"name": "Ava Lin", "team": "Platform", "allowance": None, "manager": False},
                  {"name": "Ben Ortiz", "team": "QA", "allowance": None, "manager": False},
                  {"name": "Cy Park", "team": "QA", "allowance": None, "manager": False}]
        self.s.save_people(people)
        for who, a, b in (("Ben Ortiz", "2026-09-07", "2026-09-11"), ("Cy Park", "2026-09-10", "2026-09-10")):
            self.s.save_trip(who, None, {"person": who, "code": "V", "start": a, "end": b, "half": False})
        got = dict(self.s.team.busiest_by_team(2026))
        self.assertEqual(got["Platform"], ("2026-07-20", 1))     # Ava's own week, not QA's
        self.assertEqual(got["QA"], ("2026-09-10", 2))

    def test_holiday_range_across_new_year(self):
        days = list(model.days("2026-12-24", "2027-01-01"))
        self.s.set_holidays(days, "Winter break", True)
        h = self.s.team.holidays
        self.assertNotIn("2026-12-26", h)                         # Saturday skipped
        self.assertEqual(h["2026-12-29"], "Winter break")
        self.assertEqual(h["2027-01-01"], "Winter break")          # made the 2027 tab
        self.assertIn("2027", [t["title"] for t in self.book.sheets])
        runs = [r for r in model.holiday_runs(h) if r[2] == "Winter break"]
        self.assertEqual([(r[0], r[1], len(r[3])) for r in runs], [("2026-12-24", "2027-01-01", 7)])
        # removing the run clears every day in it, and only those
        self.s.set_holidays(runs[0][3], "Winter break", False)
        self.assertNotIn("Winter break", self.s.team.holidays.values())
        self.assertEqual(self.book.text("2026", 4, self.col["2026-12-29"]), "")
        self.assertEqual(self.s.team.holidays.get("2026-12-25"), None)
        self.assertIn("2026-08-03", self.s.team.holidays)            # others untouched

    def test_unnamed_holidays_stay_separate(self):
        runs = model.holiday_runs({"2026-12-25": "Holiday", "2026-12-28": "Holiday"})
        self.assertEqual(len(runs), 2)

    def test_weeks_start_on_sunday(self):
        self.assertEqual(model.week_start("2026-12-09"), "2026-12-06")     # Wed -> the Sunday before
        self.assertEqual(model.week_start("2026-12-06"), "2026-12-06")     # a Sunday is its own start
        self.assertEqual(model.week_start("2026-12-12"), "2026-12-06")     # Saturday ends the week
        self.assertEqual([model.col_of(x) for x in ("2026-12-06", "2026-12-07", "2026-12-12")], [0, 1, 6])

    def test_override_key_round_trip(self):
        h = identity.make_hash("summit-42")
        self.s.save_people([dict(p) for p in self.s.team.people], {"override_key": h})
        stored = self.s.team.settings["override_key"]
        self.assertNotIn("summit-42", str(self.book.tab(sheet.SETTINGS_TAB)["cells"]))   # never in clear
        self.assertTrue(identity.check("summit-42", stored))
        self.assertFalse(identity.check("summit-43", stored))
        self.assertFalse(identity.check("summit-42", ""))                          # no key set: no way in

    def test_name_lock(self):
        t = self.s.team
        self.assertFalse(identity.locked({}, t))                       # first run: pick freely
        self.assertTrue(identity.locked({"me": "Ava Lin"}, t))
        self.assertFalse(identity.locked({"me": "Gone Person"}, t))    # removed from the sheet: pick again

    def test_a_new_person_can_book(self):
        people = [dict(p) for p in self.s.team.people] + [
            {"name": "Dee New", "team": "", "allowance": None, "manager": False}]
        self.s.save_people(people)
        new = {"person": "Dee New", "code": "V", "start": "2026-10-05", "end": "2026-10-06", "half": False}
        self.s.save_trip("Dee New", None, new)
        self.assertEqual(self.trips("Dee New"), [("V", "2026-10-05", "2026-10-06", False, "")])


if __name__ == "__main__":
    unittest.main()
