"""One isolated delivery rehearsal. Intended for a local, one-time scheduled task."""
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import os
from pathlib import Path
import sys


def main():
    root = Path(__file__).resolve().parent.parent
    os.chdir(root)
    sys.path.insert(0, str(root))
    from dotenv import load_dotenv

    load_dotenv(root / ".env")
    from django.conf import settings
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    if settings.ENVIRONMENT != "development" or not settings.DB_IS_LOCAL:
        raise RuntimeError("Local development only")
    log = root / "logs" / "delivery-rehearsal.log"
    log.parent.mkdir(exist_ok=True)
    with log.open("a", encoding="utf-8") as stream, redirect_stdout(stream), redirect_stderr(stream):
        print(datetime.now(timezone.utc).isoformat(), "Starting isolated delivery checks", flush=True)
        from scripts.verify_postgres import main as verify

        os.environ["GOVMATCH_MEASURE_DELIVERY"] = "1"
        sys.argv = [__file__, "notifications.test_counsel_delivery",
                    "notifications.test_candidate_cycle", "notifications.test_delivery_journey",
                    "notifications.test_preparation"]
        verify()
        print(datetime.now(timezone.utc).isoformat(), "Completed isolated delivery checks")


if __name__ == "__main__":
    main()
