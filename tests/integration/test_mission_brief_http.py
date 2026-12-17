"""Synthetic stock + latency; real interruption, loopback HTTP, Core, tools and SQLite."""

import json
import os
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from threading import Barrier, Event

import pytest
from test_adaptive_group_dialogue import FOLLOW, _choose, _observe_reads
from test_group_review_http_receipt import _http, _join, review
from test_group_review_return_http import BODY, _return_page
from test_local_dialogue_tools_web import NativeMixedPeer
from test_local_web_http import pair, request
from test_local_web_http import running as running
from test_web_group_chat_flow import replies, roster

from apps.jarvis_api.analysis_service import AnalysisService
from apps.jarvis_api.conversation_workspace import ConversationWorkspace
from apps.jarvis_api.group_chat_projection import public_reply_text
from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile
from apps.jarvis_console.mission_brief import Metric, mission_reports

QUESTION = "Meu lote é Aurora. Qual o volume e a maior espera? Só prepare um rascunho."
ITEMS = ("first", "second")
DATA = {"volume": {"first": 0, "second": 17}, "latency": {"first": 43, "second": 91}}


@contextmanager
def _prepare(root, *, crash=False):
    metric = Metric(ITEMS, frozenset(ITEMS))
    barrier = Barrier(2, action=lambda: os._exit(73), timeout=10)
    calls = []

    def read(name, item):
        calls.append((name, item))
        return DATA[name][item]

    def committed(name, item):
        if item == "first":
            barrier.wait()  # Both independent confirmations must already be durable.

    with mission_reports(
        root / "mission.db", approved=True, project="alpha", task="dispatch", snapshot="v1",
        volume=metric, latency=metric, read=read, now=1 if crash else 2,
        cancelled=Event(), after_commit=committed if crash else None,
    ) as (brief, reports):
        assert not crash
        assert sorted(calls) == [("latency", "second"), ("volume", "second")]
        assert brief["status"] == "complete" and brief["attempts"] == 4
        yield reports


class ReviewerPeer(NativeMixedPeer):
    """Scripted model only. No fixture answers embedded in the response."""

    def infer(self, value, *, cancellation=None):
        result = super().infer(value, cancellation=cancellation)
        payload = self.payloads[-1]
        context = payload["agent_context"]["peer_context"]
        if context:
            previous, = json.loads(context)
            proposal = json.loads(result.text)
            assert proposal["kind"] == "reply"
            proposal["reply"] = "Rascunho: " + previous["content"]
            return replace(result, text=json.dumps(proposal))
        return result


@contextmanager
def _room(ctx, root, reports, maximum):
    peer = ReviewerPeer(after=_choose)
    profile = NativeConversationProfile(
        authorized=True, model=MODEL, executable=root / "unopened.exe",
        profile_dir=root / "unopened-account", runtime_parent=root / "native-runtimes",
        model_catalog=root / "unopened.json", account_binding_sha256="a" * 64,
        reports=reports, interaction_scope="dialogue_tools", timeout_seconds=15,
        max_application_turns=maximum, include_canonical_history=True, include_lexical_history=True,
        acknowledge_upstream_egress=True, acknowledge_native_internal_requests=True,
        port_factory=lambda: peer,
    )
    workspace = ConversationWorkspace(root / "workspace", authorized=True)
    service = AnalysisService(
        workspace.runtime_dir, conversation_workspace=workspace, conversation_profile=profile,
        enable_agent_profiles=True, adaptive_dialogue=True,
        adaptive_agents=True, adaptive_groups=True,
    )
    ctx["server"].analysis_service = service
    try:
        yield service, profile, peer
    finally:
        service.close()


def test_interrupted_mission_reopens_with_evidence_review_and_scoped_memory(
    tmp_path, running, monkeypatch,
):
    repo = Path(__file__).resolve().parents[2]
    dependencies = Path(pytest.__file__).resolve().parents[1]
    child = subprocess.run(
        [sys.executable, "-B", "-c",
         "import conftest, test_mission_brief_http as m\n"
         "with m._prepare(m.Path(m.sys.argv[1]), crash=True): pass",
         str(tmp_path)],
        cwd=repo, capture_output=True, text=True, timeout=45, check=False,
        env={**os.environ, "PYTHONPATH": os.pathsep.join(map(str, (
            repo / "tests/integration", repo, dependencies,
        )))},
    )
    assert child.returncode == 73, child.stderr[-600:]
    with _prepare(tmp_path) as reports:
        _exercise_room(tmp_path, running, reports, _observe_reads(monkeypatch))
    assert not any(path.exists() for path in reports.values())


def _exercise_room(tmp_path, ctx, reports, reads):

    def submit(body):
        ticket = _http(ctx, "POST", post, body, 202)
        _join(service)
        receipt = _http(ctx, "GET", "/api/group-runs/" + ticket["run_id"])
        assert receipt["status"] == "completed", receipt
        return receipt

    with _room(ctx, tmp_path, reports, 3) as (service, profile, peer):
        pair(ctx)
        owner = ctx["auth"].authenticate(ctx["cookie"].split("=", 1)[1])
        author, reviewer, group = roster(service, owner)
        targets = [author["agent_id"]]
        path = "/api/groups/" + group["group_id"]
        chat, post = path + "/chat", path + "/messages"
        body = dict(content=QUESTION, recipient_ids=targets, consent=True, parent_message_id=None,
                    delegation_consent=False, send_key="4" * 32, coverage="all_authorized")
        receipt = submit(body)
        original, = replies(_return_page(ctx, chat))
        quoted = [json.loads(line.removeprefix("Observed quote: "))
                  for line in original["projection"]["result"]["response_text"].splitlines()
                  if line.startswith("Observed quote: ")]
        assert sorted(quoted) == ["Maior espera observada: 91 ms em 2 itens.",
                                  "Volume confirmado: 17 unidades em 2 itens."]
        assert sorted(reads) == ["latency", "volume"]
        assert profile.application_turns_reserved == len(peer.payloads) == 3

    with _room(ctx, tmp_path, reports, 2) as (service, profile, peer):
        assert _http(ctx, "POST", post, body, 202) == receipt
        assert not peer.payloads
        handoff = review(reviewer["agent_id"], original["message_id"])
        assert request(ctx, "POST", post, handoff | {"delegation_consent": False})[0] == 400
        assert not peer.payloads
        submit(handoff)
        _, opinion = replies(_return_page(ctx, chat))
        finish = BODY | {"recipient_ids": targets, "parent_message_id": opinion["message_id"]}
        final_receipt = submit(finish)
        page = _return_page(ctx, chat)
        _, reviewed, final = replies(page)
        assert final["handoff_closed"] and final["parent_message_id"] == reviewed["message_id"]
        assert reviewed["parent_message_id"] == original["message_id"]
        text = public_reply_text(final["projection"]["result"])
        assert all(quote in text for quote in quoted)
        assert len(peer.payloads) == profile.application_turns_reserved == 2
        for payload in peer.payloads:
            assert payload["tools"] == [] and payload["conversation_recall"]["records"] == []
            assert payload["agent_context"]["authority"] == "none"
            assert "Aurora" not in payload["agent_context"]["peer_context"]

    with _room(ctx, tmp_path, reports, 2) as (service, profile, peer):
        assert _return_page(ctx, chat) == page
        assert _http(ctx, "POST", post, finish, 202) == final_receipt
        assert not peer.payloads
        follow = dict(content=FOLLOW, recipient_ids=targets, consent=True,
                      parent_message_id=None, delegation_consent=False)
        submit(follow)
        answer = replies(_return_page(ctx, chat))[-1]["projection"]["result"]
        assert QUESTION in public_reply_text(answer, adaptive=True)
        groups = service.agent_group_create(owner, title="Controle",
                                            agent_ids=group["agent_ids"])["groups"]
        other, = [row for row in groups if row["group_id"] != group["group_id"]]
        post = "/api/groups/" + other["group_id"] + "/messages"
        submit(follow)
        assert peer.payloads[-1]["conversation_recall"]["records"] == []
        assert "Aurora" not in json.dumps(peer.payloads[-1])
        assert profile.application_turns_reserved == len(peer.payloads) == 2
        assert sorted(reads) == ["latency", "volume"]
