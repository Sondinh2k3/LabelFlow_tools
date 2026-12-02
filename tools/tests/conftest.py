"""Tiện ích chung cho test tools/ (pytest)."""
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent
sys.path[:0] = [str(TESTS), str(TOOLS)]


def chay(script, *args, cwd=None):
    """Chạy một script trong tools/ như người dùng (tiến trình riêng). Trả về CompletedProcess."""
    path = Path(script) if Path(script).is_absolute() else TOOLS / script
    return subprocess.run([sys.executable, str(path), *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=cwd)


@pytest.fixture
def run():
    return chay
