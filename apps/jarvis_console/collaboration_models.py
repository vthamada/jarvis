"""Explicit numeric-loopback bindings; profile text never selects a destination.

Construction performs no network, file read, account access, discovery, startup
or model download. Local HTTP may forward data upstream; consent is required.
"""

from __future__ import annotations

from pathlib import Path

from apps.jarvis_console.bootstrap import ensure_src_paths


def build_local_bindings(*, bindings, reports, endpoint, binding_endpoints=None,
                         binding_protocols=None,
                         upstream_egress_acknowledged=False, timeout_seconds=120,
                         temperature=None, top_p=None, max_tokens=None,
                         native_tool_calls=False, hermes_context=False, grounded_recall=False,
                         bound_tool_progress=False):
    """Build host-only aliases over the existing provider and read-only adapter."""
    try:
        if (upstream_egress_acknowledged is not True
                or type(bindings) is not list or not 1 <= len(bindings) <= 8
                or type(reports) is not list or not 1 <= len(reports) <= 3
                or type(native_tool_calls) is not bool
                or type(hermes_context) is not bool
                or type(grounded_recall) is not bool
                or type(bound_tool_progress) is not bool
                or (bound_tool_progress and native_tool_calls)
                or (native_tool_calls and (hermes_context or grounded_recall))):
            raise ValueError
        selected = {}
        for item in bindings:
            if type(item) is not str or "=" not in item:
                raise ValueError
            alias, model = item.split("=", 1)
            if (not 1 <= len(alias) <= 160 or alias in selected
                    or any(not 33 <= ord(char) <= 126 for char in alias)):
                raise ValueError
            selected[alias] = model
        destinations = {}
        if binding_endpoints is not None:
            if type(binding_endpoints) is not list or len(binding_endpoints) > len(selected):
                raise ValueError
            for item in binding_endpoints:
                if type(item) is not str or "=" not in item:
                    raise ValueError
                alias, destination = item.split("=", 1)
                if alias not in selected or alias in destinations:
                    raise ValueError
                destinations[alias] = destination
        if endpoint is None and any(alias not in destinations for alias in selected):
            raise ValueError
        fallback = ("native_tools" if native_tool_calls else
                    "hermes_replay" if hermes_context else "structured_json")
        protocols = {}
        if binding_protocols is not None:
            if type(binding_protocols) is not list or len(binding_protocols) > len(selected):
                raise ValueError
            for item in binding_protocols:
                if type(item) is not str or "=" not in item:
                    raise ValueError
                alias, protocol = item.split("=", 1)
                if (alias not in selected or alias in protocols or protocol not in {
                        "structured_json", "native_tools", "hermes_replay"}):
                    raise ValueError
                protocols[alias] = protocol
        modes = {alias: protocols.get(alias, fallback) for alias in selected}
        if (grounded_recall or bound_tool_progress) and "native_tools" in modes.values():
            raise ValueError
        sources = {}
        for item in reports:
            if type(item) is not str or "=" not in item:
                raise ValueError
            identity, path = item.split("=", 1)
            if identity in sources:
                raise ValueError
            sources[identity] = Path(path)
        ensure_src_paths()
        from inference_service.chat_completions_provider import ChatCompletionsInferenceProvider
        from inference_service.local_chat_transport import LocalChatHttpTransport
        from orchestrator_service.model_tool_loop import ModelToolLoopConfig

        from apps.jarvis_console.local_model_tool_loop_cli import _host_selection

        # Validate all supplied destinations, including an overridden fallback.
        # This constructor is lexical/inert: no sockets, DNS, files or accounts.
        for destination in ([endpoint] if endpoint is not None else []) + list(
                destinations.values()):
            LocalChatHttpTransport(endpoint=destination, native_tool_calls=native_tool_calls)
        result = {}
        for alias, model in selected.items():
            use_native = modes[alias] == "native_tools"
            use_replay = modes[alias] == "hermes_replay"
            transport, reader = _host_selection(
                reports=sources, endpoint=destinations.get(alias, endpoint), model=model,
                session_id="collaboration-host-binding", authorized=True, confirmed=True,
                reports_confirmed=True, upstream_egress_acknowledged=True,
                timeout_seconds=timeout_seconds, include_content=False,
                native_tool_calls=use_native,
                bound_tool_progress=bound_tool_progress,
            )
            port = ChatCompletionsInferenceProvider(
                model=model, transport=transport, evidence_mode="live",
                structured_tool_output=not use_native, native_tool_calls=use_native,
                hermes_context=use_replay,
                bound_tool_progress=bound_tool_progress,
                temperature=temperature, top_p=top_p, max_tokens=max_tokens,
            )
            result[alias] = ModelToolLoopConfig(
                port=port, model=model, reader=reader, expected_provider_id=port.provider_id,
                expected_evidence_mode="live", timeout_seconds=timeout_seconds,
                grounded_recall=grounded_recall,
            )
        return result
    except Exception:
        raise ValueError("collaboration_refused") from None
