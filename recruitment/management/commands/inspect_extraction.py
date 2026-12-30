"""Run shadow extraction on validated local notifications. No database writes."""
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from recruitment.ingestion.hybrid import analyze
from recruitment.validators import MAX_PDF_BYTES


class Command(BaseCommand):
    help = "Inspect local shadow drafts without publication or persistent changes."

    def add_arguments(self, parser):
        parser.add_argument("files", type=Path, nargs="+")
        parser.add_argument("--amendment", type=Path, help="Check a verified registration extension")
        parser.add_argument("--ocr", action="store_true")
        parser.add_argument("--full", action="store_true")
        parser.add_argument("--engine", choices=["native", "pdfplumber"], default="native")
        parser.add_argument("--pages", type=int, nargs="+", help="Inspect tables on these pages only")

    def handle(self, *args, **options):
        amendment = options["amendment"]
        if amendment and (len(options["files"]) != 1 or not amendment.is_file()
                          or amendment.stat().st_size > MAX_PDF_BYTES):
            raise CommandError("Supply one original and one bounded amendment PDF")
        reader = None
        if options["ocr"]:
            from recruitment.ingestion.ocr import recognize

            reader = recognize
        for path in options["files"]:
            if not path.is_file() or path.stat().st_size > MAX_PDF_BYTES:
                raise CommandError("Expected a local PDF within the size limit")
            content = path.read_bytes()
            result = analyze(content, ocr=reader, table_pages=options["pages"],
                             engine=options["engine"])
            if not options["full"]:
                draft = result["draft"] or {}
                result = dict(sha256=result["sha256"], pages=result["pages"], kind=result["kind"],
                              edition=draft.get("edition"), roles=len(draft.get("posts", [])),
                              boards=len(draft.get("boards", {})), vacancies=draft.get("total"),
                              evidence=len(result["evidence"]), ocr_pages=list(result["ocr"]),
                              grids=sum(map(len, result["tables"].values())), issues=result["issues"])
            if amendment:
                from recruitment.ingestion.amendments import deadline_patch

                result["patch"] = deadline_patch(content, amendment.read_bytes())
            self.stdout.write(json.dumps(result, default=str))
