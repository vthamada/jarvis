"""Interactive operator entry point. Never read accounts or start services in preview."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths

_SOURCES = (("documentation", "recebimento.txt"), ("observability", "saida.txt"))


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError


def _parse(argv):
    parser = _Parser(allow_abbrev=False, description="JARVIS · prévia sem iniciar serviços",
                     epilog="Menu interativo: --menu [--adaptive-groups] [--run]. "
                            "Sem --run, apenas prévia.")
    parser.add_argument("--chat", choices=["qwen", "codex", "studio"], action="append")
    parser.add_argument("--studio", action="append", metavar="MODEL_ID")
    parser.add_argument("--adaptive-groups", action="count", default=0,
                        help="Perguntas iniciais a um agente do grupo podem usar os relatórios "
                             "dele. Com Codex A, exige também --adaptive e perfil v3.")
    for flag in ("--second", "--qwen-agents", "--web-login", "--adaptive", "--run"):
        parser.add_argument(flag, action="count", default=0)
    args = parser.parse_args(argv)
    if any((len(v) if isinstance(v, list) else v or 0) > 1 for v in vars(args).values()):
        raise ValueError
    args.chat = (args.chat or ["qwen"])[0]
    if ((args.chat == "qwen" and args.qwen_agents)
            or (args.chat == "studio" and not args.studio)
            or (args.chat == "codex" and args.adaptive_groups and not args.adaptive)
            or (args.chat != "codex" and args.web_login and not args.second)):
        raise ValueError
    if args.studio:
        ensure_src_paths()
        from apps.jarvis_api.local_conversation_profile import studio_label

        args.studio = args.studio[0]
        studio_label(args.studio)
    return args


def _local_app_data():
    """Read current-user Local AppData. Linux uses a separate account resolver."""
    import ctypes

    if sys.platform == "linux":
        return None
    if sys.platform != "win32":
        raise ValueError
    path = ctypes.create_unicode_buffer(260)
    # CSIDL_LOCAL_APPDATA without CSIDL_FLAG_CREATE; use the current user token.
    if ctypes.WinDLL("shell32").SHGetFolderPathW(None, 0x001C, None, 0, path) != 0:
        raise ValueError
    return Path(path.value)


def _private(options):
    ensure_src_paths()
    home = Path.home()
    if options.chat == "codex" or options.second:
        from inference_service.codex_native_app_server_transport import native_profile_path

        private = native_profile_path().parent
    else:
        local = _local_app_data()
        if local is None and sys.platform == "linux":
            from apps.jarvis_console.linux_start import private_directory

            private = private_directory()
        else:
            if (local != home / "AppData" / "Local" or home == Path(home.anchor)
                    or local.drive.startswith("\\\\") or ".." in local.parts):
                raise ValueError
            private = local / "JarvisPrivate"

    if (not private.is_absolute() or not private.is_relative_to(home)
            or any(p.casefold().startswith("onedrive") for p in private.parts)):
        raise ValueError
    return private


def _has_qwen(options):
    return options.chat == "qwen" or options.qwen_agents


def build_args(argv, *, private, examples):
    return _compose(_parse(argv), private, examples)


def _compose(options, private, examples):
    args = ["--authorized", "--agent-profiles",
            "--conversation-workspace", str(private / "start-workspaces")]
    if options.chat == "qwen":
        args.append("--enable-local-dialogue")
    elif options.chat == "studio":
        args.append("--enable-lmstudio-dialogue")
    else:
        args.extend(["--enable-native-conversation", "--native-conversation-profile",
                     str(private / "conversation-v2.json")])
    if options.chat in ("qwen", "studio") or options.adaptive:
        args.extend(["--enable-adaptive-dialogue", "--enable-adaptive-agents"])
    if options.adaptive_groups:
        args.append("--enable-adaptive-groups")
    if options.second:
        args.extend(["--native-agent-profile", str(private / "agent" / "conversation-v2.json"),
                     "--acknowledge-native-agent-egress"])
    if options.web_login:
        args.append("--enable-native-accounts")
    if _has_qwen(options):
        args.append("--enable-local-agents")
    if options.studio:
        args.extend(["--lmstudio-agent-model", options.studio])
    for enabled, name in ((_has_qwen(options), "local"), (options.studio, "lmstudio")):
        if enabled:
            args.extend([f"--{name}-turns", "6", f"--acknowledge-{name}-egress"])
            for resource, file in _SOURCES:
                args.extend([f"--{name}-report", resource, str(examples / file)])
    return args


def _show(options):
    labels = {"qwen": "Qwen local", "codex": "Codex A", "studio": "LM Studio"}
    print("JARVIS · Conversa: " + labels[options.chat])
    if options.second:
        print("Agentes: Codex B em ambiente isolado.")
    if _has_qwen(options):
        print("Qwen / Ollama: até 6 chamadas compartilhadas, dois exemplos locais.")
    if options.studio:
        shared = " compartilhadas" if options.chat == "studio" else ""
        print(f"LM Studio: {options.studio} · até 6 chamadas{shared}, dois exemplos locais.")
    if options.web_login:
        print("Login Web: o navegador pareado pode pedir consulta ou entrada no host.")
    if options.chat == "codex" or options.second:
        print("Codex: somente perfis vinculados. Pode usar a assinatura e fazer pedidos")
        print("internos adicionais. Saldo e acesso ao modelo não foram consultados.")
    if options.adaptive or options.chat in ("qwen", "studio"):
        print("Modo adaptativo para conversa pessoal e agentes privados.")
    if options.adaptive_groups:
        print("Grupos adaptativos: perguntas iniciais para um único agente podem usar "
              "os relatórios autorizados desse agente.")
    print("O pareamento dá acesso ao histórico desta equipe. Contexto, respostas de")
    print("colegas e fontes permitidas podem seguir para os provedores escolhidos,")
    print("inclusive por encaminhamento de servidores locais. Use dados sintéticos.")


def review(personal, local, second, studio):
    """Review loaded profiles once. Scope history by destination, not login availability."""
    keys = []
    chat = "chat-studio" if studio is personal else "chat"
    labels = {"chat": "Pessoal", "chat-studio": "Pessoal · LM Studio", "ollama": "Qwen",
              "agent": "Codex B", "studio": "LM Studio"}
    for slot, profile in ((chat, personal), ("ollama", local), ("agent", second),
                          ("studio", studio)):
        if profile is None or slot in ("ollama", "studio") and profile is personal:
            continue
        state, remaining = profile.agent_availability()
        if state != "configured":
            raise ValueError
        history = "off"
        if profile.group_history_enabled:
            history = "lexical" if getattr(profile, "_lexical", False) else "recent"
        resources = tuple(sorted(profile.resource_ids))
        keys.append((slot, profile.model, getattr(profile, "_account", None),
                     profile.interaction_scope, history, resources))
        memory = {"off": "desligado", "recent": "recente", "lexical": "lexical"}[history]
        print(f"{labels[slot]}: {profile.model} · {remaining} turno(s) de aplicação; "
              f"histórico: {memory}; "
              f"fontes: {', '.join(resources) or 'nenhuma'}.")
    print("Confirme uma NOVA sessão com esses limites e a pasta privada exclusiva.")
    print("Não use autorizações de provas encerradas. Ctrl+C para cancelar ou encerrar.")
    if input("Para iniciar e aceitar o encaminhamento informado, digite INICIAR: ") != "INICIAR":
        return None
    return hashlib.sha256(json.dumps(keys).encode("ascii")).hexdigest()


def _check_qwen():
    from apps.jarvis_console.local_start_check import require_qwen

    require_qwen()


def _menu(run):
    picked = False

    def yes(question):
        answer = input(question + " [s/N] ").strip().casefold()
        if answer not in ("s", "n", ""):
            raise ValueError
        return answer == "s"

    def add_studio():
        nonlocal picked
        hint = " ou ? para consultar os carregados" if run else ""
        model = input(f"ID público local{hint} (nunca uma chave): ").strip()
        if model == "?" and run:
            from apps.jarvis_console.studio_picker import select_model

            model, picked = select_model(), True
        args.append("--studio=" + model)

    print("JARVIS · 1. Qwen local    2. Codex A vinculado    3. LM Studio")
    chat = {"1": "qwen", "2": "codex", "3": "studio"}[input("Conversa pessoal [1/2/3]: ").strip()]
    args = ["--chat", chat]
    if chat == "studio":
        add_studio()
    if chat == "codex" and yes("Usar o modo adaptativo? Exige perfil com relatórios (v3)."):
        args.append("--adaptive")
    if chat != "qwen" and yes("Incluir também Qwen nos agentes?"):
        args.append("--qwen-agents")
    if yes("Incluir o perfil Codex B vinculado para agentes?"):
        args.append("--second")
    if chat != "studio" and yes("Incluir LM Studio nos agentes?"):
        add_studio()
    if (chat == "codex" or "--second" in args) and yes("Habilitar login pela Web pareada?"):
        args.append("--web-login")
    return args + (["--run"] if run else []), picked


def main(argv=None, *, private_alpha=False):
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        if type(private_alpha) is not bool or (private_alpha and "--menu" in argv):
            raise ValueError
        picked = False
        if argv in (["--menu"], ["--menu", "--run"], ["--menu", "--adaptive-groups"],
                    ["--menu", "--adaptive-groups", "--run"]):
            if "--run" in argv and (not sys.stdin.isatty() or not sys.stdout.isatty()):
                raise ValueError
            groups = "--adaptive-groups" in argv
            argv, picked = _menu("--run" in argv)
            if groups:
                argv.append("--adaptive-groups")
        options = _parse(argv)
        if private_alpha:
            if options.chat == "codex" or options.second or options.web_login:
                raise ValueError
            picked = bool(options.studio)
        _show(options)
        if private_alpha:
            print("Alpha privada · histórico isolado da configuração habitual.")
        if not options.run:
            if private_alpha:
                print("Prévia sem conexão. Reabra o assistente e escolha 1 ou 2 para iniciar.")
                return 0
            print("Prévia. Nenhuma conta ou serviço consultado. Para escolher: --menu.")
            print("Para revisar os perfis e confirmar no terminal, acrescente --run.")
            return 0
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise ValueError
        private = _private(options)
        workspace = private / "alpha-v1" if private_alpha else private
        args = _compose(options, workspace, ROOT / "apps" / "jarvis_console" / "examples")

        def confirm(*profiles):
            suffix = review(*profiles)
            if suffix and _has_qwen(options):
                _check_qwen()
            if suffix and picked:
                from apps.jarvis_console.studio_picker import loaded_models

                if options.studio not in loaded_models():
                    print("O modelo escolhido não está mais disponível.", file=sys.stderr)
                    raise ValueError
            if suffix and sys.platform == "linux":
                from apps.jarvis_console.linux_start import private_directory

                private_directory(prepare=private)
            return suffix

        from apps.jarvis_api import __main__ as api

        return api.main(args, review_workspace=confirm)
    except (Exception, KeyboardInterrupt):
        print("Início recusado. Confira as opções, pasta privada e terminal.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
