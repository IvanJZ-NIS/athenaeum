# Day 8.1 learning and deployment notes

## Upgrade an existing MySQL database

1. Back up the MySQL schema and the private upload directory together. Connect to the intended MySQL server in Workbench with an account that can alter the Athenaeum schema. The application’s runtime account can continue using its existing DML permissions.
2. Select **File → Open SQL Script** and open `database/migrations/012_learning_refinements.sql`. Verify the connection and the `USE athenaeum` statement. Use the lightning bolt to execute the entire script. Existing projects with a different schema name should adjust the USE statement in a local copy.
3. Run `python -m scripts.check_database` from the project root after the upgrade. For a fresh installation, run `database/schema.sql`, which includes the same columns.

The migration adds flashcard participation, quiz and attempt passing thresholds, optional question topics and ordering, and a reading-list category. Existing cards start as participants with their current schedules and review logs. New cards saved by the upgraded app start in Practice Only and can be enrolled individually. Existing attempt scores and answer snapshots retain their previous values. Existing quizzes and historical attempts use a 75% default threshold. Existing bookmarks are initially unclassified. The existing unique key on document summaries already keeps one approved summary per document.

Run these read-only checks after applying the script.

```sql
SELECT table_name, column_name, column_type, column_default
FROM information_schema.columns
WHERE table_schema = DATABASE()
  AND (table_name, column_name) IN (
    ('flashcards', 'is_scheduled'),
    ('quizzes', 'passing_threshold'),
    ('quiz_attempts', 'passing_threshold'),
    ('quiz_questions', 'topic'),
    ('quiz_questions', 'sort_order'),
    ('news_bookmarks', 'category')
  )
ORDER BY table_name, column_name;

SELECT COUNT(*) AS schedule_log_count FROM flashcard_review_logs;
SELECT COUNT(*) AS attempt_count FROM quiz_attempts;
SELECT COUNT(*) AS saved_item_count FROM news_bookmarks;
```

Before 012, the application uses the earlier scheduling participation behavior, 75% quiz interpretation, and uncategorized bookmarks. It hides controls that need missing columns.

## Documents and generation

| Upload | Preview and source references |
| --- | --- |
| PDF | Private browser PDF preview with native navigation where available, plus extracted text by page. Scanned and encrypted PDFs may be downloadable without extractable text. No OCR is bundled. |
| Markdown | Escaped UTF-8 content with section headings and paragraphs. Raw HTML, remote images and embedded links remain inert. |
| Word DOCX | Bounded text preview of paragraphs, heading sections, and table-cell text. |
| PowerPoint PPTX | Bounded text preview in presentation order with slide numbers and available body text from speaker notes. |

Office previews extract text locally and do not reproduce slide layout, media, or exact typography. The worker opens only known XML parts. It rejects unsafe archive paths, encrypted members, macros, embedded objects, and oversized ZIP or XML content. It never fetches external references. Existing 10 MB uploads and the 12-second worker timeout still apply. Private files live outside static assets. Preview HTML is rendered per request and creates no derivative files. The browser’s file control requires reselecting the file after a rejected submission.

Manual creation and the local extractive provider are available. `LOCAL_SUMMARIES_ENABLED` and `LOCAL_STUDY_GENERATION_ENABLED` control extractive drafts. The provider ranks source sentences and prepares structured summary excerpts, definition prompts, and term-completion questions. Drafts are editable and require approval before saving. A small source may produce too few useful questions. Genuine generative AI and external APIs are inactive. Running a future local model would require a permitted model license, measured RAM and compute for the selected quantization and context size, an isolated private runtime with outbound network access blocked, output validation, review and approval, and a deployment plan for model files and inference.

## Agora and the Curator’s Desk

Following a cold approved feed now requests its first headlines and reports success or a retryable failure. A failed fetch preserves any existing cache. Website bookmarks open manually. Suggestions go through Correspondence and do not automatically change the feed allowlist. Agora uses locally bundled attributed engraving artwork as editorial fallback. Cached titles, publication dates, and links still come from the publishers. [Portrait credits](LUMEN_NOCTIS.md)

To create an administrator locally, activate the existing virtual environment, then run `python -m scripts.create_admin` from the repository root. Enter a unique username and email and a strong password when prompted. The password prompt does not echo input. Sign in at `/auth/login` and verify the redirect to `/admin/dashboard`. The Curator’s Desk displays aggregate account counts and recent learner status. It also supports reviewing and responding to correspondence. Account status writes and publisher approval are outside this interface.

## Hosting

The document worker uses existing `pypdf` and `defusedxml` dependencies. The Word and PowerPoint text previews require no Office executable or remote conversion service. Provision persistent private file storage and mount it for all workers. Keep the schema and upload-volume backups coordinated. Use a production WSGI server, hosted MySQL 8, secrets outside version control, HTTPS, and secure cookies. For production, also verify the worker’s memory and CPU limits under concurrent uploads and enforce filesystem and network restrictions at the host level. Keep feed egress limited to the approved publishers. Native PDF and datetime controls depend on the browser, which owns the date/time popup’s appearance. Verify them on the intended desktop and mobile browsers. [Existing deployment checklist](FINAL_USABILITY.md#hosted-deployment-readiness)
