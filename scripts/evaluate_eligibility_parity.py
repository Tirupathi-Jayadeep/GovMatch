"""Compare original and Django rules without opening any database or changing labels."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from eligibility.parity import run_parity  # noqa: E402

if __name__ == "__main__":
    report = run_parity()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    raise SystemExit(not report["matches_v2_baseline"])
