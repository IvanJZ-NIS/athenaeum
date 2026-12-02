# Day 7.7 usability and deployment review

## Interface decisions

The bookmark is the primary way to move between the Desk, Archive, and Study Tracker. The Archive keeps its own section tabs, the Tracker keeps its study-history link, and the Desk keeps its link to the full Planner. The profile opens directly to account management. Its sign-out form uses the same CSRF-protected POST as before. On standalone pages, the Athenaeum emblem links back to the Desk.

New Planner Entry, Create Archive, and Log Past Study open in a shared native dialog. Flask renders the same forms for the dialog and for direct URLs. The browser posts to the same endpoints, keeps invalid values in the dialog, prevents a second in-flight submit, and restores focus when the dialog is cancelled. A successful save reloads the originating workspace, except archive creation opens the active overview so search filters cannot hide the new folder. Task creation starts in Pending status. If JavaScript is disabled, the Planner type selector opens the corresponding form after Continue.

The archive's optional default classification remains because it supplies a default for related study workflows. Additional labels serve folder filtering. The service continues to include the default classification among the archive's labels.

Manage classifications opens the shared dialog from The Archive and Scholar Profile. Search, create, edit, deactivate, and restore stay inside it. The Archive refreshes its label filter and folder tags after the dialog closes following a change.

The full Planner shares one calendar projection across Year, Month, Week, and Day views. Year shows twelve clickable months. Week starts on Monday. The Desk uses the same month toolbar in compact form. Its calendar keeps completed-study indicators, while its selected-day agenda lists tasks and events. The heatmap and full Planner still expose completed-study detail.

The Agora offers one cached, eligible headline per followed source. The carousel advances only on user input and skips duplicate URLs. The saved reading list stays on the source-management page and also accepts manually entered HTTPS website bookmarks. Saving an article copies its title and validated URL into the existing owner-scoped bookmark table, independent of the feed cache. The existing 50-bookmark limit still applies.

## Time and schema

Learner views now use Philippine Standard Time through the Asia/Manila IANA zone. Authoritative timed records stay in UTC. All-day entries and date-only deadlines keep their original dates. The old timezone-preference column remains in the schema for compatibility and is ignored by the learner workflows. Historical records now display in Philippine time even if they were created under a different preference. Daily reflections use the Philippine calendar day.

Day 7.7 needs no migration. On an existing installation, run `python -m scripts.check_database`. If it reports that earlier migrations are missing, follow the existing setup instructions. The local Day 7.7 readiness check found all required tables, columns and keys. [Existing installation and migrations](DESIGN_RESTORATION.md#upgrade-an-existing-database-in-mysql-workbench)

## Hosted deployment readiness

The local application is suitable for a demonstration. Public hosting still needs the preparations below.

| Area | Current behavior and remaining work |
| --- | --- |
| Python and startup | Dependencies are pinned in `requirements.txt`. `run.py` exposes the WSGI app as `run:app` and starts Flask's loopback development server when run directly. Verify the pinned dependencies against the host's Python version and start a dedicated WSGI server behind the host's HTTPS proxy. Keep debug mode disabled. |
| Environment and secrets | Set `SECRET_KEY`, `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, and `COOKIE_SECURE=true` using the host's secret settings. Keep the signing key stable across workers and restarts. Verify secure session and Remember Me cookies end to end over HTTPS. |
| MySQL and migration access | Workbench is a client. Provision a MySQL 8 database reachable from the hosted application over a private network or authenticated TLS. The app account needs only its runtime DML grants. Use a separate schema account for initialization and incremental migrations. Connector hostname and CA verification are not configured explicitly in the current app. Configure and verify these if using a remote TLS connection. |
| Private PDFs | Mount persistent writable storage at `instance/uploads` or configure `UPLOAD_FOLDER` through app configuration. Keep files outside the public static directory, ensure all serving instances see the same files, and test authorized download after restart. |
| Assets and feeds | The workspace art and scripts are local. Some login assets and fonts still load from third parties. Bundle them or test their availability on the target network. Feed updates use approved destinations, per-source timeouts, response-size limits, and caching. Check outbound HTTPS and configure worker timeouts for sequential feed refreshes. |
| Monitoring and recovery | Configure WSGI/application logs and avoid recording private form values. There is no dedicated health endpoint. Add a minimal liveness check and a readiness check for the database and upload volume before public launch. Back up the database and private uploads together and test restoring them to a separate environment. |
| Release verification | Provision a curator if needed. On a staging copy, verify secure login, learner and curator authorization, upload and download after restart, and a Philippine-midnight calendar, study, and quote transition. Add host-level rate limiting and monitor errors before public access. |

[Flask production deployment](https://flask.palletsprojects.com/en/stable/deploying/) · [MySQL Connector/Python TLS options](https://dev.mysql.com/doc/connector-python/en/connector-python-connectargs.html)
