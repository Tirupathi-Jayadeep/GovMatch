# GovMatch Operations Runbook

This runbook provides administrative procedures for deploying, maintaining, backing up, and troubleshooting GovMatch.

---

## 1. Production Deployment

### Prerequisites
- Python 3.11+
- Production web server (Uvicorn behind Nginx reverse proxy)
- Configured `.env` file with `ENVIRONMENT=production` and strong `SESSION_SECRET`

### Deployment Steps:
```bash
# 1. Pull latest code
git pull origin main

# 2. Activate virtual environment
source .venv/bin/activate

# 3. Install production dependencies
pip install -e "."

# 4. Run database migrations
alembic upgrade head

# 5. Start systemd service or uvicorn
systemctl restart govmatch
```

---

## 2. Admin User Creation & Role Promotion

To create an administrator or promote an existing registered account:

```powershell
# Using Python one-liner CLI:
python -c "
from sqlmodel import Session, select, create_engine
from app.models.user import User
from app.database import engine

with Session(engine) as session:
    user = session.exec(select(User).where(User.email == 'admin@govmatch.gov.in')).first()
    if user:
        user.role = 'admin'
        user.is_verified = True
        session.add(user)
        session.commit()
        print(f'User {user.email} promoted to admin.')
    else:
        print('User not found. Register the account first, then run promotion.')
"
```

---

## 3. Database Backup & Restore

### SQLite Backup (Zero Downtime via SQLite Online Backup API)
```powershell
python -c "
import sqlite3, shutil, datetime
now = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
src = sqlite3.connect('govmatch.db')
dst = sqlite3.connect(f'backups/govmatch_backup_{now}.db')
with dst:
    src.backup(dst)
dst.close()
src.close()
print(f'Backup created: backups/govmatch_backup_{now}.db')
"
```

### Restore Procedure:
1. Stop GovMatch service (`systemctl stop govmatch`).
2. Copy backup file over `govmatch.db`.
3. Start GovMatch service (`systemctl start govmatch`).

---

## 4. Triggering Manual Ingestion

Admins can trigger ingestion either via the web UI at `/admin/settings` or from the terminal:

```powershell
python -c "
import asyncio
from app.ingestion.runner import run_ingestion_pipeline
stats = asyncio.run(run_ingestion_pipeline())
print('Ingestion stats:', stats)
"
```

---

## 5. Troubleshooting & Ingestion Failures

- **Scraper Returns 0 Notices**: Verify whether the target government portal changed layout or URL schemes. Inspect portal in a browser to confirm if CAPTCHA or blocking was enabled.
- **Corrupt PDF / Download Error**: Inspect logs in `app/ingestion/runner.py`. Corrupt downloads are rolled back per notification and do not break the overall batch run. Flagged posts will appear in `/admin/review`.

