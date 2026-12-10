# TalentMatch AI contributor instructions

Use the existing TalentMatch AI checkout. The primary development conversation is the one attached to this workspace. At the start of a session, read this file, [PROGRESS.md](PROGRESS.md), and [README.md](README.md), then check Git status before editing.

## Working agreement

- Execute authorized development and verification in the workspace. Ask the owner when a decision materially changes scope, requires access only they can grant, or would be irreversible.
- Preserve existing work. Push to GitHub only after the owner explicitly approves. Complete any required browser authentication through the owner.
- Keep credentials and personal candidate data out of the repository, logs, and test fixtures. Use synthetic data by default.
- Verify changes through the affected entry points. Record what passed and what remains unverified.
- Update PROGRESS.md after each meaningful change with completed work, decisions and their rationale, verification, and pending tasks. Keep stable instructions here and project status there.

## Product and engineering

- TalentMatch AI helps recruiters review candidate-job matches. Keep hiring decisions with humans and make match scores traceable to relevant evidence.
- The roadmap calls for a React frontend, a Python FastAPI backend, PostgreSQL, and an NLP matching engine. Record implementation decisions in PROGRESS.md as they are made.
- Own the project end to end across architecture, implementation, testing, debugging, security, documentation, and deployment. Keep setup and deployment instructions current as those workflows are implemented.
- When a milestone introduces an important technical concept, explain how it works in this project, the trade-off behind the implementation, and how to discuss it in the Elip internship interview.
