# Scheduled recruitment monitoring on Linux

Use a dedicated unprivileged account on an always-on Linux host. Cron on a sleeping laptop can miss jobs. This schedule uses Django management commands. The Windows development runner retains its local-only safeguards.

1. Deploy the source and virtual environment under `/srv/govmatch`. Set the cron daemon's time zone to Asia/Kolkata or convert the schedule. Install `flock` from util-linux. Configure one scheduler per database.
2. Set `ENVIRONMENT=production`, `DJANGO_DEBUG=false`, production database credentials, hostnames, HTTPS settings and authenticated SMTP in the deployment environment. Django also loads the project's private `.env` file. Restrict it to the service account. Set `SMTP_FROM_EMAIL`, select exactly one of TLS and SSL and set `REVIEW_DIGEST_RECIPIENTS` to a comma-separated list of active, verified staff addresses.
3. Run the checks below before scheduling. The dry run contacts official sites. The digest prints aggregate counts without sending mail. The migration adds incremental matching state and retry fields.

~~~sh
cd /srv/govmatch
umask 077
mkdir -p logs
.venv/bin/python manage.py check --deploy
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py run_ingestion --dry-run
.venv/bin/python manage.py staff_digest
.venv/bin/python manage.py operations_status
~~~

4. Review the pending mail queue and preferences before enabling delivery. Merge the [three example jobs](../scripts/govmatch.crontab.example) into the service account's existing crontab using `crontab -e`. Both `--send-email` flags authorize real delivery. Omit them during commissioning. Check `crontab -l`, restrict and rotate logs, and alert on missing receipts, command failures or lock contention. Cron alone provides no catch-up after downtime.

Source discovery runs every six hours. Candidate processing runs hourly at minute 30. The first complete sweep each IST day checks all pairs. Subsequent sweeps process changed profile or post signatures, including deadline expiry. Pair errors leave the checkpoint unchanged. Use `manage.py process_alerts` for an explicit full reconciliation. Its default leaves mail queued.

After explicit temporary SMTP refusals, delivery can retry after one hour and then four hours. The next eligible sweep checks preferences and source versions again. Permanent or ambiguous failures require operator review. Previous failures remain visible in the daily 09:15 summary and operations status. Inspect stalled claims before any manual resend. The daily digest reports pending notices, source problems, failures in the last 24 hours and mail backlogs without candidate details.

## Optional local OCR

Install `requirements-extraction.txt` in the ingestion worker's virtual environment alongside the runtime dependencies. Set `INGESTION_OCR=true` and `GOVMATCH_OCR_FONT` to an accessible local font file. Test the OCR models offline before enabling scheduling. The default is off. Unknown core documents get up to five blank-page OCR attempts, each in a separate process with a 75-second timeout. Image text cannot replace the original PDF or establish a verified citation. Check scans manually when the native text is absent, the OCR budget is exceeded or a table has merged cells.
