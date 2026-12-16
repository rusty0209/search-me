"""The Pages frontend must never send API calls to its own (static) origin."""
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).with_name("frontend_api_client_check.js")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_unconfigured_site_makes_no_request_and_configured_site_uses_absolute_url():
    out = subprocess.run(["node", str(SCRIPT)], capture_output=True, text=True, timeout=30, check=True).stdout
    lines = out.strip().splitlines()
    assert "not_configured | fetch calls: []" in lines[0]
    assert '["POST","https://api.example.com/api/ask"]' in lines[1]
    assert "not_configured | fetch calls: []" in lines[2]
