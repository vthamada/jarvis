"""Stable host-local group/agent identities, never a grant or human login."""

import hashlib
import json
import re

# Persistent aliases, not access grants. Never remap an existing alias to
# whichever engine happens to be available after a restart.
LOCAL_AGENT_REF = "ollama-qwen"
STUDIO_AGENT_REF = "lmstudio"
NATIVE_AGENT_REF = "codex-agent"
CHAT_MODEL_REFS = ("default", LOCAL_AGENT_REF, STUDIO_AGENT_REF, NATIVE_AGENT_REF)

_GROUP = re.compile(r"group-[0-9a-f]{32}\Z", re.ASCII)
_AGENT = re.compile(r"agent-[0-9a-f]{32}\Z", re.ASCII)
_RUN = re.compile(r"group-run-[0-9a-f]{32}\Z", re.ASCII)


def group_identity_values(group_id, agent_id):
    """Share public USER memory inside one group, never with private chats."""
    if (type(group_id) is not str or _GROUP.fullmatch(group_id) is None
            or type(agent_id) is not str or _AGENT.fullmatch(agent_id) is None):
        raise ValueError("invalid_group_chat_identity")
    material = json.dumps(
        ["jarvis-group-chat-v1", "operator://local-workspace", group_id],
        ensure_ascii=True, separators=(",", ":"),
    ).encode("ascii")
    suffix = hashlib.sha256(material).hexdigest()[:32]
    return tuple(kind + "://web-live/" + suffix for kind in ("session", "operator", "user"))


def group_request_id(run_id, agent_id):
    """An exact recipient binding even when several agents share group memory."""
    if (type(run_id) is not str or _RUN.fullmatch(run_id) is None
            or type(agent_id) is not str or _AGENT.fullmatch(agent_id) is None):
        raise ValueError("invalid_group_chat_identity")
    material = json.dumps(["jarvis-group-run-v1", run_id, agent_id], ensure_ascii=True,
                          separators=(",", ":")).encode("ascii")
    return "web-request-" + hashlib.sha256(material).hexdigest()[:32]
