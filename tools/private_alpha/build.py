"""Offline build of the private local-model trial. No provider or profile discovery."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import stat
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# Official python-3.14.11-embed-amd64.zip. Pass the original ZIP, not an installed tree.
PYTHON_SHA = "52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
CONSOLE = (
    "__init__ bootstrap conversation_export launch_jarvis linux_start local_start_check "
    "review_input runtime studio_picker voice_pilot job_activity_cli job_inspect_cli persistent_tts"
).split()
ASSETS = [
    "apps/__init__.py",
    "apps/jarvis_console/examples/recebimento.txt",
    "apps/jarvis_console/examples/saida.txt",
    "knowledge/curated/domain_registry.json",
    "knowledge/curated/v1_corpus.json",
    "knowledge/curated/domain_onboarding_baseline.json",
    "apps/jarvis_openmausbot/NOTICE",
    "apps/jarvis_openmausbot/LICENSE",
    "apps/jarvis_openmausbot/PROVENANCE.md",
]
# The paired UI imports the panel, but the optional Docker lab is not distributed.
BROWSER_LAB_ONLY = {
    "apps/jarvis_api/browser_delegation.py",
    "services/job-service/src/job_service/browser_missions.py",
}
PATTERNS = (
    "engines/*/src/**/*.py", "services/*/src/**/*.py", "shared/**/*.py",
    "evolution/evolution-lab/src/**/*.py", "apps/jarvis_api/*.py",
    "apps/jarvis_voice/*.py", "apps/jarvis_voice_lab/*.py", "apps/jarvis_openmausbot/*.py",
    "apps/jarvis_web/*.mjs", "apps/jarvis_web/*.css", "apps/jarvis_web/live-index.html",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def sources(root):
    names = {*ASSETS, *(f"apps/jarvis_console/{item}.py" for item in CONSOLE)}
    for pattern in PATTERNS:
        for path in root.glob(pattern):
            rel = path.relative_to(root)
            if (not any(p.startswith((".", "test_", "__pycache__")) or p == "tests"
                        for p in rel.parts)
                    and rel.as_posix() not in BROWSER_LAB_ONLY
                    and path.name not in ("codex_native_app_server_transport.py",
                                          "codex_native_provider.py")):
                names.add(rel.as_posix())
    return sorted(names)


def source_bytes(root, name):
    path = root / name
    if (path.resolve(strict=True) != path or not path.is_file()
            or getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("not a regular source")
    data = path.read_bytes()
    if any(marker in data.lower() for marker in (
        b"users\\vtham", b"users/vtham", b"-----begin private key-----"
    )):
        raise ValueError("local material in " + name)
    return data


def contents(root, embed):
    # A new file, even in an allowed directory, requires review before inclusion.
    names = (HERE / "files.txt").read_text(encoding="utf-8").splitlines()
    if sources(root) != names:
        raise ValueError("review source inventory before building")
    files = {name: source_bytes(root, name) for name in names}
    for script in ("entry.py", "manage.py"):
        files[script] = source_bytes(HERE, script)
    if embed is not None:
        raw = embed.read_bytes()
        if sha(raw) != PYTHON_SHA:
            raise ValueError("unexpected Python runtime")
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            for name in archive.namelist():
                files["python/" + name] = archive.read(name)
    return files


def wrappers(windows):
    for caption, action in (("Instalar", "install"), ("Abrir", "open"), ("Verificar", "verify"),
                            ("Restaurar", "rollback")):
        if windows:
            yield caption + ".cmd", (
                '@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
                '"%~dp0app\\python\\python.exe" -I -B -S -X utf8 '
                f'"%~dp0app\\manage.py" {action}\r\n'
                'if errorlevel 1 (pause & exit /b 1)\r\npause\r\n'
            ).encode()
        else:
            yield caption.lower() + ".sh", (
                '#!/bin/sh\nset -eu\ncd -P "$(dirname -- "$0")"\n'
                'py=/usr/bin/python3\n[ -x "$py" ] || py=/usr/local/bin/python3\n'
                '[ -x "$py" ] || { echo "Instale Python 3.11+."; exit 1; }\n'
                '"$py" -I -B -S -c "import sqlite3" 2>/dev/null || '
                '{ echo "Confira o SQLite do Python (Arch: python e sqlite)."; exit 1; }\n'
                f'exec "$py" -I -B -S -X utf8 ./app/manage.py {action}\n'
            ).encode()


def build(output, embed=None):
    windows = embed is not None
    system = "windows-x64" if windows else "linux"
    files = contents(ROOT, embed)
    manifest = {"system": system, "files": {k: sha(v) for k, v in files.items()}}
    files["inventory.json"] = json.dumps(manifest, sort_keys=True).encode()
    entries = {"app/" + k: v for k, v in files.items()}
    entries.update(wrappers(windows))
    entries["LEIA-ME.txt"] = (HERE / "LEIA-ME.txt").read_bytes()
    with zipfile.ZipFile(output, "x") as z:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo("JARVIS-Alpha/" + name)
            info.create_system = 3
            info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
            z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return sha(output.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--windows-embed", type=Path, help="Omit for Linux")
    options = parser.parse_args()
    print(build(options.output, options.windows_embed))
