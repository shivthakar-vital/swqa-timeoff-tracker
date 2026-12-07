# Changelog

<!-- A section here IS the release body: the workflow reads it at tag time
     (scripts/release_notes.py), so the entry has to be committed BEFORE the
     tag is pushed. -->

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
