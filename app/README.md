# Frozen legacy references

This is not an application. There is no FastAPI entry point, router registry,
scheduler, template directory or static mount. Django runs from `config/`.

`engine/`, `models/`, `timezone.py` and `ingestion/llm_extractor.py` support
differential verification only. SQLModel is installed through the verification
requirements, never required by Django runtime.

`database.py`, `alembic/`, `security.py` and `ingestion/pdf.py` are unchanged
historical evidence for Phase 10. Do not import/execute their database, security
or download entry points. Their old framework/download imports are intentionally
not supported by runtime dependencies. Password-hash code and schema history
remain byte-for-byte unchanged.

`schemas/forms.py` and `services/email.py` are framework-independent utilities
retained for validation/reference; they are not Django request handlers.

See `docs/django-phase7.5-handoff.md` for archived unmigrated behavior.
