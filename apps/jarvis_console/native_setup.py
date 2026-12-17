"""Opt-in first pairing for one fixed, isolated Codex slot. No inference."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
from contextlib import closing
from pathlib import Path
from uuid import uuid4

from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths
from apps.jarvis_console.native_account import _Parser, _sign_in


def _refuse():
    raise ValueError("native_setup_refused")


class _ReviewRequired(Exception):
    """A new private target may be incomplete. No overwrite or automatic cleanup."""


def _absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return
    _refuse()


def _local(path, *, directory=False):
    from apps.jarvis_console.persistent_tts import _local_path_syntax, _local_volume
    from apps.jarvis_voice_lab.lab import _plain_path

    _local_path_syntax(path)
    _local_volume(path)
    if (path.is_relative_to(ROOT.resolve()) or path == Path(path.anchor)
            or any(p.casefold().startswith("onedrive") for p in path.parts)):
        _refuse()
    _plain_path(path, directory=directory)


def _check_installation(exe, catalog, native):
    # Fixed basenames: never read a supplied auth or conversation file.
    if exe.name.casefold() != "codex.exe" or catalog.name not in native.NATIVE_CATALOG_NAMES:
        _refuse()
    for path, pins in (
        (catalog, {native.REVIEWED_CATALOG_SHA256}),
        (exe, {native.CLI_SHA256, *native._REVIEWED_NATIVE_PATCH_SHA256}),
    ):
        _local(path)
        with path.open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() not in pins:
                _refuse()


def _write_new(path, data):
    body = json.dumps(data, ensure_ascii=True, allow_nan=False).encode("ascii")
    try:
        with path.open("xb") as output:
            if output.write(body) != len(body):
                raise _ReviewRequired
    except OSError:
        raise _ReviewRequired from None


def _verified_account(native, args, *, expected=None, allow_login=False, recheck=None,
                      native_slot="primary"):
    slot = {} if native_slot == "primary" else {"native_slot": native_slot}
    with closing(native.NativeSession(
        *args, authorized=True, expected_account_binding_sha256=expected, **slot,
    )) as session:
        session.start()
        account = session.account_metadata()
        if account.get("status") == "login_required":
            if recheck is not None:
                recheck()
            if not allow_login or expected is not None:
                return None
            if not _sign_in(session, before_open=recheck):
                _refuse()
            account = session.account_metadata()
        binding = account.get("account_binding_sha256")
        if (account.get("status") != "authenticated"
                or account.get("auth_mode") != "chatgpt_native"
                or type(binding) is not str or not re.fullmatch("[a-f0-9]{64}", binding)
                or expected is not None and expected != binding):
            _refuse()
    snapshot = session.snapshot()
    if (snapshot.get("cleanup_confirmed") is not True
            or snapshot.get("native_turns_started") != 0):
        _refuse()
    return binding


def _reports(parent, names):
    """Validate only the metadata of dedicated slots; content belongs to the Core."""
    sources, identities = {}, {}
    for name in names:
        path = parent / "jarvis-reports" / (name + ".txt")
        _local(path.parent, directory=True)
        if (path.parent / ".git").exists():
            _refuse()
        _local(path)
        stat = path.stat()
        if not 0 < stat.st_size <= 8192:
            _refuse()
        sources[name] = path
        identities[name] = stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns
    return sources, identities


def _run(options):
    ensure_src_paths()
    import inference_service.codex_native_app_server_transport as native

    from apps.jarvis_api.native_conversation_profile import MODEL, NativeConversationProfile

    (exe,), (catalog,) = options.executable, options.model_catalog
    native_slot = "agent" if options.agent_slot else "primary"
    profile = native.native_profile_path(native_slot)
    parent = profile.parent
    _local(parent, directory=True)
    if (parent == Path.home() or profile.name != "codex-native"
            or any((p / ".git").exists() for p in (parent, *parent.parents))):
        _refuse()
    # Keep the reviewed executable shared, not the catalog or private state.
    if options.agent_slot:
        if catalog.parent != parent:
            _refuse()
    elif catalog.is_relative_to(parent / "agent"):
        _refuse()
    slot = {"native_slot": native_slot} if options.agent_slot else {}
    runtime = parent / "codex-setup-runtime"
    # A single exclusive slot also prevents competing v2/v3 enrollments.
    output = parent / "conversation-v2.json"
    marker = profile / native._MARKER
    _absent(output)
    if options.action == "enroll":
        report_ids = options.report or []
        history = options.history or []
        if (len(history) > 1 or bool(history) != options.acknowledge_history_egress
                or len(report_ids) != len(set(report_ids))
                or bool(report_ids) != options.acknowledge_report_egress):
            _refuse()
        reports, identities = _reports(parent, report_ids)
    receipt = parent / "codex-pairing-pending.json"
    if options.action in {"enroll", "resume"}:
        _local(receipt)
    else:
        _absent(receipt)
    _check_installation(exe, catalog, native)
    if options.action == "prepare":
        _absent(profile)
        _absent(runtime)
        profile.mkdir(mode=0o700)
        try:
            _local(profile, directory=True)
            runtime.mkdir(mode=0o700)
            _local(runtime, directory=True)
        except (OSError, ValueError):
            raise _ReviewRequired from None
        _write_new(marker, dict(schema_version="jarvis-codex-native-profile-v1",
                                profile_id="native-" + uuid4().hex, auth_mode="chatgpt_native",
                                **slot))
        return "prepared"

    _local(profile, directory=True)
    _local(marker)
    if marker.stat().st_size > 4096:
        _refuse()
    original = marker.read_bytes()
    # Existing JARVIS profiles can be paired too; never touch a desktop profile.
    if options.action == "connect":
        try:
            runtime.mkdir(mode=0o700)
        except FileExistsError:
            pass
    _local(runtime, directory=True)
    paths = exe, profile, runtime, catalog
    marker_digest = hashlib.sha256(original).hexdigest()
    expected = None
    if options.action in {"enroll", "resume"}:
        with receipt.open("rb") as src:
            encoded = src.read(513)
        if not 0 < len(encoded) <= 512:
            _refuse()
        expected = json.loads(encoded.decode("ascii"))["account_binding_sha256"]
        proof = dict(schema_version="jarvis-first-account-v1", marker_sha256=marker_digest,
                     account_binding_sha256=expected)
        if (type(expected) is not str or not re.fullmatch("[0-9a-f]{64}", expected)
                or encoded != json.dumps(proof, ensure_ascii=True).encode("ascii")):
            _refuse()
    def recheck_pending():
        _local(parent, directory=True)
        _local(profile, directory=True)
        _local(runtime, directory=True)
        _local(marker)
        if marker.stat().st_size > 4096 or marker.read_bytes() != original:
            _refuse()
        _local(receipt)
        with receipt.open("rb") as src:
            if src.read(513) != encoded:
                _refuse()
        _absent(output)

    # An account-only probe must distinguish signed out from a wrong account.
    # The bound transport used by enroll refuses both. No turn or enrollment is
    # available to this probe; compare against the *original* receipt below.
    binding = _verified_account(
        native, paths, expected=expected if options.action == "enroll" else None,
        allow_login=options.action in {"connect", "resume"} and options.allow_interactive_login,
        recheck=recheck_pending if options.action == "resume" else None,
        **slot,
    )
    if binding is None:
        if options.action == "resume":
            recheck_pending()
        return "login_required"
    if expected is not None and not hmac.compare_digest(binding, expected):
        _refuse()
    proof = dict(schema_version="jarvis-first-account-v1",
                 marker_sha256=marker_digest,
                 account_binding_sha256=binding)
    _local(marker)
    if original != marker.read_bytes():
        _refuse()
    if options.action == "connect":
        _local(parent, directory=True)
        _write_new(receipt, proof)
        return "authenticated"
    _check_installation(exe, catalog, native)
    recheck_pending()
    if options.action == "resume":
        return "authenticated"
    if options.action != "enroll":
        _refuse()
    (turns,) = options.turns
    config = dict(
        model=MODEL, executable=exe, profile_dir=profile, runtime_parent=runtime,
        model_catalog=catalog, account_binding_sha256=binding, reports=reports,
        interaction_scope="dialogue_tools" if reports else "dialogue",
        timeout_seconds=85, max_application_turns=turns,
        include_canonical_history=bool(history), acknowledge_upstream_egress=True,
        acknowledge_native_internal_requests=True, **slot,
    )
    if history == ["lexical"]:
        config["include_lexical_history"] = True
    NativeConversationProfile(authorized=True, **config)
    if _reports(parent, report_ids) != (reports, identities):
        _refuse()
    config["reports"] = {name: str(path) for name, path in reports.items()}
    _write_new(output, {
        "schema_version": "jarvis-native-conversation-profile-v3" if reports
        else "jarvis-native-conversation-profile-v2",
        **{key: str(value) if isinstance(value, Path) else value for key, value in config.items()},
    })
    return "paired"


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    modes = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "connect", "resume", "enroll"):
        command = modes.add_parser(name, allow_abbrev=False)
        command.add_argument("--authorized", action="store_true", required=True)
        command.add_argument("--agent-slot", action="count", default=0,
                             help="Use the dedicated agent directory, never the personal slot")
        command.add_argument("--confirm-private-directory", action="store_true", required=True)
        command.add_argument("--executable", type=Path, action="append", required=True)
        command.add_argument("--model-catalog", type=Path, action="append", required=True)
        if name in {"connect", "resume"}:
            command.add_argument("--allow-interactive-login", action="store_true")
        if name == "enroll":
            command.add_argument("--history", choices=("recent", "lexical"), action="append")
            command.add_argument("--acknowledge-history-egress", action="store_true")
            command.add_argument("--report", action="append",
                                 choices=("documentation", "observability"),
                                 help="Read-only slot in jarvis-reports, one option per source")
            command.add_argument("--acknowledge-report-egress", action="store_true")
            command.add_argument("--confirm-current-account", action="store_true", required=True)
            command.add_argument("--acknowledge-upstream-egress",
                                 action="store_true", required=True)
            command.add_argument("--acknowledge-native-internal-requests", action="store_true",
                                 required=True)
            command.add_argument("--turns", type=int, choices=range(1, 65), action="append",
                                 required=True)
    try:
        options = parser.parse_args(argv)
        if options.agent_slot > 1 or options.action == "enroll" and len(options.turns) != 1:
            _refuse()
        status = _run(options)
    except _ReviewRequired:
        status = "review_required"
    except (Exception, KeyboardInterrupt):
        status = "refused"
    print(json.dumps({"status": status}))
    return 0 if status in {"prepared", "authenticated", "paired"} else 4


if __name__ == "__main__":
    raise SystemExit(main())
