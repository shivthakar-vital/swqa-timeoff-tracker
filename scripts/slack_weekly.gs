/**
 * Expedition → Slack: the Monday post.
 *
 * Runs inside the team's time-off Google Sheet (Extensions → Apps Script), so it
 * posts even when nobody has the app open. Every Monday morning it says:
 *   - who is out this week (the week someone is away), and
 *   - who leaves next week (the week-before heads-up).
 * The app's Reports page shows the same message, so you can see what will go out.
 *
 * It sends through a Slack Workflow Builder webhook (a workflow that starts
 * "From a webhook" with one text variable named `text`), or a channel's email
 * address. Neither needs a Slack app or admin access.
 *
 * Setup: README.md → "Slack reminders". The webhook URL or email goes in
 * Project Settings → Script Properties (SLACK_WEBHOOK or SLACK_EMAIL), never here.
 */

const POST_HOUR = 8;                         // Monday, in the sheet's time zone
const SETTINGS_TAB = "Expedition";
const HEAD_ROWS = 4;                         // NAMES / months / weekday letters / day numbers
const KINDS = {V: "vacation", P: "personal", S: "sick", T: "work travel"};
const MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** Run once by hand: replaces this script's timers with the Monday post. */
function setUpSchedule() {
  ScriptApp.getProjectTriggers().forEach(t => ScriptApp.deleteTrigger(t));
  ScriptApp.newTrigger("postWeekly").timeBased()
    .onWeekDay(ScriptApp.WeekDay.MONDAY).atHour(POST_HOUR).nearMinute(0).create();
}

/** Run by hand to see this week's post right away. */
function sendTestNow() {
  postWeekly();
}

function postWeekly() {
  const tz = SpreadsheetApp.getActive().getSpreadsheetTimeZone();
  const today = Utilities.formatDate(new Date(), tz, "yyyy-MM-dd");
  const holidays = readHolidays();
  const trips = readTrips(holidays);
  send(digest(trips, holidays, today), "Expedition: who's out this week");
}

// ── reading the year tabs ─────────────────────────────────────────────────────

function readHolidays() {
  const out = {};
  const ws = SpreadsheetApp.getActive().getSheetByName(SETTINGS_TAB);
  if (!ws) return out;
  const values = ws.getDataRange().getValues();
  const head = values[0].map(h => String(h).trim().toLowerCase());
  const cd = head.indexOf("holiday date"), cn = head.indexOf("holiday");
  if (cd < 0) return out;
  values.slice(1).forEach(r => {
    let v = r[cd];
    if (v instanceof Date) v = Utilities.formatDate(v, SpreadsheetApp.getActive().getSpreadsheetTimeZone(), "yyyy-MM-dd");
    v = String(v).trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(v)) out[v] = String(r[cn] || "Holiday").trim() || "Holiday";
  });
  return out;
}

/** Every trip on every year tab: {person, code, start, end, half}. */
function readTrips(holidays) {
  const trips = [];
  SpreadsheetApp.getActive().getSheets()
    .filter(ws => /^\d{4}$/.test(ws.getName()))
    .forEach(ws => {
      const year = Number(ws.getName());
      const grid = ws.getDataRange().getDisplayValues();
      if (grid.length <= HEAD_ROWS) return;
      const cols = [];                                   // [col, "yyyy-mm-dd"]
      let month = 0;
      for (let c = 1; c < grid[1].length; c++) {
        const m = MONTHS.indexOf(String(grid[1][c]).trim().slice(0, 3).toLowerCase());
        if (m >= 0) month = m + 1;
        const day = String(grid[3][c] || "").trim();
        if (month && /^\d+$/.test(day)) cols.push([c, iso(new Date(year, month - 1, Number(day)))]);
      }
      for (let r = HEAD_ROWS; r < grid.length; r++) {
        const person = String(grid[r][0] || "").trim();
        if (!person) continue;
        const marked = [];
        cols.forEach(([c, day]) => {
          const cell = parseCell(grid[r][c]);
          if (cell && cell.code !== "H") marked.push(Object.assign({day: day}, cell));
        });
        merge(person, marked, holidays).forEach(t => trips.push(t));
      }
    });
  return trips;
}

function parseCell(text) {
  const t = String(text || "").trim().toUpperCase();
  if (!t) return null;
  const letter = (t.match(/[A-Z]/) || [""])[0];
  if (!(letter in KINDS) && letter !== "H") return null;
  return {code: letter, half: letter !== "H" && (t.includes("½") || t.includes("/2") || t.includes(".5"))};
}

/** Same-code days in a row are one trip, across weekends and holidays; a half day stands alone. */
function merge(person, marked, holidays) {
  const out = [];
  let cur = null;
  marked.forEach(m => {
    const joins = cur && !cur.half && !m.half && cur.code === m.code && onlyDaysOffBetween(cur.end, m.day, holidays);
    if (joins) { cur.end = m.day; return; }
    cur = {person: person, code: m.code, start: m.day, end: m.day, half: m.half};
    out.push(cur);
  });
  return out;
}

function onlyDaysOffBetween(a, b, holidays) {
  for (let x = addDays(a, 1); x < b; x = addDays(x, 1)) {
    if (!isWeekend(x) && !(x in holidays)) return false;
  }
  return true;
}

// ── the message (same as Team.digest in src/data/model.py) ────────────────────

function digest(trips, holidays, today) {
  const wd = parse(today).getDay();                      // 0 Sun … 6 Sat
  const mon = addDays(today, wd === 1 ? 0 : (8 - wd) % 7);
  const fri = addDays(mon, 4), mon2 = addDays(mon, 7), fri2 = addDays(mon, 11);
  const line = t => `• ${t.person}: ${KINDS[t.code]} ${span(t.start, t.end)}${t.half ? " (half day)" : ""}, ` +
                    `back ${short(nextWorkday(t.end, holidays))}`;
  const byStart = (a, b) => a.start < b.start ? -1 : a.start > b.start ? 1 : 0;
  const thisWeek = trips.filter(t => t.start <= fri && t.end >= mon).sort(byStart);
  const nextWeek = trips.filter(t => t.start <= fri2 && t.end >= mon2 && !thisWeek.includes(t)).sort(byStart);
  const hol = Object.keys(holidays).sort().filter(x => x >= mon && x <= fri2)
    .map(x => `${holidays[x]} (${short(x)})`);
  const m = parse(mon);
  let out = [`*Expedition: week of ${MON[m.getMonth()]} ${m.getDate()}*`, "", ":palm_tree: *Out this week*"];
  out = out.concat(thisWeek.length ? thisWeek.map(line) : ["• Everyone is in."]);
  out.push("", `:calendar: *Heads-up for next week (${span(mon2, fri2)})*`);
  out = out.concat(nextWeek.length ? nextWeek.map(line) : ["• No one new heading out."]);
  if (hol.length) out.push("", ":classical_building: Holidays: " + hol.join(", "));
  out.push("", `<${SpreadsheetApp.getActive().getUrl()}|Open the sheet>`);
  return out.join("\n");
}

// ── dates as "yyyy-mm-dd" strings, so comparisons are plain string compares ──

function parse(s) { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); }
function iso(dt) { return [dt.getFullYear(), pad(dt.getMonth() + 1), pad(dt.getDate())].join("-"); }
function pad(n) { return (n < 10 ? "0" : "") + n; }
function addDays(s, n) { const dt = parse(s); dt.setDate(dt.getDate() + n); return iso(dt); }
function isWeekend(s) { const w = parse(s).getDay(); return w === 0 || w === 6; }
function nextWorkday(s, holidays) {
  let x = addDays(s, 1);
  while (isWeekend(x) || x in holidays) x = addDays(x, 1);
  return x;
}
function short(s) { const dt = parse(s); return `${DAY[dt.getDay()]}, ${MON[dt.getMonth()]} ${dt.getDate()}`; }
function span(a, b) {
  const x = parse(a), y = parse(b);
  if (a === b) return short(a);
  if (x.getMonth() === y.getMonth()) return `${MON[x.getMonth()]} ${x.getDate()}–${y.getDate()}`;
  return `${MON[x.getMonth()]} ${x.getDate()} – ${MON[y.getMonth()]} ${y.getDate()}`;
}

// ── sending ───────────────────────────────────────────────────────────────────

function send(text, subject) {
  const props = PropertiesService.getScriptProperties();
  const hook = props.getProperty("SLACK_WEBHOOK"), email = props.getProperty("SLACK_EMAIL");
  if (hook) {
    // Workflow Builder webhooks take named variables; the workflow posts {{text}}.
    UrlFetchApp.fetch(hook, {method: "post", contentType: "application/json",
                             payload: JSON.stringify({text: text})});
  } else if (email) {
    MailApp.sendEmail(email, subject, text.replace(/\*|_/g, "").replace(/<([^|>]+)\|([^>]+)>/g, "$2: $1"));
  } else {
    throw new Error("Add SLACK_WEBHOOK or SLACK_EMAIL in Project Settings → Script Properties.");
  }
}
