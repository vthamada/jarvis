"""Explicit opt-in local analysis server with a fresh, retained owned runtime."""

from __future__ import annotations

import argparse
import json
import stat
import sys
from pathlib import Path
from threading import Lock
from uuid import uuid4

from apps.jarvis_console.bootstrap import ROOT


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "invalid_local_web_options\n")


def _diagnostic_printer():
    """Bounded host-only projection; never a Web response or authority grant."""
    from inference_service.diagnostics import emit_diagnostic

    count = 0
    lock = Lock()

    def write(record):
        nonlocal count
        with lock:
            if count >= 256:
                return
            count += 1
            print(json.dumps(record, ensure_ascii=True, allow_nan=False),
                  file=sys.stderr, flush=True)

    def receive(record):
        if type(record) is dict:
            emit_diagnostic(write, phase=record.get("phase"), status=record.get("status"),
                            code=record.get("code"), http_status=record.get("http_status"))

    return receive


def _directory(path: Path) -> None:
    """Do not follow an existing runtime junction/symlink into another store."""
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if (not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & 0x400):
            raise ValueError("local_web_runtime_refused")
    else:
        path.mkdir()


def create_owned_runtime(root: Path = ROOT) -> Path:
    """Only create a new child; never open, clean or reuse an existing runtime."""
    if not isinstance(root, Path) or not root.is_absolute() or not root.is_dir():
        raise ValueError("local_web_runtime_refused")
    _directory(root)
    runtime_parent = root / ".jarvis_runtime"
    _directory(runtime_parent)
    runtime_base = runtime_parent / "web-live"
    _directory(runtime_base)
    if not runtime_base.resolve().is_relative_to(root.resolve()):
        raise ValueError("local_web_runtime_refused")
    runtime = runtime_base / uuid4().hex
    runtime.mkdir(exist_ok=False)
    _directory(runtime)
    return runtime


def main(argv=None) -> int:
    parser = _Parser(description="Opt-in loopback Core analysis; models off by default, "
                                "no operational effects")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--conversation-workspace", type=Path)
    parser.add_argument("--agent-profiles", action="store_true",
                        help="Enable local agent/group configuration in the selected workspace")
    parser.add_argument("--enable-generative", action="store_true")
    parser.add_argument('--enable-native-conversation', action='store_true')
    parser.add_argument('--native-conversation-profile', type=Path)
    parser.add_argument("--inference-diagnostics", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--credential-dir", type=Path)
    parser.add_argument("--profile-ref")
    parser.add_argument("--generative-timeout-seconds", type=float)
    parser.add_argument("--enable-job-activity", action="store_true")
    parser.add_argument("--job-db", type=Path)
    parser.add_argument("--job-actor-ref")
    parser.add_argument("--job-session-ref")
    parser.add_argument("--job-id", action="append")
    parser.add_argument("--enable-voice", action="store_true")
    parser.add_argument("--voice-profile", type=Path)
    args = parser.parse_args(argv)
    if not args.authorized:
        print("local_web_authorization_required", file=sys.stderr)
        return 2
    if not 0 <= args.port <= 65535:
        print("invalid_local_web_options", file=sys.stderr)
        return 2
    profile = activity_profile = voice_profile = conversation_profile = None
    try:
        if args.agent_profiles and args.conversation_workspace is None:
            raise ValueError("agent_profiles_require_workspace")
        if (args.conversation_workspace is not None
                and not args.conversation_workspace.is_absolute()):
            raise ValueError("invalid_local_web_options")
        if (args.enable_native_conversation != (args.native_conversation_profile is not None)
                or (args.enable_native_conversation and args.enable_generative)):
            raise ValueError('invalid_local_web_options')
        if args.enable_native_conversation and (
                args.inference_diagnostics or any(value is not None for value in (
                    args.model, args.credential_dir, args.profile_ref,
                    args.generative_timeout_seconds))):
            raise ValueError('invalid_local_web_options')
        if args.enable_native_conversation:
            from apps.jarvis_console.bootstrap import ensure_src_paths
            ensure_src_paths()
            from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile
            conversation_profile = load_native_conversation_profile(
                args.native_conversation_profile, ROOT)
        if args.enable_voice != (args.voice_profile is not None):
            raise ValueError("invalid_local_web_options")
        if args.enable_voice:
            from apps.jarvis_console.bootstrap import ensure_src_paths

            ensure_src_paths()
            from apps.jarvis_api.voice_profile import load_voice_profile

            voice_profile = load_voice_profile(args.voice_profile, ROOT)
        activity_options = (args.job_db, args.job_actor_ref, args.job_session_ref, args.job_id)
        if not args.enable_job_activity and any(value is not None for value in activity_options):
            raise ValueError("invalid_local_web_options")
        if args.enable_job_activity:
            from apps.jarvis_api.job_activity_profile import JobActivityProfile

            activity_profile = JobActivityProfile(
                authorized=True, database_path=args.job_db, actor_ref=args.job_actor_ref,
                session_ref=args.job_session_ref,
                job_ids=tuple(args.job_id) if args.job_id is not None else (),
            )
        configured = (args.model, args.credential_dir, args.profile_ref,
                      args.generative_timeout_seconds)
        if not args.enable_generative and any(value is not None for value in configured):
            raise ValueError("invalid_local_web_options")
        if args.inference_diagnostics and not args.enable_generative:
            raise ValueError("invalid_local_web_options")
        if args.enable_generative:
            from apps.jarvis_api.generative_profile import GenerativeProfile
            from apps.jarvis_console.bootstrap import ensure_src_paths

            ensure_src_paths()
            diagnostic_options = ({"diagnostic_sink": _diagnostic_printer()}
                                  if args.inference_diagnostics else {})
            profile = GenerativeProfile(
                authorized=True, model=args.model, credential_dir=args.credential_dir,
                profile_ref=args.profile_ref,
                timeout_seconds=(20.0 if args.generative_timeout_seconds is None
                                 else args.generative_timeout_seconds),
                **diagnostic_options,
            )
    except Exception:
        print("invalid_local_web_options", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    server = service = workspace = None
    try:
        from apps.jarvis_api.analysis_service import AnalysisService
        from apps.jarvis_api.local_server import create_server

        if args.conversation_workspace is None:
            runtime = create_owned_runtime()
        else:
            from apps.jarvis_console.bootstrap import ensure_src_paths

            ensure_src_paths()
            from apps.jarvis_api.conversation_workspace import ConversationWorkspace

            workspace = ConversationWorkspace(args.conversation_workspace, authorized=True)
            runtime = workspace.runtime_dir
        service_options = {}
        if workspace is not None:
            service_options["conversation_workspace"] = workspace
        if args.agent_profiles:
            service_options["enable_agent_profiles"] = True
        if profile is not None:
            service_options['generative_profile'] = profile
        if conversation_profile is not None:
            service_options['conversation_profile'] = conversation_profile
        service = AnalysisService(runtime, **service_options)
        server_options = ({"job_activity_profile": activity_profile}
                          if activity_profile is not None else {})
        if voice_profile is not None:
            server_options["voice_profile"] = voice_profile
        server = create_server(service, args.port, **server_options)
        print(f"JARVIS LOCAL CORE: http://127.0.0.1:{server.server_port}/", flush=True)
        print(f"Pairing code (one use, 120s): {server.auth.pairing_secret}", flush=True)
        if workspace is None:
            print(f"Retained runtime: .jarvis_runtime/web-live/{runtime.name}", flush=True)
        else:
            print("Conversation workspace: host-selected persistent runtime; "
                  "fresh pairing required.", flush=True)
            print("Paired browsers may browse and continue conversations "
                  "in this selected workspace.", flush=True)
        print('Local session only; no human identity or operational effects.', flush=True)
        print(('Native dialogue with tools: Core history and host-selected readonly reports; '
               if conversation_profile is not None
               and conversation_profile.interaction_scope == 'dialogue_tools'
               else 'Native dialogue: Core history, no reports or tools; '
               if conversation_profile is not None
               and conversation_profile.interaction_scope == 'dialogue'
               else 'Native conversation: selected readonly reports and Core history; ')
              + 'per-ticket consent; '
              'finite application budget, native internal requests unknown.'
              if conversation_profile is not None else 'Native conversation: disabled.', flush=True)
        print("Generative complement: explicit per-ticket consent required."
              if profile is not None else "Generative complement: disabled.", flush=True)
        print("Job activity: manual readonly summary of host-selected jobs."
              if activity_profile is not None else "Job activity: disabled.", flush=True)
        print("Local voice: configured; microphone and automatic speech require browser consent."
              if voice_profile is not None else "Local voice: disabled.", flush=True)
        print("Ctrl+C stops the server; it does not undo canonical memory.", flush=True)
        server.serve_forever()
        return 0
    except KeyboardInterrupt:
        return 0
    except Exception:
        print("local_web_startup_or_runtime_refused", file=sys.stderr)
        return 2
    finally:
        if server is not None:
            voice_service = getattr(server, "voice_service", None)
            if voice_service is not None:
                voice_service.close()
            server.auth.close()
        if service is not None:
            service.close()
        if server is not None:
            server.server_close()
        if workspace is not None:
            worker = getattr(service, "_worker", None)
            if worker is None or not worker.is_alive():
                workspace.close()


if __name__ == "__main__":
    raise SystemExit(main())
