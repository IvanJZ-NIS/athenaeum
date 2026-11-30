# Day 6 · Study Contemplation Tracker and Integrated Calendar

## Upgrade the local database

The day 6 schema contains 18 application tables. A fresh installation uses `database/schema.sql`. An existing installation uses the incremental migrations.

1. Stop Flask. In MySQL Workbench, open **Local instance MySQL80** at `localhost:3306` and sign in as the administrator.
2. Use **Server → Data Export** to export the structure and data of `athenaeum` to a private, self-contained backup. Back up `instance/uploads` separately. Keep the application’s dedicated account in `.env`.
3. Run the following query in a Workbench tab to confirm the instance and inspect the study tables.

   ```sql
   USE athenaeum;
   SELECT DATABASE(), VERSION(), @@hostname, @@port;
   SHOW CREATE TABLE archives;
   SHOW TABLES LIKE 'study%';
   SHOW TABLES LIKE 'calendar_events';
   ```

4. For the known incomplete installation, use **File → Open SQL Script** and execute the full scripts in this order. Check Workbench’s Action Output after each file.

   - `database/migrations/005_unified_archives.sql` completes Archive relationships and summaries. Verify that both unassigned counts are zero.
   - `database/migrations/006_active_recall.sql` upgrades the starter flashcard tables and adds quizzes.
   - `database/migrations/007_study_planner.sql` creates any missing starter planner tables. Existing tables remain in place.
   - `database/migrations/008_study_planner_integrity.sql` adds uniqueness, revision, timezone, and reminder-link support.

   If any of migrations 002–004 are missing, apply those earlier dependencies first. See [Archive setup](ARCHIVE.md#install-or-migrate) and [Active Recall setup](ACTIVE_RECALL.md#upgrade-an-existing-database).

5. If the starter planner tables contain records, run this preflight before applying 008. Empty results permit the constraints to be added. If any query returns rows, inspect and reconcile those records before proceeding. MySQL commits each DDL statement independently. The migration can be rerun after an interrupted statement is corrected.

   ```sql
   SELECT user_id, COUNT(*) FROM study_sessions
   WHERE status IN ('Running','Paused') GROUP BY user_id HAVING COUNT(*) > 1;

   SELECT session_id, COUNT(*) FROM study_session_segments
   WHERE ended_at IS NULL GROUP BY session_id HAVING COUNT(*) > 1;

   SELECT session_id FROM study_sessions
   WHERE (status IN ('Running','Paused') AND ended_at IS NOT NULL)
      OR (status IN ('Completed','Cancelled') AND (ended_at IS NULL OR ended_at < started_at));
   ```

6. From PowerShell, install dependencies, verify the schema as the application account, and start Flask after the check passes.

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m scripts.check_database
   .\.venv\Scripts\python.exe run.py
   ```

7. At `http://127.0.0.1:5000`, sign in as a learner and open **Study Contemplation Tracker** on the Sanctuary Desk. Pause, reload, resume, and finish an example session. Open **Integrated Calendar** and select the completion date to see the session. Create a reminder and verify its status on refresh.

## Data model and timer

| Storage | Responsibility |
| --- | --- |
| `users.study_timezone` | Optional IANA zone for the planner. Defaults to `Asia/Manila`. |
| `study_sessions` | Owner, optional subject and archive, title, current status, UTC start/end, cached active seconds, reflection, audit timestamps, entry type, revision, and a unique owner/submission key. Composite foreign keys enforce ownership. The generated active slot is unique for Running or Paused sessions. |
| `study_session_segments` | One row per active period. A session foreign key cascades deliberate completed-record deletion. The unique generated open slot limits open segments to one per session. |
| `calendar_events` | Learner-owned title, description, type, optional subject and task, event dates, reminder time, status, color, and timestamps. Owner/start and owner/reminder indexes support the agenda. The optional task reference clears on task deletion. The application verifies ownership before linking and scopes the title lookup by learner. |

`StudyTimer` is a finite state machine. It defines the valid next states independently of Flask and MySQL. Running can pause, finish, or cancel. Paused can resume, finish, or cancel. Completed and Cancelled are terminal. This lets tests cover the rules without database fixtures and keeps a stale browser form from inventing a new state.

A start or resume opens a segment. Pause, finish, and cancel close any open segment. The authoritative study duration is the sum of closed intervals. The session row caches that sum. For a running timer, the tracker adds elapsed time from the open segment to the visible count. For a 30-minute segment, a ten-minute pause, and a 20-minute segment, the total is 50 minutes. The browser updates the visible elapsed time from the server-rendered baseline without polling. New page requests retrieve current state from MySQL. If the browser closes or Flask restarts, a running timer continues. A paused timer stays paused.

Planner writes lock the learner row before the session row. The first lock serializes concurrent starts even when no session exists. The unique slots also reject duplicates at the database level. A signed start or manual request key is stored with a successful record so a repeated form returns that record. Transition and correction forms include a revision, which changes with every mutation. All segment and session writes commit or roll back together.

Manual records require valid historical times and reject overlap with recorded active segments, including segments in an ongoing session. The learner can correct a manual record’s times or trim the last active segment of a timed record. Earlier timed segments stay recorded. Text and association corrections are also supported. When an archive has a subject, the service infers it or verifies the supplied subject matches. The association preserves the context at the time of entry even if an archive is reorganized later. Only completed records can be corrected or deliberately deleted through the tracker.

## Timezone, analytics, and calendar

The MySQL session uses UTC. Timed event, reminder, and study `DATETIME` values are UTC at rest. The app reads and converts them using `zoneinfo` and the configured learner preference. The current release uses Python’s `tzdata` dependency for IANA data on Windows. Ambiguous or skipped local inputs during a daylight-saving change require picking another time. Task deadlines stay as calendar dates. For compatibility with the starter schema, all-day events use midnight `DATETIME` values interpreted as floating dates, with an inclusive optional end date and no UTC conversion.

`StudyAnalyticsService.daily` returns an inclusive date-keyed series for up to 366 local dates. Each record provides active seconds, completion count, subject and archive breakdowns, and activity details. It clips segments against local midnight boundaries converted to UTC. A session’s completion count belongs to its finish date, while its active seconds can be allocated across multiple dates. Pauses, open timers, and cancelled sessions are excluded. The series supports dashboard totals, selected-date drill-downs, and a future heatmap without another table.

`CalendarService` reads date-only task deadlines from the Discipline Ledger, completed study from the tracker, and personal events from the calendar repository. It returns namespaced task, study, and event IDs with links to their source routes. A task edit appears immediately on the next calendar request. An integrated study entry reports full session and selected-day active time, dates, context, and reflection. Multi-day study appears on its active dates and completion date.

The monthly grid, selected-day agenda, and reminders are independent Jinja components under `app/templates/components/`. The grid takes a navigation endpoint parameter. It can be embedded in the Sanctuary Desk while keeping the standalone calendar and CRUD routes available. Reminders are grouped into overdue, currently due, and upcoming. Dismissal clears the event’s reminder time, and completed events leave the list. Reminders are shown on opening or refreshing Athenaeum. There is no background delivery.

## Next Sanctuary Desk milestone

- The Desk route can load a month and selected date with `CalendarService.month`, use `ReminderService.agenda` for reminder lists, and render the existing components directly. The calendar routes can remain linked from embedded controls after the sidebar link is removed. Use the daily series for a heatmap and keep the Archive’s rectangular folder cards.
- The future Agora feed can keep learner-owned `news_sources` and normalized `cached_feed_items`, with per-source preferences, refresh status, and filters. Prefer RSS and Atom where a publisher provides a compatible feed. Offer manually entered bookmarks otherwise. Apply strict outbound destination validation, including redirect and DNS checks against private and reserved networks, with bounded requests, response limits, safe XML parsing, and shared cache policies. Sanitize any displayed HTML, credit publishers, and respect copyright, usage limits, and service terms.
- Philosophy of the Day can select from a curated, versioned catalog of verified public-domain quotations. Store the philosopher, original work and passage, edition or translation attribution, portrait source and license, and use a deterministic daily selection based on the learner’s date. Preserve links to the source edition and portrait license. The Day 6 code fetches no feeds or quotation assets.

## Testing

The original regression suite and new planner tests can run on a separate `athenaeum_test` schema using the [README setup](../README.md#run-tests). The integration suite verifies concurrent starts, rollback, request replay, recovery through a new application instance, midnight allocation, archive association, calendar ownership, task changes, and reminder behavior.

```powershell
$plannerTmp = "./instance/pytest-day6-$([guid]::NewGuid().ToString('N'))"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $plannerTmp
```

For browser verification, use a narrow viewport, move through the timer controls and date grid using the keyboard, and check that a running counter advances while a paused counter stays fixed. Refresh with a paused timer and verify the same duration. The server-rendered controls work even with the visual clock script disabled.
