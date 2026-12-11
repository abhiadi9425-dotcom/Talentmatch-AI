
# TalentMatch AI

### AI-Powered Recruitment and Candidate Matching Platform

TalentMatch AI is a full-stack, AI-powered recruitment platform designed to simplify recruitment workflows through intelligent resume analysis, natural language processing, semantic candidate-job matching, and application management.

## Project Status

Local matching preview, authenticated recruiter review, and saved-record browsing backed by PostgreSQL.

## Local development

The scaffold was verified with Python 3.14, Node.js 26, and npm 11.
Run these commands from the repository root in two terminals.

**Backend**

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r requirements.txt
backend/.venv/bin/python -m pip install embedded-postgres==18.6.3
backend/.venv/bin/python database/local.py start
export DATABASE_URL="$(backend/.venv/bin/python database/local.py url)"
backend/.venv/bin/alembic upgrade head
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

The bundled PostgreSQL 18.6 setup was verified on Apple silicon. It stores data
in the private, ignored `.postgres/` directory and accepts connections through a
local Unix socket. Run `backend/.venv/bin/python database/local.py stop` to stop it
while keeping the data. If you already run PostgreSQL, you can skip the bundled
server commands and set `DATABASE_URL` to your development database before
running Alembic and Uvicorn.

[`GET /health`](http://127.0.0.1:8000/health) checks API liveness.
[`GET /ready`](http://127.0.0.1:8000/ready) checks database connectivity and
returns HTTP 503 when PostgreSQL is unavailable or unconfigured. Run
`backend/.venv/bin/alembic current` to see the applied revision.

**Recruiter account**

In a terminal with `DATABASE_URL` set, provision a local account after applying
the migrations. Choose your own password at the hidden prompt.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.create_recruiter local-recruiter
```

Choose **Recruiter sign-in** in the frontend. Signed-in recruiters share access
to the local workspace's saved records. Sessions expire after eight hours and
**Sign out** revokes the current session. Match preview and PDF extraction are
available before sign-in. Dashboard reads and review saves require a valid
session. For HTTPS deployments, set `TALENTMATCH_SECURE_COOKIE=1` in the API
environment.

**Password recovery**

Sign-in allows five attempts per username in 15 minutes and 30 attempts per
client address in five minutes. A successful sign-in clears the username
limit. Password reset has a separate limit of 10 attempts per address in
five minutes.

After verifying the recruiter's identity, a trusted operator can issue a
single-use reset code from a private terminal with `DATABASE_URL` set.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.issue_recruiter_reset local-recruiter
```

Share the code privately with the recruiter. In **Recruiter sign-in**, they
choose **Forgot password?** and enter the code and a new password. The
code expires after 15 minutes, and issuing a replacement invalidates the
older code. A successful reset revokes the recruiter's existing sessions
and clears their username limit. The recruiter then signs in with the new
password. This workflow uses local operator verification and has no email
delivery.

The backend CI job runs all seven PostgreSQL authentication tests. To run
them locally, use a development database account
with permission to create a schema. The tests create and remove their own
schema and use synthetic accounts.

```sh
export TALENTMATCH_AUTH_TEST_DATABASE_URL="$(backend/.venv/bin/python database/local.py url)"
PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s backend/tests -p test_recruiter_recovery.py -v
```

**Frontend**

```sh
cd frontend
npm ci
npm run dev
```

Open [the frontend](http://127.0.0.1:5173) and check for **API online**.
Choose **Compare documents** to run the prefilled synthetic example. It yields
75% coverage. The preview maps “RESTful endpoints” to “REST APIs,” recognizes
Python and Postgres directly, and excludes “Still learning Docker” as experience
evidence. Results show source passages and label matches as direct or semantic.
Each recognized, non-excluded job skill has equal weight. A job with no such
skills receives no score. The matcher uses a curated vocabulary and explicit
relationships, so coverage depends on the phrases and context rules it knows.

**Embedding-assisted matching**

Download the pinned MiniLM model once, then select **Embedding-assisted** under
**Matching method**. The API runs inference locally and uses the contextual
matcher as the baseline. For supported broad skills that lack qualifying
evidence, it adds the best eligible resume passage if the cosine similarity
is at least 0.45. The tuned filter skips common patterns for observation,
third-party work, and adjacent tasks such as documentation or manual testing.
The preview shows the baseline score, the passage, its similarity, and the
cutoff. A review saves the selected scoring version and evidence snapshot.

```sh
PYTHONPATH=backend backend/.venv/bin/python -m app.embedding
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/compare_matchers.py
PYTHONPATH=backend backend/.venv/bin/python backend/evaluation/compare_matchers.py --split tuning
```

The default evaluation uses the held-out synthetic pairs and compares the
contextual baseline, original embedding mode, and tuned embedding mode.
A cosine value measures text similarity. Review the source passage to judge
whether it actually supports the skill.

Run the matching regression checks from the repository root:

```sh
PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s backend/tests -v
```

Use **Upload a synthetic resume PDF** to extract text into the editable resume
field. Review the extracted text before choosing **Compare documents**.
The API accepts text-based, scanned, and mixed PDFs up to 5 MiB, 10 pages, and
20,000 extracted characters. Pages with usable text use direct extraction.
For image-only pages, PDFium renders the page and RapidOCR recognizes the
text locally. The preview reports how many pages OCR read and flags pages
where it could not read resume text. Try a clearer scan or paste the text
if the output is incomplete. Password-protected PDFs must be unlocked first.
PDF extraction and match previews run without writing to PostgreSQL.

**OCR browser tests**

After setting up the backend virtual environment and running `npm ci`, run
these commands from `frontend`. The first installs the headless browser into
the frontend's local dependencies. Playwright starts Vite on port 5180 and
FastAPI on port 8010, using generated synthetic PDFs and no database connection.

```sh
PLAYWRIGHT_BROWSERS_PATH=0 npx playwright install chromium --only-shell
PLAYWRIGHT_BROWSERS_PATH=0 npm run test:e2e
```

**Application tracking tests**

Start the local PostgreSQL server and install Chromium as above. Run these
commands from the repository root to include the application API tests and
the PostgreSQL-backed Playwright case in their respective suites:

```sh
export TALENTMATCH_AUTH_TEST_DATABASE_URL="$(backend/.venv/bin/python database/local.py url)"
PYTHONPATH=backend backend/.venv/bin/python -m unittest discover -s backend/tests -v
PYTHONPATH=backend PLAYWRIGHT_BROWSERS_PATH=0 backend/.venv/bin/python backend/tests/run_application_browser_tests.py
```

The database account needs permission to create schemas. The suites use
disposable schemas and a synthetic recruiter. The API tests check concurrent
duplicate starts and conflicting updates. Playwright checks stage changes,
history, filtering, and reuse of the same application through the dashboard.

[GitHub Actions CI](.github/workflows/ci.yml) defines separate backend test,
frontend build, and Playwright OCR and application checks on Ubuntu. The
backend and browser jobs each use a PostgreSQL service. The browser job also
installs Chromium and its Linux system dependencies. CI runs on pushes,
pull requests, and manual dispatch.

After signing in, use **Choose saved candidate** or **Choose saved job** in
**Match preview** to reuse either record. The picker searches saved names and
titles. A saved job supplies its stored description. Provide the resume for
each review, even when reusing the candidate.

Compare the documents, fill in the name or title for any new records, add an
optional note, and confirm the evidence in **Recruiter review**. Select **Save
reviewed match**. The API verifies the preview and links the review to the
selected records, creating only the records you entered as new. A fresh review
of the same pair adds a separate score and explanation to the pair's history.
Raw files and full resume text have no dedicated storage. Use synthetic data
throughout local development.

Open **Recruiter dashboard** to see the **Hiring pipeline** counts for every stage.
The counts cover all tracked applications and refresh after you start tracking
an application or change its stage. Browse saved **Candidates**, **Jobs**,
**Reviewed matches**, and **Applications**. From a candidate or job, choose **View related reviews**
to filter the matches. Choose **View review** to see the saved review note,
score, source evidence, and scoring version saved at review time.

From a saved review, choose **Track application** to open the hiring record
for that candidate and job. A new application starts at **Applied**. Choose the
appropriate stage, optionally enter a **Stage change note** of up to 2,000
characters, and click **Save stage**. Recruiters can move forward or back
among Applied, Screening, Interview, Offer, Hired, and Rejected. The
**Applications** tab lets you search by part of a candidate name or job title.
Enter a term and select **Search applications**, then choose a hiring stage
to narrow the same results. Submit an empty search to clear the term while
keeping the stage filter. Open an application to see the latest 100 stage
events, including when each change happened, who made it, and any note. Apply the
latest Alembic migration before opening application tracking.

The backend serves [its health response](http://127.0.0.1:8000/health)
and [interactive API docs](http://127.0.0.1:8000/docs).
Run `npm run build` from `frontend` to produce the static frontend bundle.

## Project Objective

The objective of TalentMatch AI is to develop an intelligent recruitment system that helps recruiters identify relevant candidate skills, analyze resumes, compare candidate profiles with job requirements, and support informed recruitment decisions through human-reviewed recommendations.

## Planned Features

- AI-powered resume screening
- PDF resume parsing and text extraction
- NLP-based skill extraction
- Job description analysis
- Semantic candidate-job matching
- Cosine similarity scoring
- Candidate search and filtering
- Skill-gap identification
- Recruiter dashboard
- Application tracking system
- User authentication and authorization
- RESTful API integration
- Database management
- Explainable matching recommendations
- Responsive user interface

## Technology Stack

### Frontend
- React.js
- JavaScript
- HTML5
- CSS3
- Tailwind CSS

### Backend
- Python
- FastAPI
- REST APIs

### Artificial Intelligence and Machine Learning
- Natural Language Processing (NLP)
- Sentence Transformers
- Scikit-learn
- Cosine Similarity
- pypdf

### Database
- PostgreSQL

### Development Tools
- Git
- GitHub
- Visual Studio Code
- Postman
- Pytest

## Proposed System Architecture

Candidate Resume / Job Description
                |
                v
        React.js Frontend
                |
                v
         FastAPI Backend
                |
                v
         NLP Matching Engine
                |
                v
        PostgreSQL Database
                |
                v
        Recruitment Dashboard

## Proposed Project Structure

talentmatch-ai/
├── frontend/
├── backend/
├── ai_engine/
├── database/
├── tests/
├── docs/
├── requirements.txt
├── .gitignore
├── LICENSE
└── README.md

## Development Roadmap

- [ ] Project architecture and requirements
- [x] Frontend and backend initialization
- [x] Initial database schema and migrations
- [x] PDF resume upload and text extraction
- [x] Local OCR for image-only PDF pages
- [x] Contextual skill extraction
- [x] Explainable semantic matching baseline
- [x] Recruiter review and storage of reviewed matches
- [x] Compare embedding-assisted matching against the contextual baseline on synthetic data
- [ ] REST API development
- [x] Local recruiter sign-in and protected dashboard and review routes
- [x] Login throttling and operator-issued password recovery
- [x] Recruiter dashboard for saved candidates, jobs, and reviews
- [x] Application tracking and hiring stage history
- [ ] Testing and optimization
- [ ] Cloud deployment

## Future Enhancements

- AI-powered interview question generation
- Automated interview scheduling
- Recruitment analytics
- Multilingual resume processing
- Advanced semantic search
- Email notification system
- Role-based access control
- Bias evaluation and fairness testing

## Privacy and Responsible AI

The platform is intended to support human recruitment decisions rather than automatically reject candidates. Development and testing will use synthetic or appropriately authorized resume data, with an emphasis on privacy, transparency, and fairness.

## Author

**Aditya Dubey**

B.Tech - Computer Science and Engineering

Medi-Caps University, Indore

GitHub: https://github.com/abhiadi9425-dotcom

## License

This project is licensed under the MIT License.

