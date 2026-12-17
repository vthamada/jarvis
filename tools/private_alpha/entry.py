"""Local-only first run. The installer invokes check in a clean interpreter."""
from __future__ import annotations

import sys
from pathlib import Path


def check():
    from apps.jarvis_console.bootstrap import ROOT, ensure_src_paths

    ensure_src_paths()
    from knowledge_service.service import DEFAULT_CORPUS_PATH, DEFAULT_DOMAIN_REGISTRY_PATH

    from apps.jarvis_api import __main__, analysis_service, local_server
    from apps.jarvis_console.launch_jarvis import build_args

    if not all((local_server.create_server, analysis_service.AnalysisService, __main__.main)):
        raise ValueError
    assets = [local_server.ASSET_ROOT / name for name, _ in local_server.ASSETS.values()]
    for path in (DEFAULT_CORPUS_PATH, DEFAULT_DOMAIN_REGISTRY_PATH, *assets):
        if not path.is_file() or not path.stat().st_size:
            raise ValueError
    examples = ROOT / "apps/jarvis_console/examples"
    for name in ("recebimento.txt", "saida.txt"):
        (examples / name).read_text(encoding="utf-8")
    build_args(["--chat", "qwen", "--adaptive-groups"], private=ROOT, examples=examples)
    print("JARVIS · Core, interface e exemplos disponíveis. Modelo não consultado.")


def welcome():
    from apps.jarvis_console import launch_jarvis

    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise ValueError
    print("JARVIS   /   Alpha privada     01   ·   Motor local")
    print("Use um computador pessoal e um modelo já instalado. Sem login ou download.")
    print("1   Ollama      qwen3:4b-instruct · Q4_K_M · contexto 4096")
    print("2   LM Studio   escolher entre os modelos carregados no servidor local")
    print("3   Conhecer os limites sem iniciar o modelo ou serviço")
    choice = input("Escolha 1, 2 ou 3. Enter para sair: ").strip()
    if not choice:
        return 0
    if choice not in ("1", "2", "3"):
        raise ValueError
    args = ["--chat", "qwen", "--adaptive-groups"]
    if choice == "2":
        from apps.jarvis_console.bootstrap import ensure_src_paths

        ensure_src_paths()
        from apps.jarvis_console.studio_picker import select_model

        args = ["--chat", "studio", "--studio=" + select_model(), "--adaptive-groups"]
    print("\n02   ·   Privacidade")
    print("Só dados fictícios. Histórico nesta conta do computador, separado do JARVIS diário.")
    print("Use apenas servidor sem encaminhamento externo. Não compartilhe o código de pareamento.")
    if choice != "3":
        print("\n03   ·   Depois de confirmar, abra o endereço local exibido no navegador.")
        print("Digite o código uma vez. Experimente: 'Meu projeto fictício se chama Ipê.'")
        args.append("--run")
    return launch_jarvis.main(args, private_alpha=True)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    if sys.argv[1:] == ["--check"]:
        check()
    elif len(sys.argv) == 1:
        try:
            raise SystemExit(welcome())
        except (ValueError, OSError, EOFError, KeyboardInterrupt):
            sys.exit("Configuração interrompida. Confira o terminal e o servidor local.")
    else:
        sys.exit(2)
