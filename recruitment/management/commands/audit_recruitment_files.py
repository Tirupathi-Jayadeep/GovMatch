"""Check private PDF references and possible orphan files without changing them."""

import json
import os
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from recruitment.models import Notification
from recruitment.validators import pdf_location


def scan_private_files(root):
    def fail(error):
        raise CommandError("Private PDF inventory could not be read completely.") from error

    files = set()
    links = 0
    if not root.is_dir():
        raise CommandError("Private PDF storage is unavailable.")
    for directory, subdirectories, names in os.walk(root, followlinks=False, onerror=fail):
        base = Path(directory)
        for name in subdirectories[:]:
            if (base / name).is_symlink() or (base / name).is_junction():
                links += 1
                subdirectories.remove(name)
        for name in names:
            path = base / name
            if path.is_symlink():
                links += 1
            elif path.suffix.lower() == ".pdf" and path.is_file():
                files.add(path)
    return files, links


class Command(BaseCommand):
    help = "Report missing, invalid and unreferenced private PDFs. No files are modified."

    def handle(self, *args, **options):
        root = Path(settings.RECRUITMENT_PDF_ROOT).resolve()
        files, links = scan_private_files(root)
        references = set()
        missing_ids, invalid_ids = [], []
        rows = Notification.objects.exclude(pdf_path__isnull=True).exclude(pdf_path="")
        for notice_id, name in rows.order_by("pk").values_list("pk", "pdf_path").iterator():
            try:
                path = pdf_location(name)
            except (OSError, ValidationError, ValueError, RuntimeError):
                invalid_ids.append(notice_id)
                continue
            references.add(path)
            if path not in files:
                missing_ids.append(notice_id)
        self.stdout.write(json.dumps({
            "pdf_files": len(files),
            "referenced_pdf_files": len(files & references),
            "unreferenced_pdf_files": len(files - references),
            "missing_notification_ids": missing_ids,
            "invalid_notification_ids": invalid_ids,
            "skipped_links": links,
        }, sort_keys=True))
