"""Release locks for the hosted entry point and instant synthetic example."""

import json
from pathlib import Path
import subprocess
import sys
import tomllib

from meridian.review_web import run

ROOT = Path(__file__).resolve().parents[1]


def test_opening_matches_live_engine():
    actual = run("example", {})
    saved = json.loads((ROOT / "src/opening.json").read_text(encoding="utf8"))
    for result in [actual, saved]:
        result["diagnostics"].pop("elapsed_seconds")
    assert actual == saved


def test_runtime_locked():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    deps = project["project"]["dependencies"]
    assert set(deps) <= set((ROOT / "requirements.lock").read_text().splitlines())
    assert {"duckdb", "numpy", "scipy", "scikit-learn", "pandas", "fastapi"} <= {
        row.split("==")[0] for row in deps
    }


def test_public_boundary():
    # A fresh interpreter prevents public settings affecting workstation tests.
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
from api.index import app
from fastapi.testclient import TestClient
with TestClient(app) as c:
    assert c.get('/api/review/templates').json()['readonly']
    for path in ('/api/import','/api/review/preview','/api/review/calculate','/api/review/export'):
        assert c.post(path,json={}).status_code==403
    for path in ('/docs','/openapi.json','/meridian/api.py','/'):
        assert c.get(path).status_code==404
    for data in ({'budget':-1},{'service':2},{'budget':'1000'},{'delay':11}):
        assert c.post('/api/plan', json=data).status_code==422
    assert c.post('/api/plan', json={'a':'x'*1024}).status_code==413
    assert c.post('/api/plan', content='{}').status_code==415
    assert c.post('/api/plan',json={},headers={'sec-fetch-site':'cross-site'}).status_code==403
    res=c.post('/api/review/example',json={'budget':'240.00'})
    assert res.headers['cache-control']=='no-store'
    assert res.json()['cases']['optimizer']['contribution']==44288
""",
        ],
        check=True,
        cwd=ROOT,
        timeout=90,
    )
