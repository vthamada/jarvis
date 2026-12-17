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


def _local_profile(reports, turns, egress, *, studio_model=None):
    """Independent report selection and budget for each host-selected loopback."""
    if not egress or not reports or len(reports) not in (1, 2):
        raise ValueError("invalid_local_web_options")
    selected = {key: Path(value) for key, value in reports}
    if len(selected) != len(reports) or any(not path.is_absolute() for path in selected.values()):
        raise ValueError("invalid_local_web_options")
    from apps.jarvis_console.bootstrap import ensure_src_paths

    ensure_src_paths()
    from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

    return LocalConversationProfile(
        authorized=True, reports=selected, max_application_turns=turns,
        include_canonical_history=True, timeout_seconds=85, acknowledge_upstream_egress=egress,
        studio_model=studio_model,
    )


def main(argv=None, *, review_workspace=None) -> int:
    parser = _Parser(allow_abbrev=False,
                     description="Opt-in loopback Core analysis; models off by default, "
                                "no operational effects")
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--conversation-workspace", type=Path)
    parser.add_argument("--agent-profiles", action="store_true",
                        help="Enable local agent/group configuration in the selected workspace")
    parser.add_argument("--enable-native-accounts", action="count", default=0,
                        help="Allow explicit paired account checks and host browser sign-in "
                             "only on already enrolled Codex dialogue profiles")
    parser.add_argument("--enable-generative", action="store_true")
    parser.add_argument('--enable-native-conversation', action='store_true')
    parser.add_argument("--enable-adaptive-dialogue", action="store_true",
                        help="Use the host-only dialogue_tools v2 loop for personal chat")
    parser.add_argument("--enable-adaptive-agents", action="store_true",
                        help="Extend adaptive dialogue to private agent conversations")
    parser.add_argument("--enable-adaptive-groups", action="count", default=0,
                        help="Allow initial single-agent group questions to use that agent's "
                             "reports; requires --enable-adaptive-agents")
    parser.add_argument('--native-conversation-profile', type=Path)
    parser.add_argument("--native-agent-profile", action="append", type=Path,
                        help="Isolated second Codex profile; only for explicitly selected agents")
    parser.add_argument("--acknowledge-native-agent-egress", action="store_true",
                        help="Allow the remote Codex agent to receive separately consented context")
    parser.add_argument("--enable-local-dialogue", action="store_true",
                        help="Opt in to personal Qwen chat via the fixed Ollama loopback")
    parser.add_argument("--enable-local-agents", action="store_true",
                        help="Offer Ollama Qwen to agents; requires a workspace and agent profiles")
    parser.add_argument("--acknowledge-local-egress", action="store_true",
                        help="Acknowledge that the host serving the model can forward content")
    parser.add_argument("--local-turns", type=int, action="append", metavar="N",
                        help="Finite model-call budget (1-64)")
    parser.add_argument("--local-report", nargs=2, action="append", metavar=("ID", "PATH"))
    parser.add_argument("--lmstudio-agent-model", action="append", metavar="ID",
                        help="Host-selected LM Studio model for agents (personal chat opt-in)")
    parser.add_argument("--enable-lmstudio-dialogue", action="count", default=0,
                        help="Share the configured LM Studio route and budget with personal chat")
    parser.add_argument("--lmstudio-turns", type=int, action="append", metavar="N",
                        help="Separate LM Studio model-call budget (1-64)")
    parser.add_argument("--lmstudio-report", nargs=2, action="append", metavar=("ID", "PATH"))
    parser.add_argument("--acknowledge-lmstudio-egress", action="store_true",
                        help="Acknowledge possible forwarding by the LM Studio server")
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
    local_profile = studio_profile = native_agent = None
    try:
        studio_chat = args.enable_lmstudio_dialogue == 1
        if args.enable_lmstudio_dialogue and (
                not studio_chat or not args.agent_profiles or not args.enable_adaptive_dialogue
                or args.enable_local_dialogue or args.enable_native_conversation
                or args.enable_generative):
            raise ValueError("invalid_local_web_options")
        has_personal = studio_chat or args.enable_local_dialogue or args.enable_native_conversation
        if args.agent_profiles and args.conversation_workspace is None:
            raise ValueError("agent_profiles_require_workspace")
        if args.enable_native_accounts and (
                args.enable_native_accounts != 1 or not args.agent_profiles
                or not (args.enable_native_conversation or args.native_agent_profile)):
            raise ValueError("invalid_local_web_options")
        if args.native_agent_profile or args.acknowledge_native_agent_egress:
            if (not args.agent_profiles or not args.acknowledge_native_agent_egress
                    or not has_personal
                    or len(args.native_agent_profile or ()) != 1):
                raise ValueError("invalid_local_web_options")
        if args.enable_adaptive_agents and (
                not args.agent_profiles or not args.enable_adaptive_dialogue):
            raise ValueError("invalid_local_web_options")
        if args.enable_adaptive_groups and (
                args.enable_adaptive_groups != 1 or not args.enable_adaptive_agents):
            raise ValueError("invalid_local_web_options")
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
        if args.enable_local_agents and (not args.agent_profiles or not has_personal):
            raise ValueError("invalid_local_web_options")
        if args.enable_local_dialogue and (
                not args.enable_adaptive_dialogue or args.enable_native_conversation
                or args.agent_profiles and not args.enable_local_agents):
            raise ValueError("invalid_local_web_options")
        if not (args.enable_local_dialogue or args.enable_local_agents) and (
                args.acknowledge_local_egress or args.local_turns is not None
                or args.local_report is not None):
            raise ValueError("invalid_local_web_options")
        if args.enable_local_dialogue or args.enable_local_agents:
            if args.enable_generative or len(args.local_turns or ()) != 1:
                raise ValueError("invalid_local_web_options")
            local_profile = _local_profile(args.local_report, args.local_turns[0],
                                           args.acknowledge_local_egress)
            if args.enable_local_dialogue:
                conversation_profile = local_profile
        if (studio_chat or args.lmstudio_agent_model or args.lmstudio_turns or args.lmstudio_report
                or args.acknowledge_lmstudio_egress):
            if (not args.agent_profiles or not has_personal
                    or len(args.lmstudio_agent_model or ()) != 1
                    or len(args.lmstudio_turns or ()) != 1):
                raise ValueError("invalid_local_web_options")
            studio_profile = _local_profile(
                args.lmstudio_report, args.lmstudio_turns[0], args.acknowledge_lmstudio_egress,
                studio_model=args.lmstudio_agent_model[0],
            )
            if studio_chat:
                conversation_profile = studio_profile
        if args.enable_native_conversation or args.native_agent_profile:
            from apps.jarvis_console.bootstrap import ensure_src_paths
            ensure_src_paths()
            from apps.jarvis_api.native_conversation_profile import load_native_conversation_profile
        if args.enable_native_conversation:
            conversation_profile = load_native_conversation_profile(
                args.native_conversation_profile, ROOT)
            if ((args.enable_local_agents or studio_profile is not None
                 or args.native_agent_profile or args.enable_native_accounts)
                    and conversation_profile.interaction_scope
                    not in {"dialogue", "dialogue_tools"}):
                raise ValueError("invalid_local_web_options")
        if args.native_agent_profile:
            native_agent = load_native_conversation_profile(
                args.native_agent_profile[0], ROOT, native_slot="agent")
            if not native_agent.separate_from(conversation_profile):
                raise ValueError("invalid_local_web_options")
        if args.enable_adaptive_dialogue and (
                conversation_profile is None
                or conversation_profile.interaction_scope != "dialogue_tools"):
            raise ValueError("invalid_local_web_options")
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
    # Optional host console only. Inspect the exact validated objects to be used,
    # never reopen a profile between confirmation and use. No browser input.
    if review_workspace is not None:
        try:
            if args.conversation_workspace is None or conversation_profile is None:
                raise ValueError
            suffix = review_workspace(
                conversation_profile, local_profile, native_agent, studio_profile,
            )
            if (type(suffix) is not str or len(suffix) != 64
                    or not set(suffix) <= set("0123456789abcdef")):
                raise ValueError
            args.conversation_workspace /= suffix
        except (Exception, KeyboardInterrupt):
            print("local_web_start_declined", file=sys.stderr)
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
        if args.enable_native_accounts:
            service_options["enable_native_accounts"] = True
        if args.enable_local_agents:
            service_options["local_agent_profile"] = local_profile
        if studio_profile is not None:
            service_options["studio_agent_profile"] = studio_profile
        if native_agent is not None:
            service_options["native_agent_profile"] = native_agent
        if args.enable_adaptive_dialogue:
            service_options["adaptive_dialogue"] = True
        if args.enable_adaptive_agents:
            service_options["adaptive_agents"] = True
        if args.enable_adaptive_groups:
            service_options["adaptive_groups"] = True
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
        if args.enable_native_accounts:
            print("Account controls: explicit checks may contact Codex. A confirmed sign-in "
                  "can open a browser and change the enrolled host session.", flush=True)
        else:
            print('Local session only; no human identity or operational effects.', flush=True)
        if native_agent is not None:
            print("Codex agent: isolated remote profile. Credentials and subscription limits "
                  "not checked. Sharing requires explicit consent.", flush=True)
        if studio_chat:
            print("LM Studio local: personal chat and agents share a bounded call budget. "
                  "Selected context may be forwarded; per-ticket consent required.", flush=True)
        elif studio_profile is not None:
            print("Agents: LM Studio loopback with a separate call budget. Selected context "
                  "may be forwarded; explicit delegation can cross providers.", flush=True)
        if args.enable_local_agents:
            print("Agents: Qwen via Ollama loopback; selected context may be forwarded. "
                  + ("Codex native also available; explicit delegation can cross providers."
                     if args.enable_native_conversation else
                     "Separate Qwen budget." if studio_chat else "Shared personal Qwen budget."),
                  flush=True)
        print('LM Studio dialogue: Core history and selected readonly reports.'
              if studio_chat else
              'Qwen local: per-ticket consent, bounded calls; Core history and selected '
              'readonly reports may be forwarded by the local server.'
              if args.enable_local_dialogue else
              ('Native dialogue with tools: Core history and host-selected readonly reports; '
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
