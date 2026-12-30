"""The historical manifest must never release an unreviewed accuracy score."""

import subprocess
import sys
from pathlib import Path


def test_archived_golden_labels_are_rejected():
    result = subprocess.run(
        [sys.executable, "scripts/evaluate_golden_set.py"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 2
    assert "Unverified labels or missing split/family. No score released." in result.stderr
    assert not result.stdout
