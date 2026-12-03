import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_tracked_text_has_no_em_dashes():
    if not (ROOT / ".git").exists() or not (git := shutil.which("git")):
        pytest.skip("Requires a Git checkout")

    result = subprocess.run(
        [git, "grep", "-Il", "-F", chr(0x2014), "--"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode in (0, 1), result.stderr
    assert result.returncode == 1, f"Replace U+2014 in these files:\n{result.stdout}"
