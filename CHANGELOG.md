# Changelog

<!-- A section here IS the release body: the workflow reads it at tag time
     (scripts/release_notes.py), so the entry has to be committed BEFORE the
     tag is pushed. -->

## v1.2.3

**A tidier Team list in Settings.**

- People are grouped by team, each with a header showing how many are in it.
- A team with a manager shows just the manager. **Show teammates** opens the
  rest; a team with no manager still lists everyone.
- Hidden rows are still saved, so nobody drops off the sheet, and everyone
  keeps their colour.

## v1.2.2

**Calendars start on Sunday.**

- Month, Week and Year views put Sunday first, with the weekend on the two
  outside columns. A week now runs Sunday to Saturday.
- The date pickers open Sunday first too, and the timeline's week markers
  fall on Sundays.
- Nothing about the numbers changes: days off still count workdays, and the
  Slack post still goes out Monday morning.

## v1.2.1

**Expedition is now Hunyadi Yellow.**

- The sidebar, main buttons, selected tabs and the app icon are yellow, with
  dark text so everything stays easy to read.
- Vacation bars stay blue, so they're never confused with Personal days.
- The daily "out" count on the timeline is grey now; amber and red still
  mean a thin crew.

## v1.2.0

**Updates install themselves.** No pop-up and no restart from you.

- While it's open, Expedition looks for a new version every 10 minutes and
  whenever you bring it to the front, and downloads it in the background.
- It installs the moment you switch to another app, or when you quit, and
  reopens behind your other windows on the page you were on. It never
  interrupts a change that's still saving.
- **⬆ Update** in the sidebar installs right away. Settings → Updates turns
  it all off.
- Coming back to the app also refreshes the sheet straight away, instead of
  waiting for the next minute.

**Timeline is now the overview.** The year's numbers sit with the chart:
days off, who's out today, the busiest day (one per team when you have
teams) and thin-crew days above it; per person, by month and thin-crew
stretches below. The team picker drives all of it, and the numbers follow
the year you're looking at. Reports is gone from the sidebar.

**One Calendar, four views.** Week, Month, Year and List, one switch apart,
all staying on the same date. Week shows full names and the kind of day off;
List shows everyone's time off and holidays for the month, with Edit.
Clicking a month in Year opens it.

**Holidays as a range.** Pick From and To in Settings → Holidays, for a
closure like Dec 24 – Jan 1. Weekends are skipped, and it shows and removes
as one line.

**The Slack preview moved to Settings → Slack reminders**, next to how to
set it up, with a Copy button.

## v1.1.0

**Admins: manage everything without being the team's manager.**

- A new **Admin** role, for whoever looks after the app. Admins can change
  anyone's time off, the team list, holidays and rules, just like a manager,
  but aren't listed as the team's manager.
- Settings → **Admins** lists them. Only an admin can change that list, and you
  can't remove yourself by accident.
- The first admin is added in the sheet: on the **Expedition** tab, put
  `admins` under **Setting** and the names under **Value**, separated by commas.

## v1.0.0

**Expedition: the team's time off, on one shared timeline.**

It reads and writes the Google Sheet the team already keeps, so nothing moves
and the sheet still works on its own.

- **Timeline**: everyone's time off as a Gantt, by month, 3 months or 6 months,
  with a count of who's out each day. Days with a thin crew are flagged. Drag
  across your own row to add time off; click a bar to change it.
- **Calendar** and **Year** views of the same data.
- **Reports**: days off per person against their allowance, a month-by-month
  chart, thin-crew stretches, and a preview of Monday's Slack post.
- **My time off**: what you have coming up and what you've taken.
- **Kinds**: vacation, personal, sick and work travel, plus half days and an
  optional note. Holidays never count as days off.
- **Who can change what**: you change your own time off; managers change
  anyone's, plus the team list, holidays and rules.
- **Slack**: every Monday the sheet posts who is out this week and who leaves
  next week. Set it up once in the sheet; see the README.
- **Updates itself**: a new version downloads in the background and asks
  before restarting.
