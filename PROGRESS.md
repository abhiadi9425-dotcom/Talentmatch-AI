# TalentMatch AI development progress

## Current state

The existing checkout at `/Users/adityadubey/Talentmatch-AI` is the project workspace for Codex and VS Code. The frontend, API, and PostgreSQL development database run locally with the commands in [README.md](README.md). Recruiters sign in to reuse records, save reviews, and browse results. The synthetic preview offers contextual and embedding-assisted matching.

## Completed

- Verified that local `main` tracks `origin/main` on the [TalentMatch AI GitHub repository](https://github.com/abhiadi9425-dotcom/Talentmatch-AI). A read-only remote query confirmed both pointed to `5e36c8d` at setup verification.
- Configured the owner's commit identity in repository-local Git configuration and verified the settings.
- Opened the existing checkout in VS Code and verified its workspace path. VS Code runs from the Desktop app bundle. Its bundled CLI works and `code` is absent from the shell's PATH.
- Checked development tools. Python 3.14.3, Node.js 26.12.1, npm 11.20.0, and Git 2.50.1 were available. Docker, PostgreSQL command-line tools, and GitHub CLI were unavailable on PATH.
- Added AGENTS.md and this progress log to preserve project context.
- Scaffolded the React frontend with Vite and the FastAPI backend with Uvicorn. The frontend checks API availability through its development proxy. Added pinned backend requirements, an npm lockfile, and ignore rules for local dependencies and build outputs.
- Verified with Python 3.14.3, Node.js 26.12.1, and npm 11.20.0. FastAPI returned HTTP 200 and `{"status":"ok"}` at `GET /health` directly and through Vite. The OpenAPI document exposed the route, Vite served the page and React module, the production frontend build passed, and `pip check` passed. Both servers were stopped after the smoke test.
- Initialized PostgreSQL 18.6 on Apple silicon from the project virtual environment. Applied Alembic revision `0001_initial` for candidates, jobs, and matches. FastAPI connects via SQLAlchemy and psycopg using `DATABASE_URL`.
- Verified migration upgrade, downgrade, reapply, and agreement with SQLAlchemy metadata through `alembic check`. Inserted and joined synthetic records, checked foreign-key and score constraints, and rolled back the fixtures. FastAPI returned HTTP 200 from `/ready` with PostgreSQL available and HTTP 503 with an invalid database target. `/health` remained HTTP 200 in both cases.
- Built the React matching form and FastAPI `POST /api/matches/preview` endpoint. Each recognized job skill shows the source phrase from the job and the matching resume phrase, or indicates that no resume mention was found.
- Verified the browser flow at 75% coverage for the built-in example. Python, FastAPI, and PostgreSQL matched, and Docker had no resume mention. Checked the API directly and through Vite for aliases, duplicates, word boundaries, full and zero overlap, unscored jobs, and input validation. The production frontend build passed.
- Added PDF upload and editable text extraction via `POST /api/resumes/extract`. Verified the browser flow using a two-page synthetic PDF that scored 75% and showed Docker as missing. An API smoke test chained extraction and matching for both a one-page PDF at 25% and a two-page PDF at 75%.
- Verified rejection of unsupported media types, mislabeled and malformed PDFs, PDFs without selectable text, encrypted PDFs, and uploads exceeding file, page, or text limits. The frontend production build and `pip check` passed.
- Extended the existing preview with contextual rules for negation, learning-only resume mentions, and explicitly unnecessary job skills. Added curated paraphrases and directional skill relationships. The response and UI include the source passages and the match type.
- Verified five synthetic scenarios directly against the API and through Vite. In the browser, the built-in pair scored 75%, with “RESTful endpoints” shown as semantic evidence for REST APIs and “Still learning Docker” excluded. Five regression tests and the frontend production build passed.
- Added the recruiter confirmation form, optional notes, and `POST /api/reviews`. Applied revision `0002_reviewed_matches`. `alembic check` confirmed that the models and database agree.
- Saved a 75% synthetic review from the browser and read back the candidate, job, note, and explanation from PostgreSQL. A separate API smoke test verified missing confirmation, stale previews, conflicting ID reuse, and sequential and concurrent retries. Retries saved just one candidate, job, and match per review ID. The matching regression tests and frontend production build passed. Both synthetic reviews remain in the local development database.
- Added a read-only recruiter dashboard with paginated candidates, jobs, and reviewed matches. Candidate and job records link to filtered reviews. Review details show the persisted note, scoring version, and skill evidence. The existing schema supports the feature without a migration.
- Verified the dashboard with the two existing synthetic reviews. The browser displayed the saved 75% match with its Docker follow-up note and source evidence. Verified candidate drill-down and the saved job description in the browser, and checked pagination, both review filters, empty results, invalid page sizes, and missing reviews through the API. Matching regression tests and the frontend production build passed.
- Added interactive recruiter provisioning, sign-in, session restoration, and sign-out. Applied Alembic revision `0003_recruiter_auth`; the migration check passed. FastAPI enforces recruiter sessions on every dashboard route and on review saves.
- Verified that the browser shows sign-in in place of saved records when signed out. A disposable synthetic recruiter signed in through the Vite proxy, read existing reviews, and saved and retrieved an attributed synthetic review. Checked anonymous and invalid-session rejection, session expiry, sign-out revocation, replay rejection, same-origin write header enforcement, and hidden password entry. Removed the disposable recruiter and its test review.
- Added searchable saved-candidate and job pickers to the signed-in preview. A selected job supplies its stored description. Applied migration `0004_reusable_review_records`, which gives matches individual IDs and preserves existing rows. The migration check passed.
- Verified through the Vite proxy and PostgreSQL that two reviews of a synthetic pair linked to the same candidate and job IDs and preserved separate score explanations. Checked both mixed new/reused paths, case-insensitive literal search, concurrent retries, missing-record rollback, stale job descriptions, and existing review visibility. Removed the disposable account and records after the test. The frontend production build and matching regression tests passed.
- Added an opt-in embedding-assisted preview using a pinned MiniLM ONNX model. Verified in the browser that a paraphrase for containerization raised coverage from 0% to 50%, showed cosine similarity 0.71, and left Docker unsupported. Verified through the API and PostgreSQL that saving recomputes the selected method and preserves the baseline and embedding evidence under `minilm-assisted-v1`. The disposable test account and review were removed.
- Expanded the synthetic evaluation with 36 labeled pairs, including 24 reserved for held-out evaluation. Tuned the matcher to preserve the actor across coordinated clauses and filter common patterns that describe observation, third-party work, manual testing, or documentation. The cosine cutoff stayed at 0.45.
- Verified the tuned preview in the browser with the quoted passage, cosine similarity, and cutoff. Verified that FastAPI rejects an observed team-owned activity as evidence and persists a qualifying review as `minilm-assisted-v2`. Eight regression tests and the frontend build passed. Saved v1 explanations remain readable, and disposable verification data was removed.
- Added local OCR for image-only PDF pages. The existing extraction endpoint returns readable text in page order, reports the number of pages extracted by OCR, and flags unreadable pages. The frontend loads the result into the editable resume field.
- Verified the image-only PDF through the Vite proxy, FastAPI extraction, and matching endpoint. OCR recovered Python, FastAPI, and PostgreSQL, yielding 75% coverage against a four-skill job. A mixed PDF preserved native and OCR text in order and flagged its blank page. A blank-only scan returned HTTP 422. All 13 tests and the frontend build passed. The browser file chooser timed out, so the upload interaction was verified through the API rather than in the browser.
- Added three Playwright browser tests using generated synthetic PDF fixtures shared with the Python tests. All three passed in the headless browser. The scanned resume scored 75%, and editing the OCR text to remove FastAPI changed the score to 50%. The suite also verified mixed-page order, the unreadable-page notice, and recovery from a blank scan without losing the resume draft.
- Added [GitHub Actions CI](.github/workflows/ci.yml) with separate Ubuntu jobs for the backend tests, frontend build, and Playwright OCR tests. The workflow is configured for pushes, pull requests, and manual dispatch. It uses Python 3.14, Node.js 26, and checkout and setup actions pinned to release commits.
- Validated the workflow locally with actionlint. All 13 backend tests passed in a fresh Python environment, the frontend built after a clean `npm ci`, and all three Playwright OCR tests passed. The GitHub-hosted Ubuntu jobs have yet to run.
- Prepared the first CI-ready local commit. Reran actionlint, all 13 backend tests, the frontend build, and all three Playwright OCR tests. Reviewed the commit paths for secrets and generated files. The local database, model weights, dependency directories, build output, and browser test artifacts are ignored. A read-only query confirmed GitHub `main` still pointed to the original checkout commit, `5e36c8d`, during preparation.

## Synthetic matcher evaluation

The [original fixture](backend/evaluation/synthetic_matches.json) and
[expanded fixture](backend/evaluation/expanded_matches.json) contain 55
manually labeled synthetic resume–job pairs. The tuning set used 31 pairs.
On that set, raising the cutoff from 0.45 to 0.50 by itself removed one of
seven false positives. Adding the clause filter at 0.45 removed all seven
and preserved 22 of 23 supported skills. This policy was selected before
running the held-out evaluation.

| Held-out matcher | True positives | False positives | False negatives | Precision | Recall | F1 | Exact pairs | Coverage MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Contextual | 7 | 0 | 10 | 100.0% | 41.2% | 0.583 | 13/23 | 0.304 |
| Embedding v1 | 15 | 9 | 2 | 62.5% | 88.2% | 0.732 | 12/23 | 0.435 |
| Embedding v2 | 15 | 1 | 2 | 93.8% | 88.2% | 0.909 | 20/23 | 0.087 |

Metrics are micro-averaged over the skill decisions in 23 scored held-out
pairs. The remaining pair had no recognized job skills and stayed unscored
in all three modes. Embedding v2 still mistook marketing-document version
history for source control and missed one automated-testing and one
version-control paraphrase. Contextual stays the default. The small synthetic
set does not establish how the matcher performs on real resumes.

## Architecture and product decisions

- **Stack.** React for the recruiter interface, FastAPI for the HTTP API, and PostgreSQL for persistence. The README outlines the planned matching engine, including resume parsing, skill extraction, and semantic similarity. Product API contracts and deployment targets remain open.
- **Human review.** A recruiter confirms a scored preview before saving it, with an optional note. The server checks the displayed score and evidence against a fresh computation before committing. Unscored previews stay available for inspection. Use synthetic data for development and tests by default.
- **Local development.** Run Vite on loopback port 5173 and Uvicorn on loopback port 8000. Vite forwards the relative `/health` path to FastAPI so the browser can use the frontend origin during development. The health endpoint checks API liveness. A production frontend will need a host or reverse proxy that routes the health request to the API.
- **Database design.** A private Unix socket and ignored `.postgres/` directory keep the bundled development database local to this checkout. Alembic versions the schema independently of API startup. Each reviewed match has its own key and links to a candidate and job. The database enforces referential integrity and a normalized score between 0 and 1.
- **Matching baseline.** Divide recognized, non-excluded job skills with qualifying resume evidence by all recognized, non-excluded job skills. Each concept counts once. Curated paraphrases and directional relationships provide semantic evidence, such as Docker for containerization. A general containerization mention cannot establish Docker experience. Clause rules cover common negation and learning phrases. Vocabulary coverage and nuanced language remain limitations, so reviewers should check the quoted passages. The endpoint previews matches without storing submissions.
- **Embedding assistance.** Keep the same recognized job skills and contextual evidence. Compare uncovered broad skills against eligible resume clauses with cosine similarity. The tuned clause filter handles common attribution and adjacent-work cues, alongside negation and learning. Named tools still require contextual evidence. Store the contributing clause, similarity, and cutoff with the scoring version. Download the pinned model to the ignored `.models/` cache and use only local files during matching.
- **PDF ingestion.** Use pypdf for selectable text and run bundled RapidOCR models on PDFium-rendered pages without alphabetic text. Preserve page order and bound raster size and document limits. Extracted text stays editable because OCR can misread characters or layout. A page with a usable text layer follows the direct path, so text embedded in images on that page may be missed. Extraction keeps uploads in memory.
- **OCR browser tests.** Playwright starts FastAPI and Vite on dedicated loopback ports, uploads synthetic PDFs through the page's file input, and uses the real OCR and matching endpoints. The API runs without a database URL. Temporary PDFs are removed after the run, and local reports and traces are ignored by Git.
- **CI.** The jobs use the same test and build entry points as local development. The browser job installs headless Chromium and Linux system dependencies. The workflow token has read-only repository access, checkout credentials are not persisted, and the tests do not use a database service or real resumes.
- **Reviewed match storage.** One transaction resolves saved IDs or creates the records entered as new, then saves the review. A unique review UUID and request fingerprint allow safe retries. A JSONB snapshot stores the score, counts, and source evidence with the scoring rule version, alongside the rounded searchable score. The API rejects reuse if the job description differs from the reviewed text. It stores evidence excerpts rather than complete resume documents.
- **Recruiter dashboard.** Use bounded, deterministically ordered list queries and fetch a review's evidence only when opened. Reuse the match explanation display for the stored snapshot so the dashboard reflects what the recruiter originally reviewed.
- **Recruiter authentication.** Provision local accounts through an interactive CLI and store salted scrypt password hashes. Use eight-hour opaque sessions with a hashed token in PostgreSQL and an HttpOnly, SameSite=Strict cookie in the browser. Protected responses use `Cache-Control: no-store`. Mutations require a same-origin request header. Recruiters share local workspace access, and new reviews record the saving recruiter. Existing reviews remain readable after sign-in.

## Elip interview notes

- The browser calls a relative URL on the Vite origin. Vite forwards that request to FastAPI, so local development needs no cross-origin permissions. Explain how a production reverse proxy can serve the frontend and route API calls under one origin.
- A liveness endpoint answers whether the API process can respond. The readiness endpoint checks PostgreSQL connectivity independently. Alembic tracks which schema changes have been applied, so successful readiness and a current migration revision are distinct checks.
- Explain how skill coverage differs from model confidence. Use labeled synthetic resume and job pairs to measure skill extraction precision and recall. Include aliases, negation, and skills outside the vocabulary to show where the baseline needs improvement.
- Explain why a text layer can be extracted directly, while an image-only scan needs OCR. Test extraction independently of scoring so incorrect reading order and parser failures can be diagnosed separately from matching errors.
- Explain the OCR fallback as rasterization followed by text detection and recognition. A scan can have sufficient text to score while still losing a skill name to an OCR error. Editable output and unreadable-page reporting let a recruiter review that evidence before comparing documents.
- Explain why the browser tests assert both OCR text in the editable field and the score after editing it. This verifies the handoff between OCR and matching as well as the extraction result itself.
- Explain why backend tests, the production build, and browser tests are separate CI checks. A failing check points to different layers of the project, and a clean runner exposes missing dependencies that a developer's prepared machine can hide.
- Explain how a curated concept map makes an individual match reproducible. An embedding-based alternative may retrieve more paraphrases. Compare the approaches on labeled pairs and look for false positives from generic, negated, or learning-only language.
- Explain how a transaction avoids partial candidate and job records, and how a database uniqueness constraint makes duplicate submissions safe even when two requests race. A saved explanation snapshot preserves the evidence the recruiter saw if scoring rules change later.
- Explain why the dashboard fetches review summaries first and retrieves the JSONB evidence on demand. This keeps list responses smaller and preserves the historical score without rerunning the matching engine.
- Explain the difference between authentication and authorization. Sign-in verifies a password and creates a session. FastAPI then checks that session on each protected request. A server-side session can be revoked immediately on sign-out, even if a copy of the browser cookie survives.
- Explain why the candidate–job pair identifies a relationship while the review ID identifies an event. Keeping these separate allows repeated evaluations to share the same records while preserving each score and note.
- Explain how normalized sentence vectors turn a dot product into cosine similarity. Show the observed precision–recall trade-off and explain why a similar sentence can still attribute work to a colleague or describe only adjacent experience.
- Explain why the threshold and evidence rules were chosen on development examples and measured on separate held-out examples. Report false positives and recall together so a stricter system cannot look better simply by detecting fewer skills.

## Pending

- Complete manual GitHub authorization if prompted, then recheck the account. The saved Git credential was valid but belonged to a different account than `abhiadi9425-dotcom`. Public remote reads succeeded. Write access has not been tested.
- Broaden the labeled evaluation before changing the default matcher.
- Before deployment, add login throttling and account recovery, and configure HTTPS with secure cookies.
- Await approval to push the CI-ready commit, then verify the first GitHub-hosted CI run.
- Expand automated coverage, security checks, and deployment documentation as the corresponding workflows are implemented.
