"""A paired operator can inspect and stop; no grant, URL or dispatch via HTTP."""
import json

import pytest
from test_browser_missions import setup as setup
from test_local_web_http import pair, request
from test_local_web_http import running as running

from apps.jarvis_api.analysis_service import AnalysisService

PATH = "/api/browser-missions"


@pytest.fixture(autouse=True)
def live_service(running, tmp_path):
    service = AnalysisService(tmp_path / "pulse")
    running["server"].analysis_service = service
    try:
        yield
    finally:
        service.close()


def test_browser_activity_disabled_by_default(running):
    html = request(running, "GET", "/", client=False)
    assert html[0] == 200 and b'id="live-browser-missions" hidden' in html[2]
    script = request(running, "GET", "/live-browser-missions.mjs", client=False)
    assert script[0] == 200 and b"export function createBrowserMissionsPanel" in script[2]
    pair(running)
    code, _, data = request(running, "GET", "/api/capabilities")
    assert code == 200 and "browser_missions" not in json.loads(data)
    assert request(running, "GET", PATH)[0] == 409


def test_paired_pulse_reads_verified_receipts_and_cancels_without_authorizing(setup, running):
    team, route, enqueue, calls, reopen = setup
    done, missing, pending = enqueue(), enqueue("P-303"), enqueue("P-202")
    completed = team.run(done)
    partial = team.run(missing)
    running["server"].browser_panel = reopen().panel
    assert request(running, "GET", PATH)[0] == 401
    _, session = pair(running)
    assert json.loads(request(running, "GET", "/api/capabilities")[2])["browser_missions"]
    code, _, data = request(running, "GET", PATH)
    assert code == 200 and route["group_id"].encode() not in data
    payload = json.loads(data)
    assert payload["session_ref"] == session["session_ref"]
    rows = {row["mission_id"]: row for row in payload["missions"]}
    assert rows[done]["receipt"] == completed["receipt"]
    assert rows[done]["artifact"] == "P-101 | Separado | 17 unidades"
    assert rows[missing]["receipt"] == partial["receipt"]
    assert rows[missing]["gap"] == "order_not_found" and rows[missing]["artifact"] is None
    cancel = f"{PATH}/{pending}/cancel"
    assert request(running, "POST", cancel, {}, headers={"X-Jarvis-CSRF": "bad"})[0] in (401, 403)
    assert request(running, "POST", cancel, {"authorize": True})[0] == 400
    assert request(running, "POST", PATH + "/" + pending + "/run", {})[0] == 400
    assert team.status(pending)["status"] == "queued"
    code, _, data = request(running, "POST", cancel, {})
    assert code == 200
    assert any(row["mission_id"] == pending and row["status"] == "cancelled"
               for row in json.loads(data)["missions"])
    restored = reopen()
    assert restored.run(pending)["dispatches"] == 0 and len(calls) == 2
    assert restored.status(pending)["status"] == "cancelled"
    assert restored.status(done)["receipt"] == completed["receipt"]
