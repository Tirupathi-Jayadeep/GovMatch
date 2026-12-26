# GovMatch Configuration Reference

This document provides a comprehensive reference for all environment variables, runtime flags, and security configuration options in GovMatch.

---

## 1. Overview & Precedence

GovMatch loads configuration using `pydantic-settings` / `python-dotenv` from the root `.env` file, falling back to OS environment variables.

Configuration hierarchy (highest precedence first):
1. Shell environment variables (e.g. system environment or Docker runtime environment)
2. `.env` file in the repository root
3. Default values defined in application settings

> [!CAUTION]
> Never commit `.env` or production credentials to source control. Use `.env.example` as a template.

---

## 2. Environment Variables Reference

| Variable | Type | Default | Required? | Security Sensitivity | Description |
|:---|:---:|:---:|:---:|:---:|:---|
| `SESSION_SECRET` | String | *None* | **Required in Production** | **High** | Secret key used to sign and verify HMAC session cookies. Must be at least 32 characters in production. Application startup fails if unset in `ENVIRONMENT=production`. |
| `ENVIRONMENT` | String | `development` | Optional | Low | Runtime mode (`development`, `staging`, `production`, `test`). In production, strict cookie security and mandatory secrets are enforced. |
| `DATABASE_URL` | String | `sqlite:///./govmatch.db` | Optional | Medium | Database connection string. Supports SQLite for local dev/testing (`sqlite:///./govmatch.db`) and PostgreSQL for production (`postgresql+psycopg2://user:pass@host/db`). |
| `COOKIE_SECURE` | Boolean | `false` | Optional | High | Enforces HTTPS-only cookies (`Secure` flag). Defaults to `true` when `ENVIRONMENT=production`. |
| `COOKIE_SAMESITE` | String | `lax` | Optional | Medium | Cookie CSRF policy (`lax`, `strict`, `none`). Defaults to `lax`. |
| `SESSION_MAX_AGE_SECONDS` | Integer | `28800` (8 hrs) | Optional | Low | Lifetime of user session before requiring re-authentication. |
| `EMAIL_PROVIDER` | String | `console` | Optional | Low | Active email provider (`console`, `mock`, `smtp`). |
| `SMTP_HOST` | String | `localhost` | If SMTP enabled | Low | Hostname of SMTP mail server. |
| `SMTP_PORT` | Integer | `587` | If SMTP enabled | Low | Port for SMTP mail submission (typically 587 for STARTTLS or 465 for SSL). |
| `SMTP_USER` | String | *None* | If SMTP enabled | Medium | Username for SMTP authentication. |
| `SMTP_PASSWORD` | String | *None* | If SMTP enabled | **High** | Password or app-specific credential for SMTP server. |
| `SMTP_FROM` | String | `noreply@govmatch.gov.in`| If SMTP enabled | Low | Envelope sender address for outgoing password resets and notifications. |
| `GOOGLE_CLIENT_ID` | String | *None* | If OAuth enabled | Medium | Google Cloud OAuth 2.0 Web Client ID. |
| `GOOGLE_CLIENT_SECRET` | String | *None* | If OAuth enabled | **High** | Google Cloud OAuth 2.0 Client Secret. |
| `GOOGLE_REDIRECT_URI` | String | `http://localhost:8000/auth/google/callback` | If OAuth enabled | Low | Authorized redirect URI configured in Google Developer Console. |
| `SCRAPER_USER_AGENT` | String | `GovMatch-Bot/0.2 (+https://govmatch.gov.in)` | Optional | Low | User-Agent string sent during automated circular scraping. |
| `SCRAPER_TIMEOUT_SECONDS` | Integer | `30` | Optional | Low | Maximum network timeout for scraping and PDF downloads. |

---

## 3. Secret Generation & Rotation

To generate a secure 64-character hex secret for `SESSION_SECRET`:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

### Rotation Procedure:
1. Generate a new secret token.
2. Update the secret store / environment variable in your production deployment.
3. Restart application workers. Active client cookies signed with the old secret will fail HMAC verification and gracefully redirect candidates to `/auth/login`.

