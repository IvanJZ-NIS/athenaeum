# Day 5 · Dialectics & Active Recall

The Archive owns decks and quizzes. The Archive tabs and the Dialectics dashboard read the same records. Start a review from Dialectics, an archive, or a deck. Authors can edit a quiz’s answer key in its question editor. Learner-facing preview and take pages show prompts and choices, and the result page shows the saved explanations after submission.

## Upgrade an existing database

1. Stop Flask with **Ctrl+C**. In MySQL Workbench, open **Local instance MySQL80** at `localhost:3306` and authenticate as the administrator. Keep the dedicated application account in `.env`.
2. Open **Server → Data Export**, select `athenaeum`, choose **Dump Structure and Data** and **Export to Self-Contained File**, and select **Start Export**. Store the export privately outside the repository. Copy `instance/uploads` to a private backup if it exists.
3. In a new query tab, run the inspection below. The known partial installation has all three starter flashcard tables, the composite archive key, nullable `notes.archive_id` and `materials.archive_id`, and no `document_summaries`. Run earlier migrations 002–004 in order first if those tables are missing. See the [Archive migration guide](ARCHIVE.md#install-or-migrate).

   ```sql
   USE athenaeum;
   SELECT DATABASE(), VERSION(), @@hostname, @@port;
   SHOW CREATE TABLE archives;
   SHOW TABLES;
   SELECT TABLE_NAME, IS_NULLABLE FROM information_schema.columns
   WHERE TABLE_SCHEMA = DATABASE() AND COLUMN_NAME = 'archive_id'
     AND TABLE_NAME IN ('notes', 'materials');
   ```

4. If Day 4 is incomplete, use **File → Open SQL Script** to open `database/migrations/005_unified_archives.sql`. Execute the whole script using the lightning-bolt toolbar action for the entire script. Confirm the before and after note/document totals match and both unassigned counts finish at zero.
5. If the three starter study tables exist, run the preflight below. Both results should be zero. If either is positive, inspect the affected legacy records and choose how to preserve their content before tightening constraints.

   ```sql
   USE athenaeum;
   SELECT COUNT(*) AS invalid_deck_names
   FROM flashcard_decks WHERE CHAR_LENGTH(TRIM(name)) = 0;
   SELECT COUNT(*) AS invalid_cards
   FROM flashcards WHERE CHAR_LENGTH(TRIM(question)) NOT BETWEEN 1 AND 500
                        OR CHAR_LENGTH(TRIM(answer)) NOT BETWEEN 1 AND 1500;
   ```

6. Open and execute `database/migrations/006_active_recall.sql` as the administrator. MySQL commits DDL one statement at a time. If Workbench reports an error, stop, fix the reported condition, and rerun. The known starter tables are upgraded in place. Existing rows keep their IDs and timestamps, gain revision zero, and have empty provenance and session keys.
7. From PowerShell in the repository root, run the checker and start Flask after it reports that required columns and keys are present.

   ```powershell
   .\.venv\Scripts\python.exe -m scripts.check_database
   .\.venv\Scripts\python.exe run.py
   ```

8. At `http://127.0.0.1:5000`, sign in as a learner. Open an archive, create a deck and a quiz, and add a card and a question. Review the card in Dialectics and take the quiz. The Sanctuary Desk then shows the review and score.

The existing grant of `SELECT, INSERT, UPDATE, DELETE ON athenaeum.*` covers the new tables. For a fresh database, use `database/schema.sql` as documented in [README](../README.md).

## Data model

| Table | Main fields | Ownership and indexing |
| --- | --- | --- |
| `flashcard_decks` | Name, description, timestamps | Composite archive FK, unique `(user_id, deck_id)`, archive lookup index, nonblank name check |
| `flashcards` | Question, answer, explanation, optional source snapshot, state, due time, interval, ease, repetitions, lapses, last review, revision | Composite deck FK, unique `(user_id, card_id)`, owner/due index, content length check |
| `flashcard_review_logs` | Rating, before/after state JSON, UTC review time, optional session key for legacy rows | Composite card FK, owner/date index, unique owner/session/card entry |
| `quizzes` | Title, description, timestamps | Composite archive FK, unique `(user_id, quiz_id)`, archive lookup index, nonblank title check |
| `quiz_questions` | Prompt, ordered choices JSON, zero-based correct index, explanation, optional source snapshot | Composite quiz FK, owner/quiz/question index, checks on prompt length, array length, and index |
| `quiz_attempts` | Quiz title snapshot, total, correct count, percentage, UTC attempt time, submission key | Composite quiz FK, unique owner/attempt and owner/submission keys, per-quiz and owner/date history indexes, score check |
| `quiz_attempt_answers` | Position, question snapshot, selected index, correctness | Composite attempt FK, owner/attempt/position primary key, position, index and correctness checks |

Each relationship uses the parent record’s owner. An answer points to its attempt and stores a question snapshot that is independent of later edits. Provenance is an optional owner-verified snapshot of source kind, ID, archive, title, and actual PDF page when applicable. It remains readable after the source is moved or deleted. The study UI treats the reference as the origin of the draft. A later edit may change the card meaning.

## Architecture

Routes use the authenticated learner ID, verify ownership, require CSRF on mutations, and return private, non-cacheable responses. Repositories query MySQL with bound parameters. Services own validation and the transaction boundary. Mutations acquire archive locks in ID order so content edits and archiving serialize. MySQL owns stored data and Flask renders it with the existing workspace typography and colors.

### Review and scheduling

`Scheduler` accepts an immutable `ScheduleState`, rating, and timestamp. `IntervalScheduler` implements the current strategy, and Flask’s `STUDY_SCHEDULER` can receive another implementation with the same contract. The calculation is independent of Flask, MySQL, and generation.

- **Again** schedules ten minutes by default, resets repetitions, and reduces ease by 0.20. A new or learning card enters or stays in Learning. A review or relearning card goes to Relearning. A lapse is counted only on entry from Review.
- **Hard** uses about 1.2× the previous interval, starts at one day, and reduces ease by 0.15.
- **Good** starts at three days or uses the previous interval times current ease, with at least one day of growth before capping.
- **Easy** starts at seven days or uses the previous interval times ease times 1.3, with at least one day of growth before capping. It increases ease by 0.15.

Hard, Good, and Easy move the card to Review and increment repetitions. Ease is bounded to 1.30–3.00 by default. The default interval cap is 365 days. At the cap, some ratings share the same interval. This is an Anki-inspired policy for the MVP.

The session cutoff is fixed at start. The queue rechecks archive activity and current eligibility at each step. It orders due reviews by timestamp and card ID before introducing up to the configured number of new cards. A card rated Again returns in a future session once due. A session can finish with fewer cards than its initial estimate if cards are reviewed elsewhere or archives are removed from the active queue. Session progress comes from saved logs.

The server generates rating previews. On submission it verifies the signed learner, session, scope, and card revision, locks the archive and card, verifies eligibility, then commits the schedule update and before/after log together. A stale form cannot write a second review. A unique owner/session/card index also guards duplicate rows. Card edits preserve the schedule by default. An explicit reset sets the card to New while retaining its earlier logs. Permanent card or deck deletion removes the corresponding logs. Archiving and restoring preserve due dates and history. “Today” on the Sanctuary Desk follows UTC, and due-today includes overdue cards.

### Quizzes

A question contains two to six nonblank, distinct choices. JSON keeps the display order and lets a one-correct-answer question update in one row. MySQL checks the array length and index, and the application validates the text and uniqueness of individual choices. This representation favors simple authoring and snapshot reads over analytics across answer choices.

A signed attempt token binds the learner and quiz to a hash of the exact version shown. Scoring reads the authoritative version under the archive and quiz locks. The service requires every question to be answered once and rejects unknown IDs, invalid indexes, and stale versions. It then saves the attempt and ordered and scored answer snapshots in one transaction. Retrying the same token returns the saved result. Retaking starts a new attempt. Existing results continue to show the title, prompt, choices, submitted answer, answer key, and explanation from submission time after the quiz changes.

### Local generation

The three-operation `StudyGenerationProvider` contract keeps generation separate from extraction, validation, and persistence. PDF drafts reuse the bounded parser subprocess. Folios supply plain text. Saved summaries supply the learner-approved overview and available definitions and takeaways. The local provider copies excerpts for summaries and uses actual source sentences for fill-in-the-blank cards and questions. Multiple-choice distractors come from other words in the source. This approach can yield ambiguous questions. The editable preview lets the learner correct choices, remove candidates, and select an existing owned target in any active archive. Drafting is capped at 30,000 source characters and 10 questions. A short or scanned source can produce an actionable validation message.

Preview writes no content. Approval rechecks ownership and active state for both the source and target, validates the edited fields, and saves the chosen questions together. The signed preview records the source and candidate page numbers. That signature gives integrity and expiry. The draft’s visible content and form tokens remain private within the authenticated page. Standard duplicate approvals to the same target are recognized while at least one saved item from that draft remains.

External generation is disabled. A future adapter would read a server-side API credential from an environment variable and authenticate its provider requests over HTTPS. The server would enforce request sizes and quotas, parse and validate the provider’s structured JSON response, and send any valid draft through preview. Keep credentials out of templates, browser scripts, logs, HTTP responses, and Git. Verify age and account eligibility, regional availability, pricing, privacy terms, consent, and document retention before considering external processing. The local implementation needs no provider keys and sends no learner documents to a generation service.

## Testing

Run the unit tests from PowerShell.

```powershell
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
```

For integration tests, create the disposable `athenaeum_test` database and test account as described in [README](../README.md#run-tests). Set `ATHENAEUM_TEST_DB_USER` and `ATHENAEUM_TEST_DB_PASSWORD` in the shell. The test host and port default to `127.0.0.1:3306`. If Windows denies access to the default pytest temp directory, use a fresh ignored workspace path.

```powershell
$studyTestPath = "./instance/pytest-day5-$([guid]::NewGuid().ToString('N'))"
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp $studyTestPath
```

Coverage includes the original authentication, administration, workspace and PDF workflows, plus deck/card edits, scope and archive eligibility, new-card limits, transaction rollback, stale and duplicate submissions, quiz history, and draft workflows using private PDFs, folios, and summaries. For a browser check, use a narrow viewport and keyboard navigation through Reveal answer, all four ratings, and the quiz choice groups. Verify long questions wrap, focus is visible, and the result layout remains readable.

## Production limits

A public deployment needs HTTPS with secure cookies, rate limits for login and PDF work, upload quotas and malware scanning, a stronger PDF sandbox, monitoring, and tested backup/restore. The dashboard still loads third-party Tailwind and existing design resources. Bundle and audit those assets before public use. Source snapshots may need an explicit erasure policy if a deployment must remove all derived metadata. The review history is tied to the card’s lifetime. Legacy starter timestamps remain as stored.
