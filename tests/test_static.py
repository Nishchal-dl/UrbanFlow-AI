import shutil
import subprocess
from pathlib import Path

import pytest

from tests.test_api import client  # noqa: F401  (fixture with fixed now())

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_served(client):  # noqa: F811
    html = client.get("/").text
    assert "chart.js@4.4.1" in html and "logic.js" in html
    for el in ['id="zone"', 'id="baseline"', 'id="slider"', 'id="trust"', 'id="hotspots"', 'id="status"']:
        assert el in html
    assert client.get("/logic.js").status_code == 200
    assert client.get("/app.js").status_code == 200


def test_page_states_baseline_gap_and_uses_stylesheet(client):  # noqa: F811
    html = client.get("/").text
    assert "<style" not in html and 'href="styles.css"' in html
    assert client.get("/styles.css").status_code == 200
    assert 'id="baseline-note"' in html and "in-sample" in html


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_js_logic():
    r = subprocess.run(["node", "--test", str(ROOT / "tests" / "js" / "logic.test.mjs")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
