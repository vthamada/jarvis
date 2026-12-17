"""Explicit host-local access to persistent agents, groups and Core delegation.

Consent is not authentication. This surface is not a remote API and never accepts
an arbitrary author. Optional model aliases are explicit host bindings, not credentials.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from apps.jarvis_console.bootstrap import ROOT

OWNER = "user://local_operator"
_CONTENT_FIELDS = frozenset({
    "content", "text", "response_text", "role", "task", "constraints", "expecting",
    "query", "request_content",
    "peer_context",
})


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **{**kwargs, "allow_abbrev": False})

    def error(self, _message):
        raise ValueError("collaboration_refused")


def _parser():
    parser = _Parser(description=__doc__)
    parser.add_argument("--runtime-dir", required=True, type=Path)
    parser.add_argument("--authorized-local", action="store_true")
    parser.add_argument("--include-content", action="store_true")
    parser.add_argument("--model-binding", action="append", default=[], metavar="REF=MODEL")
    parser.add_argument("--endpoint")
    parser.add_argument("--binding-endpoint", action="append", default=[], metavar="REF=URL",
                        help="Host-selected numeric loopback override for a model alias.")
    parser.add_argument("--binding-protocol", action="append", default=[], metavar="REF=MODE",
                        help="Host override: structured_json, native_tools or hermes_replay.")
    parser.add_argument("--report", action="append", default=[], metavar="ID=ABSOLUTE_PATH")
    parser.add_argument("--acknowledge-upstream-egress", action="store_true")
    parser.add_argument("--include-agent-memory", action="store_true")
    parser.add_argument("--timeout-seconds", type=float, default=120)
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--top-p", type=float)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--native-tool-calls", action="store_true")
    parser.add_argument("--hermes-context", action="store_true",
                        help="Replay canonical pairs with phase-bound schemas; no native calls.")
    parser.add_argument("--grounded-recall", action="store_true",
                        help="Experimental attributed recall, separate from report analysis.")
    parser.add_argument("--bound-tool-progress", action="store_true",
                        help="Narrow structured report proposals to host-observed progress.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    create = commands.add_parser("create-agent")
    for flag in ("agent-id", "name", "role"):
        create.add_argument("--" + flag, required=True)
    create.add_argument("--model-ref", default="default")
    commands.add_parser("list-agents")
    for action in ("pause-agent", "resume-agent"):
        commands.add_parser(action).add_argument("--agent-id", required=True)
    group = commands.add_parser("create-group")
    group.add_argument("--group-id", required=True)
    group.add_argument("--title", required=True)
    group.add_argument("--agents", nargs="+", required=True)
    commands.add_parser("list-groups")
    for action in ("messages", "tasks"):
        commands.add_parser(action).add_argument("--group-id", required=True)
    post = commands.add_parser("post")
    for flag in ("group-id", "message-id", "content"):
        post.add_argument("--" + flag, required=True)
    for action in ("grant", "revoke"):
        grant = commands.add_parser(action)
        grant.add_argument("--from-agent-id", required=True)
        grant.add_argument("--to-agent-id", required=True)
    delegate = commands.add_parser("delegate")
    for flag in ("task-id", "group-id", "from-agent-id", "to-agent-id", "task"):
        delegate.add_argument("--" + flag, required=True)
    delegate.add_argument("--constraints", default="")
    delegate.add_argument("--expecting", default="")
    delegate.add_argument("--parent-task-id")
    handoff = commands.add_parser("handoff")
    for flag in ("task-id", "parent-task-id", "to-agent-id", "task"):
        handoff.add_argument("--" + flag, required=True)
    handoff.add_argument("--constraints", default="")
    handoff.add_argument("--expecting", default="")
    run = commands.add_parser("run")
    run.add_argument("--task-id", required=True)
    run.add_argument("--allow-core-turn", action="store_true")
    commands.add_parser("cancel").add_argument("--task-id", required=True)
    commands.add_parser("events").add_argument("--group-id")
    return parser


def _private_runtime(value):
    if not value.is_absolute():
        raise ValueError("collaboration_refused")
    path = value.resolve()
    if (path.is_relative_to(ROOT.resolve()) or len(path.parts) < 3
            or path == Path.home().resolve() or (path.exists() and not path.is_dir())):
        raise ValueError("collaboration_refused")
    return path


def _public(value, *, include_content):
    if type(value) is dict:
        return {key: _public(item, include_content=include_content)
                for key, item in value.items()
                if key != "claim_token" and (include_content or key not in _CONTENT_FIELDS)}
    if type(value) in (list, tuple):
        return [_public(item, include_content=include_content) for item in value]
    return value


def _execute(core, args, *, model_bindings=None):
    service = core.collaboration_for(
        OWNER, authorized=True, model_bindings=model_bindings,
        include_agent_memory=args.include_agent_memory,
    )
    action = args.command
    if action == "create-agent":
        return service.create_agent(agent_id=args.agent_id, name=args.name,
                                    role=args.role, model_ref=args.model_ref)
    if action == "list-agents":
        return service.list_agents()
    if action in {"pause-agent", "resume-agent"}:
        return service.set_agent_status(agent_id=args.agent_id,
                                        status="paused" if action == "pause-agent" else "active")
    if action == "create-group":
        return service.create_group(group_id=args.group_id, title=args.title,
                                    agent_ids=tuple(args.agents))
    if action == "list-groups":
        return service.list_groups()
    if action in {"messages", "tasks"}:
        return getattr(service, action)(group_id=args.group_id)
    if action == "post":
        return service.post_user_message(group_id=args.group_id, message_id=args.message_id,
                                          content=args.content)
    if action in {"grant", "revoke"}:
        return service.set_delegation_grant(from_agent_id=args.from_agent_id,
                                            to_agent_id=args.to_agent_id, allowed=action == "grant")
    if action == "delegate":
        return service.delegate(task_id=args.task_id, group_id=args.group_id,
                                from_agent_id=args.from_agent_id, to_agent_id=args.to_agent_id,
                                task=args.task, constraints=args.constraints,
                                expecting=args.expecting,
                                parent_task_id=args.parent_task_id)
    if action == "handoff":
        return service.handoff_task(
            task_id=args.task_id, parent_task_id=args.parent_task_id,
            to_agent_id=args.to_agent_id, task=args.task,
            constraints=args.constraints, expecting=args.expecting,
        )
    if action == "run":
        return service.run_task(task_id=args.task_id)
    if action == "cancel":
        return service.cancel(task_id=args.task_id)
    return service.events(group_id=args.group_id)


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
        if not args.authorized_local or (args.command == "run" and not args.allow_core_turn):
            raise ValueError("collaboration_refused")
        if args.native_tool_calls and (args.hermes_context or args.grounded_recall
                                       or args.bound_tool_progress):
            raise ValueError("collaboration_refused")
        runtime = _private_runtime(args.runtime_dir)
        model_bindings = None
        if args.model_binding:
            if args.command != "run" or not args.acknowledge_upstream_egress:
                raise ValueError("collaboration_refused")
            from apps.jarvis_console.collaboration_models import build_local_bindings

            model_bindings = build_local_bindings(
                bindings=args.model_binding, reports=args.report, endpoint=args.endpoint,
                binding_endpoints=args.binding_endpoint,
                binding_protocols=args.binding_protocol,
                upstream_egress_acknowledged=args.acknowledge_upstream_egress,
                timeout_seconds=args.timeout_seconds,
                temperature=args.temperature, top_p=args.top_p, max_tokens=args.max_tokens,
                native_tool_calls=args.native_tool_calls,
                hermes_context=args.hermes_context,
                grounded_recall=args.grounded_recall,
                bound_tool_progress=args.bound_tool_progress,
            )
        elif (args.endpoint is not None or args.binding_endpoint or args.binding_protocol
              or args.report
              or args.acknowledge_upstream_egress
              or args.include_agent_memory or args.timeout_seconds != 120
              or args.native_tool_calls or args.hermes_context or args.grounded_recall
              or args.bound_tool_progress
              or any(value is not None for value in (
                  args.temperature, args.top_p, args.max_tokens,
              ))):
            raise ValueError("collaboration_refused")
        # Import and initialize services only after local consent/path checks.
        from apps.jarvis_console.voice_pilot import _isolated_core

        result = _execute(_isolated_core(runtime), args, model_bindings=model_bindings)
        print(json.dumps({
            "schema_version": "jarvis-collaboration-cli-v1", "status": "ok",
            "authority": "none", "operator_authenticated": False,
            "content_included": args.include_content,
            "model_bindings_configured": model_bindings is not None,
            "model_profile_resolved": (type(result) is dict
                                       and result.get("model_ref_resolved") is True),
            **({"native_tool_calls_requested": True} if args.native_tool_calls else {}),
            **({"hermes_context_requested": True,
                **({"tool_output_protocol": "structured_json_with_hermes_replay"}
                   if not args.binding_protocol else {})}
               if args.hermes_context else {}),
            **({"grounded_recall_requested": True} if args.grounded_recall else {}),
            **({"bound_tool_progress_requested": True} if args.bound_tool_progress else {}),
            **({"binding_protocols_requested": True,
                "binding_protocol_override_count": len(args.binding_protocol)}
               if args.binding_protocol else {}),
            "data": _public(result, include_content=args.include_content),
        }, ensure_ascii=True, allow_nan=False))
        return 0
    except Exception:
        print('{"status":"refused","error_code":"collaboration_refused"}')
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
