"""Check a provisioned, isolated Codex profile or explicitly sign in. No model turns."""

from __future__ import annotations

import argparse
import hmac
import json
import webbrowser
from contextlib import closing
from pathlib import Path
from threading import Event

from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("invalid_options")


def _sign_in(session, *, before_open=None):
    def check():
        if before_open is not None:
            before_open()

    check()
    pending = session.start_login()
    check()
    url = pending["auth_url"]
    # NativeSession validates the host and correlates the completion. Open only
    # the reviewed CLI's authorization endpoint, never a generic provider link.
    prefix = "https://auth.openai.com/oauth/authorize?"
    if (
        pending.get("status") != "pending"
        or type(url) is not str
        or not url.startswith(prefix)
        or not len(prefix) < len(url) <= 16384
        or not url.isascii()
        or not url.isprintable()
        or any(c in url for c in (" ", "\\", "#"))
    ):
        return False
    check()
    opened = webbrowser.open(url, new=1, autoraise=True)
    check()
    if opened is not True:
        return False
    result = session.wait_login(timeout_seconds=180)
    check()
    return result.get("status") == "completed" and result.get("success") is True


class _ProfileCancellation(Event):
    """NativeSession polls this signal inside its bounded RPC and login waits."""

    def __init__(self, guard):
        super().__init__()
        self._guard = guard

    def is_set(self):
        if not super().is_set():
            try:
                self._guard()
            except (Exception, KeyboardInterrupt):
                self.set()
        return super().is_set()

    def check(self):
        if self.is_set():
            raise ValueError("account_probe_cancelled")


def check_profile(action, profile, *, guard):
    """Check a host-composed profile without reading its config or calling a model."""
    from inference_service.codex_native_app_server_transport import NativeSession

    from apps.jarvis_api.native_conversation_profile import NativeConversationProfile

    try:
        if (type(action) is not str or action not in {"status", "login"}
                or type(profile) is not NativeConversationProfile or not callable(guard)
                or type(profile._native_slot) is not str or profile._native_slot not in {
                    "primary", "agent",
                }
                or profile.evidence_mode != "live" or profile._factory is not None):
            return "refused"
        profile._fence()
        original = profile._snapshot()
        slot = {"native_slot": "agent"} if profile._native_slot == "agent" else {}

        def authorize():
            if guard() is False:
                raise ValueError("account_probe_cancelled")
            profile._fence()
            if profile._snapshot() != original:
                raise ValueError("native_profile_changed")

        signal = _ProfileCancellation(authorize)
        signal.check()
        # An inference session rejects missing and mismatched accounts identically.
        # This separate, account-only session must distinguish the two without
        # adopting a different account, accessing tokens or starting a model turn.
        with closing(NativeSession(*profile._paths, authorized=True, **slot)) as session:
            signal.check()
            session.start(cancellation=signal)
            signal.check()
            metadata = session.account_metadata()
            signal.check()
            if metadata["status"] == "login_required":
                if (metadata.get("auth_mode") is not None
                        or metadata.get("account_binding_sha256") is not None):
                    return "refused"
                if action == "login":
                    if not _sign_in(session, before_open=signal.check):
                        return "refused"
                    signal.check()
                    metadata = session.account_metadata()
                    signal.check()
        signal.check()
        snapshot = session.snapshot()
        signal.check()
        if (snapshot.get("cleanup_confirmed") is not True
                or snapshot.get("native_turns_started") != 0):
            return "refused"
        if action == "status" and metadata["status"] == "login_required":
            return "login_required"
        binding = metadata.get("account_binding_sha256")
        if (metadata["status"] == "authenticated" and metadata.get("auth_mode") == "chatgpt_native"
                and type(binding) is str and hmac.compare_digest(binding, profile._account)):
            return "authenticated"
    except (Exception, KeyboardInterrupt):
        # No private transport/account/browser error escapes to the caller.
        return "refused"
    return "refused"


def _run(action, path, *, agent_slot=False):
    ensure_src_paths()

    from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile

    if path.name.casefold() in {"auth.json", ".jarvis-native-profile.json"}:
        return "refused"
    slot = {"native_slot": "agent"} if agent_slot else {}
    profile = load_native_conversation_profile(path, ROOT, **slot)

    def check_agent_binding():
        # The signed-out probe cannot use the bound inference transport. Never
        # prompt for, or confirm, an account on a replaced agent configuration.
        if agent_slot:
            current = load_native_conversation_profile(path, ROOT, **slot)
            if current._snapshot() != profile._snapshot():
                raise ValueError("agent_profile_changed")

    return check_profile(action, profile, guard=check_agent_binding)


def main(argv=None) -> int:
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("status", "login"))
    parser.add_argument("--authorized", action="store_true", required=True)
    parser.add_argument("--agent-slot", action="count", default=0,
                        help="Use only the separately enrolled agent profile")
    parser.add_argument("--native-conversation-profile", action="append", type=Path, required=True)
    try:
        args = parser.parse_args(argv)
        (path,) = args.native_conversation_profile
        if args.agent_slot > 1:
            raise ValueError("invalid_options")
    except ValueError:
        print(json.dumps({"status": "invalid_options"}))
        return 2

    try:
        status = _run(args.action, path, agent_slot=bool(args.agent_slot))
    except (Exception, KeyboardInterrupt):
        # Provider, browser and filesystem exceptions can contain private data.
        status = "refused"
    print(json.dumps({"status": status}))
    return {"authenticated": 0, "login_required": 3, "refused": 4}[status]


if __name__ == "__main__":
    raise SystemExit(main())
