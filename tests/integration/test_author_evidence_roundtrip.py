"""One explicitly authorized evidence return; no second read, no shared history."""

import hashlib
import json

import test_mission_brief_http as mission
from test_local_web_http import pair, request
from test_local_web_http import running as running


def test_original_evidence_return_survives_restart_without_reopening_sources(
    tmp_path, running, monkeypatch,
):
    reports = {}
    facts = {"latency": "Pico de 72 ms.", "volume": "Total de 35 itens."}
    for key, line in facts.items():
        reports[key] = tmp_path / (key + ".txt")
        reports[key].write_text(line, encoding="utf-8")
    reads = mission._observe_reads(monkeypatch)

    def submit(body):
        receipt = mission._http(running, "POST", post, body, 202)
        mission._join(service)
        result = mission._http(running, "GET", "/api/group-runs/" + receipt["run_id"])
        assert result["status"] == "completed"
        return result

    with mission._room(running, tmp_path, reports, 4) as (service, profile, peer):
        pair(running)
        owner = running["auth"].authenticate(running["cookie"].split("=", 1)[1])
        author, reviewer, group = mission.roster(service, owner)
        targets = [author["agent_id"]]
        path = "/api/groups/" + group["group_id"]
        chat, post = path + "/chat", path + "/messages"
        submit(dict(content=mission.QUESTION, recipient_ids=targets, consent=True,
                    parent_message_id=None, delegation_consent=False,
                    send_key="3" * 32, coverage="all_authorized"))
        original, = mission.replies(mission._return_page(running, chat))
        proposal = mission.review(reviewer["agent_id"], original["message_id"])
        invalid_review = proposal | {"author_evidence_consent": True}
        assert request(running, "POST", post, invalid_review)[0] == 400
        submit(proposal)
        assert len(peer.payloads) == profile.application_turns_reserved == 4
        _, review = mission.replies(mission._return_page(running, chat))
        context = peer.payloads[-1]["agent_context"]["peer_context"]
        assert "author_citations" not in context and "Aurora" not in context

    # A return must use the original canonical readback, never today's file contents.
    for path in reports.values():
        path.write_text("Não é a fonte original: 999.", encoding="utf-8")
    body = mission.BODY | {"parent_message_id": review["message_id"],
                           "recipient_ids": targets, "author_evidence_consent": True}
    with mission._room(running, tmp_path, reports, 1) as (service, profile, peer):
        for invalid in [False, 1, None, "true", {}, []]:
            assert request(running, "POST", post, body | {
                "author_evidence_consent": invalid,
            })[0] == 400
        for change in [{"consent": False}, {"delegation_consent": False},
                       {"author_citations": []}, {"return_review": False}]:
            assert request(running, "POST", post, body | change)[0] == 400
        assert not peer.payloads
        result = submit(body)
        domain = "jarvis-review-return-evidence-v1:" + body["review_key"]
        assert result["run_id"] == "group-run-" + hashlib.sha256(domain.encode()).hexdigest()[:32]
        payload, = peer.payloads
        assert payload["tools"] == [] and payload["conversation_recall"]["records"] == []
        agent = payload["agent_context"]
        assert agent["authority"] == "none"
        assert "Aurora" not in agent["peer_context"] and "999" not in agent["peer_context"]
        packet, = json.loads(agent["peer_context"])
        citations = packet["author_citations"]
        assert len(citations) == 2
        assert {c["resource_id"]: c["quote"] for c in citations} == facts
        assert packet["speaker_agent_id"] == reviewer["agent_id"]
        assert packet["author_analysis"] == mission.public_reply_text(
            original["projection"]["result"], adaptive=True,
        )
        assert packet["content"] == mission.public_reply_text(review["projection"]["result"])
        assert profile.application_turns_reserved == 1

    with mission._room(running, tmp_path, reports, 1) as (service, profile, peer):
        page = mission._return_page(running, chat)
        assert mission.replies(page)[-1]["handoff_closed"] is True
        assert mission._http(running, "POST", post, body, 202) == result
        legacy = {k: v for k, v in body.items() if k != "author_evidence_consent"}
        assert request(running, "POST", post, legacy)[0] == 403
        assert not peer.payloads and profile.application_turns_reserved == 0
        assert sorted(reads) == ["latency", "volume"]
