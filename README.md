# Athenaeum — Personal Sanctuary

Athenaeum is a philosophy-inspired workspace for independent learners. It brings learning subjects, personal tasks, deadlines, and correspondence into one Flask application.

## Day 1–4 features

- **Sanctuary Desk** shows the signed-in learner's active subjects, task counts, completion rate, and next five unfinished deadlines.
- **The Academy** lets learners create, edit, archive, and restore their own subjects.
- **The Archive** brings private PDF documents, searchable folios, and approved document summaries into customizable folders. It supports protected PDF downloads and local extractive summary previews.
- **Discipline Ledger** supports standalone and subject-linked tasks, priorities, deadlines, status filters, completion, reopening, and deletion with confirmation.
- **Correspondence & Support** gives learners a private request history. Administrators use **The Curator's Desk** to review and respond.
- Registration creates learners. A local provisioning script creates administrators. Both roles use the same login.

The application uses Python 3.11+, Flask, Jinja2, Flask-WTF, MySQL 8.0, mysql-connector-python, python-dotenv, and pytest. The interface uses the original Stitch styling with Tailwind and shared CSS for module pages.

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
| `FLASK_DEBUG` | `0` by default. Set it to `1` only when debugging locally. |

## Set up MySQL Workbench

### Fresh installation

1. Open **Local instance MySQL80** in Workbench and sign in as a MySQL administrator.
2. Use **File → Open SQL Script** to open `database/schema.sql`. Execute the whole script with the lightning-bolt toolbar button. It creates `athenaeum` and all eight tables.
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

Run the schema checker first. If it lists all required columns and keys, the database is ready. For an existing Day 3 database, follow the Archive guide to back up the database and uploads and apply migrations `004` and `005` in Workbench. Earlier installations may first need `002_support_request.sql` and `003_learning_workspace.sql`. [Archive migration guide](docs/ARCHIVE.md#install-or-migrate)

The fresh schema uses `CREATE TABLE IF NOT EXISTS`. It leaves existing table definitions intact. Migration `005` adds and populates the Archive relationships in existing notes and materials tables.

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
.\.venv\Scripts\python.exe -m pytest -q
```

The MySQL workflow tests skip when no test credentials are configured. To run them, use a disposable database named `athenaeum_test`. In an unsaved Workbench tab on your test server, copy the latest `schema.sql` and change its two database statements from `athenaeum` to `athenaeum_test`. Execute the copy, then give a separate test account `SELECT, INSERT, UPDATE, DELETE` on `athenaeum_test.*`. Set `ATHENAEUM_TEST_DB_USER` and `ATHENAEUM_TEST_DB_PASSWORD` in your local PowerShell session. Set `ATHENAEUM_TEST_DB_HOST` and `ATHENAEUM_TEST_DB_PORT` if they differ from `127.0.0.1:3306`. Run pytest again. The integration tests commit uniquely named test records to that disposable schema.

## How the app is organized

`app/__init__.py` creates Flask and registers its blueprints. Routes handle requests and render templates. Services validate business rules, repositories run parameterized SQL and commit or roll back writes, and models represent records and computed values. `app/database.py` opens a connection on demand and Flask closes it at the end of the context. Authorization decorators load the current account and enforce role requirements.

## Limits and planned work

This is a local Day 1–4 demonstration. For a public deployment, use an HTTPS reverse proxy and production WSGI server, secure cookies, authentication rate limiting, monitored logs, backups, and a locally built or pinned frontend asset bundle. Tailwind, fonts, and Stitch artwork currently depend on external resources. Upcoming features include flashcards, quizzes, a study tracker, and a calendar. See the Archive guide for local PDF processing, upload storage and backups, and Day 5 design. [Archive guide](docs/ARCHIVE.md)
