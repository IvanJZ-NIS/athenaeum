# Day 6.5 · Workspace consolidation

## Live database diagnosis

Flask connects to `athenaeum` on local MySQL 8.0.46 at `localhost:3306` using a dedicated account with SELECT, INSERT, UPDATE, and DELETE on that database. The workspace uses numbered SQL scripts and has no automatic migration runner or database migration ledger.

The installed starter planner tables were empty. The live metadata lacked all 008 additions, including the timezone, timer revision and request key, generated active/open slots, and optional task link. The Archive prerequisite also failed because note and material archive IDs remained nullable and the summary table was missing. The schema establishes the missing changes. It cannot identify the exact Workbench error or prove whether someone attempted the earlier scripts.

Both checks are required for normal planner access. The setup page identifies an incomplete Archive separately from an incomplete timer schema. The code keeps the readiness checks active.

## Workbench recovery and verification

1. Stop Flask. In Workbench connect to **Local instance MySQL80** at `localhost:3306` as the administrator. Under **Server → Data Export**, export the structure and data for `athenaeum` to a private self-contained backup. Copy `instance/uploads` separately.
2. Confirm the database and prerequisites in a query tab.

   ```sql
   USE athenaeum;
   SELECT DATABASE(), VERSION(), @@hostname, @@port;
   SHOW CREATE TABLE archives;
   SHOW CREATE TABLE study_sessions;
   SHOW CREATE TABLE study_session_segments;
   SHOW CREATE TABLE calendar_events;
   SELECT table_name, column_name, is_nullable
   FROM information_schema.columns
   WHERE table_schema = DATABASE() AND column_name = 'archive_id'
     AND table_name IN ('notes', 'materials');
   ```

3. Use **File → Open SQL Script** to open each file and execute the full script in order. Stop on the first error and use Workbench’s Action Output to identify the statement. Apply 002–004 first only if the earlier base tables are missing.

   1. `database/migrations/005_unified_archives.sql` completes ownership and summaries. Its before and after note and material totals should match, with both unassigned counts at zero.
   2. `database/migrations/006_active_recall.sql` completes the starter flashcard tables and adds quizzes.
   3. `database/migrations/007_study_planner.sql` creates any missing starter planner tables.
   4. `database/migrations/008_study_planner_integrity.sql` adds the required planner fields and constraints. If the starter tables have rows, first use the [Day 6 integrity preflight](STUDY_PLANNER.md#upgrade-the-local-database). The scripts were replayed against a copy of the live definitions. Rerunning 008 safely completes the remaining guarded DDL statements.
   5. `database/migrations/009_workspace_consolidation.sql` adds label relationships, archive links for tasks and events, and Remember Me storage.

4. Review the database shape and relationship counts.

   ```sql
   USE athenaeum;
   SHOW INDEX FROM study_sessions WHERE Key_name IN ('uq_planner_active', 'uq_planner_submission');
   SHOW INDEX FROM study_session_segments WHERE Key_name = 'uq_planner_open';
   SHOW TRIGGERS LIKE 'users';
   SELECT COUNT(*) AS missing_primary_archive_labels FROM archives a
   WHERE a.subject_id IS NOT NULL AND NOT EXISTS (
       SELECT 1 FROM archive_labels l
       WHERE l.user_id=a.user_id AND l.archive_id=a.archive_id AND l.subject_id=a.subject_id
   );
   SELECT COUNT(*) AS unrecorded_classifications FROM study_sessions WHERE classifications_recorded=FALSE;
   ```

   Expect two matching unique indexes on the session table, one on the segment table, the `revoke_remember_on_account_change` trigger, and two zero counts. For an empty database use `database/schema.sql` in place of the incremental upgrade.

5. Keep the application account in `.env`. In PowerShell from the repository root, run the commands below. The checker should report 21 application tables and that required columns and keys are present. Start Flask after the check passes.

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m scripts.check_database
   .\.venv\Scripts\python.exe run.py
   ```

6. Open `http://127.0.0.1:5000`. As a learner, create an archive with two labels, open its Study tab, pause and resume a timer, and finish it. Open the archive’s Planner and the global Planner. Add a task and a reminder, and verify that both views show the same original records.

## Data and workspaces

- Archive classifications reuse `subjects` IDs. `archive_labels` provides a many-to-many link with composite ownership on each side. The optional primary classification remains on the archive for backward compatibility. Existing notes, materials, tasks, sessions, and assessments keep their IDs and relationships. Deactivating a label prevents new assignments while preserving recorded history.
- The Planner reads tasks, calendar events, and completed sessions from their source tables. Its Task list includes undated work. Editing a deadline, completing a task, reopening it, or dismissing a reminder changes the original row. A scheduled study event belongs to the calendar and adds no time to analytics. An archive’s Planner applies an archive filter to the same service.
- Archive Study starts a regular persistent timer with the archive ID taken from the authenticated route. The tracker stores session labels at the time of entry in `study_session_labels`. Migration 009 gives older sessions only their recorded subject. A marker ensures a migration rerun preserves already-recorded classifications. The analytics service adds active seconds once to the overall total before assigning the same seconds to each applicable label. Label subtotals can overlap, so summing them would overstate total study time.
- Task and calendar archive links are optional and owner-checked. The Planner supports filters for archive, classification, and entry type. Tasks and events match their explicit classification or currently assigned archive classifications. Study uses its recorded classifications and subject. Archive changes do not retroactively tag earlier sessions.
- Contemplation is the global timer and history, with a quick-access link from workspace pages. Daily Recollection is the existing global review queue, with its scheduler and ownership rules intact. Decks, quiz attempts, and sources continue to live in their archives. The Curator’s Desk remains a separate administrative area.

## Remember Me and credentials

The login form uses the standard browser autofill attributes. The browser’s password manager controls storage and autofill. Athenaeum keeps the existing password hashing and never needs the learner’s plaintext password again after the login check.

Remember Me issues a random 32-byte device token only after a learner authenticates and opts in. MySQL keeps the SHA-256 digest, expiry, owner, and a fingerprint of the current password hash. The cookie carries the original random token with HttpOnly and SameSite=Lax. Enable `COOKIE_SECURE=true` under HTTPS. The lifetime defaults to 30 days and is configurable with `REMEMBER_ME_DAYS`.

The server restores authentication only for an active learner with an unexpired token matching the current credential fingerprint. It revalidates sessions restored through a device token. A new password login rotates the current device token or revokes it when Remember Me is unchecked. Logout revokes the presented token, and Settings revokes all remembered devices. A database trigger revokes device tokens when the password hash, account status, or role changes, including changes made through Workbench. Administrator logins remain browser-session-only.

Tokens are bearer credentials. HTTPS and a trusted personal device matter. Expired tokens are rejected immediately and cleared from that learner’s stored list at the next opt-in. Production deployment should add scheduled cleanup, authentication throttling, and monitoring.

## Testing and tomorrow’s Desk

Run `python -m pytest -q -p no:cacheprovider` from the project environment. The full suite uses a dedicated disposable `athenaeum_test` database. The targeted tests exercise password and token behavior, classification ownership and reuse, archive timer recovery and historical tags, and mixed-source Planner views.

The future Desk can embed the calendar grid and daily agenda, call the existing reminder and obligation queries, and consume the local-date study series for a heatmap. Day 6.5 keeps the bookmark sidebar and rectangular Archive cards. The planned feed and verified quotation catalog remain documented in [Day 6 architecture](STUDY_PLANNER.md#next-sanctuary-desk-milestone).
