# Contributing to GovMatch

Work on Django applications (`accounts/`, `recruitment/`, `eligibility/`,
`notifications/`) and `config/`. Use the active `django-migration` development
branch or an isolated feature branch; do not rewrite history or modify `main`
for migration work. Follow the setup and CI-equivalent commands in README.md.

Missing or unverified evidence must never produce an eligible verdict. Preserve
candidate ownership isolation, CSRF protection, official-domain/PDF restrictions
and IST date semantics. Add meaningful regression coverage for changed behavior.
Do not change eligibility rules or golden labels as a side effect of migration.

Schema changes use Django migrations. Run system checks, migration drift checks,
PostgreSQL migrations and the complete Django suite, then reference pytest and
parity tools. Report failures and skips explicitly. Run Ruff over maintained code
and inspect the source release ZIP. Update current operations documentation and
phase reports when behavior changes; keep historical ADRs/audits as evidence.

`app/` and `docs/legacy-reference/` are frozen reference material. Do not revive
FastAPI, install a web-process scheduler, invoke legacy table creation or change
`govmatch.db`, original PDFs or golden data. Preserve reference implementations
and run checksum verification when performing cleanup. Follow
`docs/django-phase7.5-handoff.md` before retiring further legacy behavior.

Never commit `.env`, credentials, private PDFs, database copies or log files.
The inspected source ZIP intentionally excludes them. PostgreSQL test credentials
in CI are confined to the disposable service and are not production credentials.

Use `python scripts/verify_postgres.py` for PostgreSQL regressions. The default
Django runner drops its test database; it is prohibited for Phase 9 verification.
The preserving runner allocates a fresh database and uses DELETE-only fixture
cleanup. Verification databases are intentionally retained for operator review.
See `docs/django-phase9-operations.md` for deployment and outbox recovery.
