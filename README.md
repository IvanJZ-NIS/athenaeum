# Athenaeum — Personal Sanctuary

Athenaeum is a philosophy-inspired workspace for independent learners. It brings learning subjects, personal tasks, deadlines, and correspondence into one Flask application.

## Day 1–7.6 features

- **Sanctuary Desk** combines Philosophy of the Day, The Agora, the study activity heatmap, the embedded Planner, obligations, reminders, and active study status.
- **Lumen and Noctis** are candle-controlled learner themes. The Desk, Archive, and Study Tracker each show a themed daily quotation and its matching portrait. [Themes and quote sources](docs/LUMEN_NOCTIS.md)
- **The Agora** lets learners follow approved science and programming publishers or save personal website bookmarks. News is cached on explicit refresh.
- **The Archive** organizes private PDFs, folios, summaries, flashcards, and quizzes in customizable folders with reusable classifications. Each folder has Study and Planner sections.
- **Daily Recollection** in The Archive brings due cards, decks, review history, and quizzes together across active archives. Learners can author material manually or approve local extractive drafts.
- **Contemplation** records active intervals, reflections, and manual sessions. The persisted timer can also start inside an archive.
- **The Planner** combines tasks and assignments, personal events, scheduled study, reminders, and completed study in the learner’s timezone. Undated tasks stay in the task list.
- **Correspondence & Support** gives learners a private request history. Administrators use **The Curator's Desk** to review and respond.
- Registration creates learners. A local provisioning script creates administrators. Both roles use the same login.
- **Scholar Profile** brings personal details, password changes, and preferences together. Learners can revoke remembered access in Preferences. Credentials can be autofilled by the browser’s password manager.

The application uses Python 3.11+, Flask, Jinja2, Flask-WTF, MySQL 8.0, mysql-connector-python, python-dotenv, and pytest. Shared Jinja layouts and CSS preserve the original Stitch branding across learner workspaces. [Day 7.5 restoration and upgrade guide](docs/DESIGN_RESTORATION.md)

## Install on Windows

Run these commands in PowerShell from the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Generate a Flask secret locally with the command below. Put the result in `SECRET_KEY` in `.env` and keep the file private.

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

| Setting | Local value or purpose |
| --- | --- |
| `SECRET_KEY` | Generated secret for session signing and CSRF |
| `DB_HOST`, `DB_PORT` | `localhost` and `3306` for Local instance MySQL80 |
| `DB_NAME` | `athenaeum` |
| `DB_USER`, `DB_PASSWORD` | Dedicated app account and its password |
| `COOKIE_SECURE` | `false` for local HTTP. Use `true` behind HTTPS. |
| `REMEMBER_ME_DAYS` | Learner device token lifetime. Defaults to 30 days. |
| `FLASK_DEBUG` | `0` by default. Set it to `1` only when debugging locally. |
| `LOCAL_SUMMARIES_ENABLED`, `LOCAL_STUDY_GENERATION_ENABLED` | Enable local draft previews by default. Manual entry works with either disabled. |
| `STUDY_NEW_CARD_LIMIT` | Maximum new cards introduced per review session, 10 by default. Use 0 for due cards only. |
| `STUDY_AGAIN_MINUTES`, `STUDY_GOOD_DAYS`, `STUDY_EASY_DAYS`, `STUDY_MAX_INTERVAL_DAYS` | Default interval parameters of 10 minutes, 3 days, 7 days, and 365 days. |

## Set up MySQL Workbench

### Fresh installation

1. Open **Local instance MySQL80** in Workbench and sign in as a MySQL administrator.
2. Use **File → Open SQL Script** to open `database/schema.sql`. Execute the whole script with the lightning-bolt toolbar button. It creates `athenaeum` and all 25 tables.
3. In a separate Workbench SQL tab, create the application account if it does not already exist. Replace the placeholder locally with a strong password. Save the same password as `DB_PASSWORD` in the local `.env`, and avoid putting it in a tracked SQL file.

   ```sql
   CREATE USER 'athenaeum_app'@'localhost' IDENTIFIED BY 'REPLACE_WITH_A_PRIVATE_PASSWORD';
   GRANT SELECT, INSERT, UPDATE, DELETE ON athenaeum.* TO 'athenaeum_app'@'localhost';
   ```

4. Back in PowerShell, run the read-only schema checker.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.check_database
   ```

### Existing installation

Run the schema checker first. If it reports missing Archive components, complete the earlier migrations before applying 006. Follow the [Day 5 Workbench steps](docs/ACTIVE_RECALL.md#upgrade-an-existing-database). Earlier installations may first require migrations 002–004. [Archive migration guide](docs/ARCHIVE.md#install-or-migrate)

Use the incremental scripts for upgrades. Complete 005 and 006 for the Archive and active recall, 007 and 008 for the timer and calendar, 009 for workspace consolidation, 010 for The Agora, and 011 for Scholar Profile. [Day 7.5 Workbench steps](docs/DESIGN_RESTORATION.md#upgrade-an-existing-database-in-mysql-workbench)

To compare Workbench with Flask, run the following in Workbench and compare the host name and port with the checker output. `USE athenaeum` also selects the database for subsequent unqualified queries in that tab.

```sql
USE athenaeum;
SELECT DATABASE(), VERSION(), @@hostname, @@port;
SHOW TABLES;
```

## Start and create accounts

```powershell
.\.venv\Scripts\python.exe run.py
```

Open http://127.0.0.1:5000 and select **Create a learner account**. Use a password of at least 15 characters. Sign in with the username or email you registered. Use a separate account for the curator. Run the command below from the repository root and enter the credentials at the prompts. The password prompt hides typed characters.

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin
```

## Run tests

```powershell
.\.venv\Scripts\python.exe -m flask --app run routes
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

The MySQL workflow tests skip when no test credentials are configured. To run them, use a disposable database named `athenaeum_test`. In an unsaved Workbench tab on your test server, copy the latest `schema.sql` and change its two database statements from `athenaeum` to `athenaeum_test`. Execute the copy, then give a separate test account `SELECT, INSERT, UPDATE, DELETE` on `athenaeum_test.*`. Set `ATHENAEUM_TEST_DB_USER` and `ATHENAEUM_TEST_DB_PASSWORD` in your local PowerShell session. Set `ATHENAEUM_TEST_DB_HOST` and `ATHENAEUM_TEST_DB_PORT` if they differ from `127.0.0.1:3306`. Run pytest again. The integration tests commit uniquely named test records to that disposable schema.

See the [Day 5 test guide](docs/ACTIVE_RECALL.md#testing) for coverage, a writable temporary directory option, and manual checks.

## How the app is organized

`app/__init__.py` creates Flask and registers its blueprints. Routes handle requests and render templates. Services validate rules and set transaction boundaries. Repositories execute parameterized SQL, and models represent records and computed values. `app/database.py` opens a connection on demand and Flask closes it at the end of the context. Authorization decorators load the current account and enforce role requirements. [Day 5 architecture](docs/ACTIVE_RECALL.md#architecture)

## Limits and planned work

This is a local Day 1–7 demonstration. A public deployment needs HTTPS, a production WSGI server, secure cookies, rate limiting, monitored logs, backups, and a pinned frontend asset bundle. Some existing screens use external Tailwind and Stitch assets. The Desk bundles the philosopher portrait locally and uses a local stylesheet. Planner reminders appear on open or refresh. [Desk architecture, attribution, and feed limits](docs/SANCTUARY_DESK.md)
