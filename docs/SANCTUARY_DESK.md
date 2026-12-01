# Day 7 · Sanctuary Desk

## Database installation

The existing live database was checked at `localhost:3306` with the dedicated application account. Migrations through 009 were already present, with all 21 tables and the Planner constraints. Day 7 adds one migration. The application account uses SELECT, INSERT, UPDATE, and DELETE on `athenaeum`. Its normal grants cover the four added tables.

1. Stop Flask. In MySQL Workbench, connect to **Local instance MySQL80** as the administrator. Under **Server → Data Export**, export the structure and data of `athenaeum` to a private backup. Back up `instance/uploads` separately.
2. Run the following in a query tab to confirm the target and verify the prerequisite Planner indexes.

   ```sql
   USE athenaeum;
   SELECT DATABASE(), VERSION(), @@hostname, @@port;
   SHOW INDEX FROM study_sessions WHERE Key_name = 'uq_planner_active';
   SHOW INDEX FROM study_session_segments WHERE Key_name = 'uq_planner_open';
   ```

3. Use **File → Open SQL Script** and execute `database/migrations/010_agora.sql` in full. If an older installation lacks 005–009, complete the earlier scripts in order first. [Earlier Workbench recovery](WORKSPACE_CONSOLIDATION.md#workbench-recovery-and-verification)
4. Verify the new tables and two opt-in publisher rows.

   ```sql
   USE athenaeum;
   SHOW TABLES LIKE 'news_%';
   SHOW TABLES LIKE 'user_news_sources';
   SELECT source_key, source_type, is_active FROM news_sources ORDER BY source_key;
   SHOW INDEX FROM news_items WHERE Key_name = 'uq_news_entry';
   ```

   Expect `news_sources`, `news_items`, `news_bookmarks`, `user_news_sources`, both publisher keys, and the unique source/entry index. Migration 010 adds no learner subscriptions. A rerun preserves existing preferences and cached items.

5. From the repository root, install the dependency and check the schema before starting Flask. Expect 25 application tables and no missing columns or keys.

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m scripts.check_database
   .\.venv\Scripts\python.exe run.py
   ```

6. Sign in, open **Manage sources** from the Desk or Settings, follow a publisher, and select **Refresh sources** on the Desk. Set a local timezone under Contemplation as desired.

A fresh installation uses `database/schema.sql`. The Desk remains available when Agora tables are missing and shows the setup message for that feature.

## Desk and Planner

`DashboardService` supplies the learner’s local date, daily quote, cached feed, heatmap, monthly agenda, obligations, reminders, latest score, due cards, and any running or paused session. The route handles HTTP access and renders the view. The calendar and daily agenda components also work in standalone and archive-specific Planner routes. Dates selected on the Desk stay on the Desk. The full Planner still manages undated tasks and existing event operations.

Tasks remain authoritative for deadlines and status. Completed study appears from the study tables and personal events remain in `calendar_events`. The Desk shows overdue tasks and events due in the next two weeks. It keeps the original bookmark navigation and the Archive’s folder cards. The mobile layout stacks the journal, study activity, and Planner.

## Philosophy of the Day

The local catalog contains 30 selected excerpts from one verified author. Passages were transcribed from the George Long translation as published by Standard Ebooks. References link to each original book in the edition. Book references are used because its online text does not consistently label numbered passages. Stable catalog IDs and the learner’s local date determine the selection. The default zone is `Asia/Manila`. [George Long edition of Meditations](https://standardebooks.org/ebooks/marcus-aurelius/meditations/george-long)

The locally bundled portrait is the 1583 copper engraving of Marcus Aurelius by Giovanni Battista de’ Cavalieri, digitized by Biblioteca comunale di Trento. The source file is released under CC0 1.0. The Desk links to the edition, the artwork record, and the license. [Wikimedia Commons artwork record](https://commons.wikimedia.org/wiki/File:Antoninus_Marcus_Aurelius.jpg) [CC0 dedication](https://creativecommons.org/publicdomain/zero/1.0/)

## The Agora

Publisher catalog and conditional-request headers live in `news_sources`. `user_news_sources` owns each learner’s subscription and refresh throttle. `news_items` is the shared cache, keyed by source and a SHA-256 digest of the validated article URL with its fragment removed. `news_bookmarks` holds HTTPS links owned by the learner. Bookmarks open in the browser and never start a server-side feed fetch.

The initial catalog contains [NASA News Releases](https://www.nasa.gov/rss-feeds/) and [Python Insider](https://blog.python.org/). Their [NASA RSS endpoint](https://www.nasa.gov/news-release/feed/) and [Python RSS endpoint](https://blog.python.org/rss.xml) returned valid feeds during development. The parser accepts RSS 2.0 and Atom. There is no automatic YouTube subscription in the initial catalog. Save an HTTPS channel bookmark and open it manually. The initial sources display publisher names, headlines, and original publication dates when provided. They omit article bodies, excerpts, and remote images.

Dashboard requests read MySQL only for headlines. Explicit POST refreshes use a one-minute per-learner throttle and a shared 15-minute per-publisher cooldown. The downloader accepts only exact HTTPS registry URLs, checks all returned DNS addresses, connects to the validated numeric address with TLS hostname verification, refuses redirects, and caps read time and payload size. The safe XML parser rejects DTD and entity expansion. Titles become plain text and Jinja escapes them. External links use validated HTTPS and new-tab isolation. A failed fetch leaves the last successful cache intact. Filtration and refresh timestamps use the actual publication and fetch times. Conditional ETag and Last-Modified requests support 304 responses.

For public deployment, add network-level egress rules as a second layer of protection, monitor publisher failures, and maintain the approved registry as endpoints and terms change. DNS lookup duration is governed by the operating-system resolver. Publishers can still be unavailable because of connectivity, policy, or latency. There is no background fetch job, remote embed, or paid API. Learner data stays in Athenaeum.

## Heatmap and tests

The heatmap uses completed study sessions and their closed active segments. It splits each segment at local midnight and omits paused and cancelled time. Classification filters use the recorded snapshot, including historic labels removed from their archives later. A 45-minute session with two labels is 45 minutes overall and can appear under each filter. Label subtotals overlap. Zero-activity dates remain selectable. The grid supports arrow keys, and the date form works with JavaScript disabled.

Run the regression suite from the project environment. Use the disposable `athenaeum_test` database for integration tests. [Test database setup](../README.md#run-tests)

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --ignore=instance
```

Before deployment, apply 010 on the intended MySQL instance, verify one followed publisher and one archived study date, and check the password manager and reminders in your usual browser.
