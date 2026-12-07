# Expedition

The team's time off, on one shared timeline. A Mac app over the Google Sheet
the team already keeps: everyone sees who is out when, adds their own dates,
and gets the stats; managers can change anyone's.

## Install (Apple Silicon Mac)

Open **Terminal** and paste:

```bash
curl -fsSL https://raw.githubusercontent.com/shivthakar-vital/swqa-timeoff-tracker/main/install.sh | bash
```

It downloads the latest release into `/Applications` (or `~/Applications` if
you aren't an admin) and opens it. On first run it asks for:

1. **The sheet link**: copy it from the browser's address bar.
2. **The key file**: a `service_account.json` your manager sends you. If The
   Armoury is set up on this Mac, Expedition finds its key and offers it.

Press **Connect**, pick your name, and you're in. Not on the list yet? Press
**Not on the list? Add yourself** and type your name: you're added with no
team, and a manager or admin puts you on one. The key is copied to
`~/Library/Application Support/Expedition/` readable only by you.

Your name stays set on that Mac. To change it (a shared Mac, or the wrong
name picked), press **Change…** in Settings → You and enter the team's
**override key**.

After that, Expedition **updates itself**, with no restart from you. While it's
open it looks for a new release every 10 minutes and whenever you bring it to
the front, downloads it in the background, and installs it the moment you
switch to another app (or when you quit). It reopens behind your other windows,
on the page you were on. **⬆ Update** in the sidebar installs right away.
Turn it off in Settings → Updates. Running the install command again also
updates.

## How it uses the sheet

Nothing about the sheet changes. Each year has its own tab (`2026`, `2027`…)
with names down column A and one column per day. A cell says what kind of day
off it is:

| Letter | Means | Counts as a day off |
|---|---|---|
| `V` | Vacation | yes |
| `P` | Personal | yes |
| `S` | Sick | yes |
| `T` | Work travel | no, but shows on the timeline |
| `H` | Holiday | no |

`V½` (or `V/2`) is a half day. Weekends stay blank. A cell's note becomes the
trip's note. You can keep editing the sheet by hand and the app picks it up
within a minute.

The app adds one tab, **Expedition**, holding the team list (team, days per
year, manager), holidays and rules. Booking into a year that has no tab yet
creates it in the same layout.

### Who can change what

You can change your own time off. Managers (ticked in Settings → Team) can
change anyone's, and the team list, holidays and rules. The first time, nobody
is a manager: whoever sets the team up presses **I'm the manager** in Settings.

**Admins** can do everything a manager can without being the team's manager;
it's meant for whoever looks after the app. The first admin is added in the
sheet: on the **Expedition** tab, put `admins` under **Setting** and the names
(comma-separated) under **Value**. After that, admins can change the list in
Settings → Admins.

The **override key** is set by an admin in Settings → Admins. Only a salted,
scrambled copy goes in the sheet, so write the key down somewhere safe; if
it's lost, an admin just sets a new one.

The key file can edit the whole sheet, so these rules are kept by the app,
not by Google. Share the key only with the team.

## Slack reminders

Every Monday morning the sheet posts to Slack: who is out this week, and a
heads-up for who leaves next week. It runs inside the Google Sheet, so it
works even when nobody has the app open. Settings → Slack reminders shows exactly what
the next post will say.

Set it up once:

1. **In Slack**, create a workflow (Tools → Workflow Builder → New) that
   starts **From a webhook**. Add one variable named `text`, then a step that
   sends `{{text}}` as a message to your channel. Publish it and copy the
   webhook URL.
2. **In the sheet**, open **Extensions → Apps Script**. Replace the contents of
   `Code.gs` with [`scripts/slack_weekly.gs`](scripts/slack_weekly.gs) and save.
3. In Apps Script, open **Project Settings → Script Properties** and add
   `SLACK_WEBHOOK` with the URL from step 1. (No webhook? Use `SLACK_EMAIL` with
   the channel's email address instead.) Keep the URL there, never in the code.
4. Back in the editor, choose **sendTestNow** and press **Run**. Google asks
   you to allow the script once. Check the post landed.
5. Choose **setUpSchedule** and press **Run**. That's it: it posts every
   Monday at 8 a.m. in the sheet's time zone.

## Run from source

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python src/expedition.py
```

Tests (no Google needed; they use a made-up sheet):

```bash
.venv/bin/python tests/test_sheet.py && .venv/bin/python tests/test_writes.py
```

Build the app: `./scripts/build_mac.sh` (add `--install` to copy it to
Applications). Releasing: see [RELEASING.md](RELEASING.md).

## If updates stop working

```bash
"/Applications/Expedition.app/Contents/MacOS/Expedition" --check-github
```

It checks this exact build can reach GitHub and download a release, and says
what's wrong if not.
