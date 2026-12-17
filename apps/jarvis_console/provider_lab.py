"""Operator-only provider inventory, selection and synthetic harness trial."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
from pathlib import Path

from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths
from apps.jarvis_console.provider_trial import reports, trial

# The ordering is a policy, not a quality or speed ranking.
MODELS = {"qwen": "qwen3:4b-instruct", "codex": "gpt-6.1-sol",
          "antigravity": None, "claude": None}
CHANNELS = {"qwen": "Ollama · loopback", "codex": "ChatGPT · App Server",
            "antigravity": "Google · ACP", "claude": "Claude Code · CLI"}


def _matches(path, hashes):
    if path is None:
        return False
    try:
        with Path(path).open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() in hashes
    except OSError:
        return False


def inventory():
    from inference_service import codex_native_app_server_transport as native

    from apps.jarvis_console.bridge_profile import BRIDGES

    agy = BRIDGES["antigravity"]
    return {
        "qwen": bool(shutil.which("ollama")),
        "codex": _matches(shutil.which("codex.exe"),
                          {native.CLI_SHA256, *native._REVIEWED_NATIVE_PATCH_SHA256}),
        "antigravity": _matches(agy.discover(), {agy.CLI_SHA256}),
        "claude": BRIDGES["claude"].discover() is not None,
    }


def choose(detected, allowed, *, subscriptions=False, capability="reports"):
    for name in MODELS:
        if name not in allowed or not detected.get(name):
            continue
        if name != "qwen" and subscriptions is not True:
            continue
        if capability == "acp" and name == "antigravity":
            return name
        if capability == "native" and name == "codex":
            return name
        if capability in ("reports", "dialogue"):
            return name
    return None


def create_profile(name, options, files, out):
    if name == "qwen":
        from apps.jarvis_api.local_conversation_profile import LocalConversationProfile

        return LocalConversationProfile(
            authorized=True, reports=files, timeout_seconds=85, max_application_turns=6,
            include_canonical_history=True, acknowledge_upstream_egress=True)
    if not options.subscription or options.confirm != name:
        raise ValueError("subscription_not_confirmed")
    if name == "codex":
        from apps.jarvis_api.native_conversation_profile import (
            NativeConversationProfile,
            load_native_conversation_profile,
        )

        prior = load_native_conversation_profile(options.profile, ROOT)
        if (prior.interaction_scope != "dialogue_tools" or not prior.group_history_enabled
                or prior._maximum < 6 or prior.timeout_seconds < 85):
            raise ValueError("profile_scope")
        binary, profile, _, catalog = prior._paths
        return NativeConversationProfile(
            authorized=True, model=prior.model, executable=binary, profile_dir=profile,
            runtime_parent=out, model_catalog=catalog, account_binding_sha256=prior._account,
            reports=files, timeout_seconds=85, max_application_turns=6,
            include_canonical_history=True, interaction_scope="dialogue_tools",
            acknowledge_upstream_egress=True, acknowledge_native_internal_requests=True)
    from apps.jarvis_console.bridge_profile import BridgeProfile

    return BridgeProfile(name, options.model, files, authorized=True, subscription_confirmed=True)


def _check_session(name, detected):
    """Explicit, ephemeral CLI check. Does not select or activate a chat profile."""
    from apps.jarvis_console.bridge_profile import BRIDGES

    bridge = BRIDGES[name]
    if not detected.get(name):
        print("CLI ausente ou versão não revisada.")
        return 1
    try:
        result = bridge.run(
            executable=bridge.discover(), prompt="probe", model=None, timeout_seconds=25,
            cancellation=None, authorized=True, subscription_confirmed=True, probe_only=True)
        if name == "claude" and result == {"status": "subscription_verified"}:
            print("Claude Code: assinatura reconhecida. Modelo e saldo não verificados.")
            return 0
        if (name == "antigravity" and result.get("status") == "session_created"
                and re.fullmatch(r"[A-Za-z0-9._-]{1,96}", result.get("model", ""))):
            print("Antigravity: sessão ACP criada. Modelo anunciado:", result["model"])
            print("A assinatura, o saldo e a disponibilidade de inferência não foram testados.")
            return 0
    except bridge.BridgeError as exc:
        if exc.code in ("auth_required", "claude_subscription_unverified"):
            print("Sessão ou assinatura não confirmada. Confira no aplicativo oficial.")
            return 1
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    print("Verificação inconclusiva. Nenhuma troca de provedor.")
    return 1


def main(argv=None):
    ensure_src_paths()
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--allow", action="append", choices=MODELS, default=[])
    parser.add_argument("--check-session", choices=("antigravity", "claude"),
                        help="One CLI check only, no prompt, no login or automatic retry")
    parser.add_argument("--capability", choices=("reports", "dialogue", "acp", "native"),
                        default="reports")
    parser.add_argument("--subscription", action="store_true",
                        help="Allow egress and internal requests; personal account only, "
                             "no keys, other logins, managed profile or usage credits.")
    parser.add_argument("--confirm", choices=MODELS,
                        help="Authorize up to six synthetic turns with this exact engine.")
    parser.add_argument("--output", type=Path, help="New absolute private directory")
    parser.add_argument("--model", help="Canonical model ID for Claude Code or Antigravity")
    parser.add_argument("--profile", type=Path, help="Approved Codex v3 host configuration")
    parser.add_argument("--conventional", action="store_true")
    parser.add_argument("--panel", type=Path, help="Export offline HTML; no activation")
    parser.add_argument("--result", action="append", type=Path, default=[])
    options = parser.parse_args(argv)
    detected = inventory()
    if options.check_session:
        if (not options.subscription or options.allow != [options.check_session]
                or options.confirm or options.output or options.model or options.profile
                or options.panel or options.result or options.conventional
                or options.capability != "reports"):
            parser.error("Use apenas --check-session NOME --allow NOME --subscription.")
        return _check_session(options.check_session, detected)
    if options.panel or options.result:
        from apps.jarvis_console.provider_panel import render

        if options.confirm or not options.panel or options.panel.suffix != ".html":
            parser.error("Painel somente leitura: informe um HTML novo, sem --confirm.")
        try:
            html = render(detected, options.result)
            with options.panel.open("x", encoding="utf-8") as stream:
                stream.write(html)
        except (OSError, ValueError, KeyError, TypeError):
            parser.error("Destino ocupado ou resultados inválidos.")
        return 0
    selected = choose(detected, options.allow, subscriptions=options.subscription,
                      capability=options.capability)
    if not options.confirm:
        for name, installed in detected.items():
            print(name, CHANNELS[name], MODELS[name] or "ID a confirmar",
                  "CLI detectada" if installed else "ausente ou não revisada", sep=" | ")
        print("Sem consulta a contas, cotas ou modelos. Seleção:", selected or "nenhuma")
        return 0
    if (not selected or options.confirm != selected or not options.output
            or not options.output.is_absolute()
            or bool(options.model) != (MODELS[selected] is None)
            or bool(options.profile) != (selected == "codex")):
        parser.error("Confirme o motor selecionado, destino novo e modelo ou perfil aplicável.")
    try:
        out = options.output.resolve()
        if (out.is_relative_to(ROOT) or out.drive.startswith("\\\\")
                or any(part.casefold().startswith("onedrive") for part in out.parts)):
            raise ValueError("invalid_directory")
        out.mkdir(mode=0o700)
        profile = create_profile(selected, options, reports(out), out)
        with (out / "summary.jsonl").open("x", encoding="ascii") as stream:
            for row in trial(out, profile, adaptive=not options.conventional):
                print(json.dumps(row, ensure_ascii=True), file=stream, flush=True)
                print(row["case"], row["status"], row["controls"], row["elapsed_ms"])
                if not row["controls"]:
                    return 2
    except Exception:
        print("Prova interrompida. Verifique pasta, versão, conta, modelo e recibos.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
