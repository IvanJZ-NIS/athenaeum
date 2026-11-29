# The Archive — Day 4

## Install or migrate

Fresh installations can run `database/schema.sql` once as a MySQL administrator. It creates all eight tables, including the Archive tables. For existing installations, use the incremental scripts below. Changing a SQL file in Git does not change a running database.

1. Stop the local Flask server with **Ctrl+C**. Open **Local instance MySQL80** in MySQL Workbench and sign in with your local administrative account.
2. Open **Server → Data Export**, select **athenaeum**, choose **Dump Structure and Data** and **Export to Self-Contained File**, and start the export to a private location outside Git. Copy the application's `instance/uploads/` directory to the same private backup location if it exists. Keep the database export and uploaded files together.
3. In a Workbench SQL tab run `USE athenaeum; SHOW TABLES;`. If either `notes` or `materials` is missing, use **File → Open SQL Script** to open `database/migrations/004_knowledge_library.sql`, then execute the entire script with the main lightning-bolt button. Its table creation is safe to repeat.
4. Open `database/migrations/005_unified_archives.sql` the same way and execute the entire file. Compare its **before** and **after** result tabs. The counts for notes and materials should match and both unassigned counts should be zero. If an error appears, stop and check the Action Output before launching Flask. MySQL DDL commits independently and a rerun resumes the completed steps. If the script reports a non-null conversion error, verify whether a conflicting folder already uses a reserved migration name with a different subject.
5. Run the following in PowerShell from the repository root:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m scripts.check_database
   .\.venv\Scripts\python.exe run.py
   ```

Sign in as a learner and open **The Archive** from the Sanctuary Desk. Create a folder, write a folio or upload a PDF, and refresh the folder to see the saved item. An existing direct note link such as `/notes/12` still checks the owner and opens the folio in its archive. Legacy global notes and materials links go to The Archive.

## Data model and preservation

- **The Academy** owns subjects. A subject can be linked to several archive folders. A folder can also be personal with no subject.
- **Archives** belong to one user. Folder names are unique per learner. The optional subject relationship uses the learner ID and subject ID together.
- **Notes and materials** retain separate tables and their existing record IDs. Every item has a required `archive_id` and a composite foreign key that checks `(user_id, archive_id)`. The folder is the source of truth for the current subject. The old `subject_id` values are retained as a migration snapshot. The migration removes their obsolete cascading foreign keys after assigning every item to a folder and making the folder required.
- The migration groups old subject-linked content by owner and subject, using the subject name and ID in the folder name. Unassociated content goes in **Personal Collection**. It assigns folders only to unassigned items. It preserves note text, timestamps, pins, IDs, and document metadata and filenames, and leaves uploaded files in place. It initializes the new document modification timestamp from the existing upload timestamp.
- **Document summaries** store one approved summary per document, with a composite foreign key back to the source. Moving a document moves its summary with it. Removing a document explicitly also removes its summary, as stated in the confirmation.
- Archiving a folder hides it from active lists and dashboard counts. The owner can still browse it from **Archived** in read-only mode and restore it without recreating content. The Archive has no permanent folder deletion action.

## Reading and generating a summary

A Flask route verifies the learner role and ownership. The material service checks metadata and file size, uses a sanitized display filename and a random storage filename, and writes the PDF under `instance/uploads/`. A repository stores metadata in MySQL. Failed inserts clean up new files. Moves update the folder ID while retaining the original file. Deletion removes metadata first and then attempts file cleanup.

Opening a document runs the PDF parser in a separate process with file, page, stream, output, and wall-clock limits. The reader page renders escaped text with page numbers. Downloads serve the original as an attachment through an owner-checked route. This provides a simple reader for text PDFs, and scanned or encrypted PDFs can still be downloaded. OCR and PDF layout rendering are outside this release. The parsing dependency is [pypdf](https://pypi.org/project/pypdf/7.1.1/).

For summaries, the local provider ranks and copies sentences from the source PDF and supplies terms and page numbers drawn from extracted text. It leaves definitions blank for the learner to add. The preview is editable and only **Approve and save summary** persists it. A time-limited signed token binds page references to the learner and source document. A manual summary can also be saved without a preview. The approved structured body is stored in MySQL as JSON with source, provider, and dates. Set `LOCAL_SUMMARIES_ENABLED=false` to disable preview generation while keeping manual summaries.

## Future providers and Day 5

The Python `StudyGenerationProvider` interface separates summarization, flashcard, and quiz generation from the archive routes. The local provider implements extraction-based summaries. The flashcard and quiz methods are placeholders and the application has no external provider adapter.

An external adapter would read server-side environment variables for provider settings. It would authenticate HTTPS requests with a server-held API credential, accept only the expected structured JSON response, and validate types, bounds, page references, question counts, duplicate questions, and multiple-choice answer indexes. Its output would go to a learner-editable preview for approval before save. Keep credentials out of templates, client JavaScript, logs, and Git. Before implementing an external adapter, verify age and account eligibility, regional availability, privacy/data-handling terms, model availability, usage limits, and whether learner consent is required for document transmission.

Stable composite owner keys on archives, notes, materials, and summaries are available for future foreign keys. The Day 5 design is:

- `flashcard_decks` and `quizzes` belong to `(user_id, archive_id)`. Optional source references use composite owner keys back to the original note, material, or summary. Source references remain nullable so learners can author cards and quizzes manually.
- `flashcards` belong to decks with `due_at`, `interval_days`, `ease_factor` or equivalent, `repetitions`, `lapse_count`, `learning_state`, and `last_reviewed_at`. `flashcard_review_logs` retain learner, card, timestamp, rating, and previous/new scheduling state.
- The global queue will read due cards across active folders, excluding archived folders until restoration. Each card has one record irrespective of where learners open it. Again, Hard, Good, and Easy will feed a deterministic interval scheduler independent of the generation provider.
- `quiz_questions` and `quiz_attempts` belong to a quiz. `quiz_attempt_answers` link attempts and questions within the same learner and quiz. Attempts retain scoring and explanation history.

Flashcard and quiz screens currently show availability information only. The scheduler, review and attempt tables, automatic scoring, and question generation are Day 5 work.

## Production limits and testing

PDF parsing and attachment downloads do not guarantee a file is safe. Public deployments need malware scanning, per-user storage quotas, stronger process isolation and resource controls, rate limits, and durable backups. Reconcile orphaned files and missing metadata regularly. A process failure between local storage and a database commit can leave an orphan. Use private storage permissions for both documents and backups.

Run `python -m pytest -q`. MySQL integration tests require a disposable `athenaeum_test` schema created from the latest `database/schema.sql` with a separate test account, as described in the README. The tests write synthetic PDFs into a temporary upload directory.
