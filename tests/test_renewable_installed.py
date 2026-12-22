"""Exercise the installed application outside the checkout in the hosted Verify matrix."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


def test_installed_renewable_wheel_opens_offline(tmp_path):
    if os.environ.get("GITHUB_ACTIONS") != "true" and os.environ.get("ICERX_CHECK_WHEEL") != "1":
        pytest.skip("Requires a non-editable install; run with ICERX_CHECK_WHEEL=1")
    script = """
import sys
from pathlib import Path
from fastapi.testclient import TestClient
import renewable_api
assert not Path(renewable_api.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve())
assert Path(renewable_api.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), renewable_api.__file__
with TestClient(renewable_api.app) as client:
    home = client.get("/")
    assert home.status_code == 200 and "Bundled EIA reference" in home.text
    reference = client.get("/api/v1/reference/provenance")
    assert reference.status_code == 200 and reference.json()["mode"] == "bundled_eia_reference"
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(Path(__file__).resolve().parents[1] / "src")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=25,
    )
    assert result.returncode == 0, result.stderr
