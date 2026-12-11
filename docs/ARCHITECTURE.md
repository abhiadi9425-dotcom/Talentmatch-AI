# TalentMatch AI architecture

TalentMatch AI is a single-workspace recruiter application. React renders the matching and recruiter workflows, FastAPI handles extraction, scoring and authenticated operations, and PostgreSQL stores recruiter and hiring records. The [MVP requirements](MVP.md) define the supported workflows and how to accept them.

```mermaid
flowchart LR
    Browser["Recruiter browser · React"] -->|"Relative /api and /health requests"| Vite["Vite development proxy"]
    Vite --> API["FastAPI · Uvicorn"]
    API --> PDF["pypdf · PDFium · RapidOCR"]
    API --> Match["Contextual matcher · optional local MiniLM"]
    API -->|"SQLAlchemy · psycopg"| DB[("PostgreSQL")]
    Alembic -->|"Versioned migrations"| DB
    Operator["Trusted operator CLI"] -->|"Provision accounts · issue reset codes"| DB
```

## Components and request flow

| Component | Role |
| --- | --- |
| [React and Vite](../frontend/src/main.jsx) | Editable resume and job inputs, match explanation, recruiter sign-in, record pickers, reviews, and application tracking. In development, Vite on port 5173 proxies `/api` and `/health` to Uvicorn on port 8000 so browser requests use one origin. |
| [FastAPI](../backend/app/main.py) | Validates requests, orchestrates the workflows, and exposes the OpenAPI schema at `/openapi.json`. `/health` reports process liveness. `/ready` checks PostgreSQL connectivity. Alembic tracks schema state separately. |
| [PDF extraction and OCR](../backend/app/resume_pdf.py) | Extracts selectable text with pypdf. PDFium renders pages lacking usable text for local RapidOCR inference. The API preserves page order and reports unreadable pages. Mixed-content pages with a usable text layer follow the direct extraction path. |
| [Matching](../backend/app/matching.py) | The default contextual matcher compares recognized job concepts with qualified resume evidence. It uses curated aliases, directional relationships and clause rules. The optional [embedding matcher](../backend/app/embedding.py) uses pinned local MiniLM weights to compare eligible resume passages for supported broad skills. The result includes source passages and the scoring version. |
| [PostgreSQL schema](../backend/app/schema.py) and [migrations](../backend/migrations/versions) | SQLAlchemy and psycopg access persistent data. The local helper runs the project database over a private Unix socket. Apply Alembic migrations independently of API startup. |

## Data and consistency

1. **Preview.** A recruiter pastes text or edits the text extracted from a PDF, then compares it with a job description. PDF extraction and preview run without sign-in or a database. The coverage score divides recognized, non-excluded job skills with qualifying evidence by the total recognized, non-excluded job skills. A job with no qualifying requirements remains unscored.
2. **Review.** A signed-in recruiter confirms the evidence and chooses whether to reuse or create candidate and job records. The server validates the preview against a fresh calculation. One transaction saves the review, its recruiter attribution, and its JSONB score explanation. A review UUID and request fingerprint make retries safe. The app persists evidence excerpts with the review. Uploaded PDFs and full resume documents have no dedicated storage.
3. **Track.** Multiple reviews can link to the same candidate and job. A unique candidate–job constraint gives that pair one tracked application. Starting tracking creates an Applied history event. A stage change checks the expected revision under a row lock and commits the new stage and its history event together. History records the stage, timestamp, recruiter and optional note. The dashboard groups current application rows by stage for the pipeline counts.

## MVP API surface

| Workflow | Routes and behavior |
| --- | --- |
| Input and matching | `POST /api/resumes/extract` accepts a raw `application/pdf` body. `POST /api/matches/preview` accepts resume text, job description, and an optional matching method. Both work signed out. Document limits return HTTP 413 for PDF size, page count, or extracted text and HTTP 422 for invalid preview inputs or unreadable PDFs. |
| Recruiter access | `POST /api/auth/sign-in`, `GET /api/auth/session`, `POST /api/auth/sign-out`, and `POST /api/auth/reset-password` cover the browser session and recovery flows. Throttled requests return HTTP 429 with `Retry-After`. |
| Reviews and saved records | `POST /api/reviews` saves a confirmed preview. Dashboard GET routes under `/api/dashboard` list `/candidates`, `/jobs`, and `/reviews`. `GET /api/dashboard/reviews/{review_id}` returns a saved snapshot. Changing the input while reusing a review UUID returns HTTP 409. |
| Applications | `GET /api/dashboard/applications` supports `q`, `stage`, `limit`, and `offset`. `GET /api/dashboard/applications/stage-counts` summarizes the workspace. The same route group supports `POST /from-review/{review_id}`, `GET /{application_id}`, and `PATCH /{application_id}/stage`. A stale stage revision returns HTTP 409. |

Protected dashboard and review requests without a valid session return HTTP 401. Recruiter mutations require `X-TalentMatch-Request: 1`. Read the running API's `/docs` or `/openapi.json` for request and response schemas.

## Access and deployment boundary

Recruiters share access to saved records within the workspace. An operator provisions accounts and issues reset codes after verifying identity. The server uses salted scrypt password hashes and eight-hour sessions with hashed opaque tokens. The browser receives an HttpOnly, SameSite=Strict cookie. Protected writes require the app request header. PostgreSQL coordinates login throttling and revokes sessions on password reset.

The [cloud deployment configuration](DEPLOYMENT.md) puts Caddy in front of the built frontend and a loopback-only Uvicorn process on one VM. Caddy handles HTTPS and provides the observed client address. Uvicorn trusts forwarding only from its local proxy connection, and the production launcher forces secure session cookies. Public deployment and hosted verification are tracked in [PROGRESS.md](../PROGRESS.md).
