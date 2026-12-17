"""Recover only a never-started suffix of one explicit, sequential room send."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from datetime import UTC, datetime

from apps.jarvis_api.group_chat_service import _GROUP, _RUN, _id, _refuse, _Run

_LIMIT = 12
_SECONDS = 110
_STAGED_WINDOW = 24 * 60 * 60


def _utcnow():
    return datetime.now(UTC)


def batch_deadline(row):
    anchor = time.monotonic()
    start = datetime.fromisoformat(row["created_at"])
    latest = datetime.fromisoformat(row["updated_at"])
    now = _utcnow()
    elapsed = (now - start).total_seconds()
    window = _STAGED_WINDOW if row.get("staged") is True else _SECONDS
    if not start <= latest <= now or not 0 <= elapsed < window:
        _refuse("group_chat_timed_out")
    return anchor + min(_SECONDS, window - elapsed)


def _encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("ascii")


def _available(profile):
    state, balance = profile.agent_availability()
    if state != "configured" or type(balance) is not int or balance < 1:
        _refuse("group_profile_unavailable")
    return min(balance, _LIMIT)


def allowances(selected):
    # A repeated route shares a single allowance, even across a restart.
    return [_available(profile) for profile in selected]


def plan_digest(room, run_id, group_id, message_id, query, peer, agents, selected, mixed, funds,
                *, staged=False):
    routes = []
    for agent, profile in zip(agents, selected, strict=True):
        routes.append([
            dict(agent), room.analysis._agent_destination(agent["model_ref"]),
            profile.model, profile.interaction_scope, profile.evidence_mode,
            profile.group_history_enabled, profile._lexical, profile.timeout_seconds,
            [(name, str(path)) for name, path in profile._reports],
        ])
    # Never persist the context, account binding or paths in the checkpoint.
    return hashlib.sha256(_encode([
        "jarvis-group-staged-v1" if staged else "jarvis-group-checkpoint-v1",
        run_id, group_id, message_id,
        query, peer, routes, mixed, funds,
    ])).hexdigest()


def _remaining(agents, funds, charges):
    amounts = {}
    for agent, limit in zip(agents, funds, strict=True):
        ref = agent["model_ref"]
        if amounts.setdefault(ref, limit) != limit:
            _refuse()
    for agent, charge in zip(agents[:len(charges)], charges, strict=True):
        ref = agent["model_ref"]
        amounts[ref] -= charge
        if amounts[ref] < 0:
            _refuse()
    return amounts

def _prepare(room, identity, group_id, run_id, *, presented=None):
    host = room.analysis
    host._history(identity)
    host._selection_idle()
    _id(group_id, _GROUP)
    _id(run_id, _RUN)
    if not host.adaptive_groups_enabled or run_id in room.jobs:
        _refuse()
    core = room.coordinator
    row = core.chat_validate_run(run_id=run_id)
    ids = row["recipient_ids"]
    if (row["group_id"] != group_id or row["host_id"] == room.host_id
            or row["parent_message_id"] is not None or len(ids) not in (2, 3)
            or row["status"] != "running" or row["error_code"] is not None
            or core.chat_runs(group_id=group_id)[-1]["run_id"] != run_id):
        _refuse()
    deadline = batch_deadline(row)
    saved = core.chat_checkpoint(run_id=run_id)
    if not saved:
        _refuse()
    replies = saved["reply_ids"]
    completed, pending = ids[:len(replies)], ids[len(replies):]
    used = saved["used"]
    if (not pending or set(completed) != set(replies)
            or saved["started_ids"] != completed or used + len(pending) > _LIMIT):
        _refuse()
    message_id = row["message_id"]
    source = core.chat_get_message(group_id=group_id, message_id=message_id)
    if (source["speaker_agent_id"] is not None or source["run_id"] != run_id
            or source["created_at"] != row["created_at"]
            or source["parent_message_id"] is not None):
        _refuse()
    for agent_id in completed:
        # Also validate the same projection the room would display.
        room._frame(core.chat_get_message(group_id=group_id, message_id=replies[agent_id]))
    _, members = room._metadata(group_id)
    agents = tuple(room.profiles.resolve_agent(key) for key in ids)
    selected = tuple(host._agent_profile(agent["model_ref"]) for agent in agents)
    routes = {agent["model_ref"] for agent in agents}
    for member in members:
        if member["model_ref"] in routes:
            host._require_agent_destination(member)
    mixed = len({agent["model_ref"] for agent in members}) > 1
    peer = ""
    if not mixed and all(profile.group_history_enabled for profile in selected):
        peer = room._peer(group_id, None, before=str(source["row_seq"]))
    funds = saved["allowances"]
    content = source["content"]
    staged = row.get("staged") is True
    digest = plan_digest(room, run_id, group_id, message_id, content, peer, agents, selected,
                         mixed, funds, staged=staged)
    if not hmac.compare_digest(digest, saved["plan_digest"]):
        _refuse()

    balances = _remaining(agents, funds, saved["charges"])
    tail = agents[len(completed):]
    current = selected[len(completed):]
    counts, available = {}, {}
    for agent, profile in zip(tail, current, strict=True):
        ref = agent["model_ref"]
        counts[ref] = counts.get(ref, 0) + 1
        available[ref] = min(balances[ref], _available(profile))
        if available[ref] < counts[ref]:
            _refuse("group_chat_budget_exhausted")
    plan = {
        "schema_version": "jarvis-group-resume-v1", "group_id": group_id,
        "run_id": run_id, "message_id": message_id, "recipient_ids": ids,
        "completed_ids": completed, "pending_ids": pending,
        "remaining_calls": min(_LIMIT - used, sum(available.values())),
    }
    # A proof is a short-lived view binding, never a grant and never stored.
    binding = [
        identity.session_ref, row["host_id"], row["created_at"], plan, saved, available,
    ]
    prefix = ""
    if staged:
        plan["staged"] = True
        # Keep the existing 64-hex wire contract. Authenticate the preview
        # time as well as the recipient, balance, owner and pause generation.
        now = int(_utcnow().timestamp() * 1000)
        prefix = presented[:16] if presented is not None else f"{now:016x}"
        if not 0 <= now - int(prefix, 16) < _SECONDS * 1000:
            _refuse("group_chat_timed_out")
        binding.append(prefix)
        tail = tail[:1]
    mac = hmac.new(room.resume_key, _encode(binding), hashlib.sha256).hexdigest()
    plan["proof"] = prefix + mac[:64 - len(prefix)]
    if time.monotonic() >= deadline:
        _refuse("group_chat_timed_out")
    return plan, row, saved, content, peer, tail, mixed, available, deadline


def preview(room, identity, group_id, run_id):
    return _prepare(room, identity, group_id, run_id)[0]


def confirm(room, identity, group_id, run_id, *, consent, proof, recipient_ids):
    if (consent is not True or type(proof) is not str or not re.fullmatch("[0-9a-f]{64}", proof)
            or type(recipient_ids) is not list or not 1 <= len(recipient_ids) <= 3
            or not all(type(key) is str for key in recipient_ids)):
        _refuse("group_chat_invalid")
    plan, row, saved, query, peer, agents, mixed, available, deadline = _prepare(
        room, identity, group_id, run_id, presented=proof,
    )
    if (recipient_ids != [agent["agent_id"] for agent in agents]
            or not hmac.compare_digest(proof, plan["proof"])):
        _refuse()
    host = room.analysis
    profiles = tuple(host._agent_consent(consent, a["model_ref"]) for a in agents)
    cancellation = host._new_cancellation(identity)
    cache = room.read(identity, group_id)
    if cancellation.is_set() or time.monotonic() >= deadline:
        _refuse()
    claimed = room.coordinator.chat_takeover(
        run_id=run_id, host_id=room.host_id, previous_host=row["host_id"],
        plan_digest=saved["plan_digest"], expected_replies=saved["reply_ids"], used=saved["used"],
    )
    job = _Run(identity, claimed, agents, peer, deadline, cache, cancelled=cancellation,
               selected_profiles=profiles, mixed=mixed, checkpoint=saved["plan_digest"],
               spent=saved["used"], available=available)
    return room._launch(job, query)
