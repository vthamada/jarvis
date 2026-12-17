"""Per-user, content-addressed releases. No system install, networking or data migration."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

WINDOWS = sys.platform == "win32"
START = "JARVIS.cmd" if WINDOWS else "jarvis"
SYSTEM_PYTHON = ("/usr/bin/python3" if Path("/usr/bin/python3").is_file()
                 else "/usr/local/bin/python3")
MANIFEST = "inventory.json"
KEY = r"[a-f0-9]{64}"


def plain(path, *, folder=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or not (stat.S_ISDIR if folder else stat.S_ISREG)(info.st_mode)):
        raise ValueError("unsafe path")


def inventory(root):
    plain(root, folder=True)
    result = {}

    def visit(directory):
        for path in directory.iterdir():
            if path.is_dir():
                plain(path, folder=True)
                visit(path)
            else:
                plain(path)
                key = path.relative_to(root).as_posix()
                if key != MANIFEST:
                    result[key] = hashlib.sha256(path.read_bytes()).hexdigest()

    visit(root)
    return result


def verify(root, expected=None):
    plain(root, folder=True)
    plain(root / MANIFEST)
    data = (root / MANIFEST).read_bytes()
    key = hashlib.sha256(data).hexdigest()
    system = "windows-x64" if WINDOWS else "linux"
    if expected is not None and expected != key:
        raise ValueError("release mismatch")
    if json.loads(data) != {"system": system, "files": inventory(root)}:
        raise ValueError("inventory mismatch")
    return key


def location():
    if WINDOWS:
        import ctypes

        buf = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 28, None, 0, buf):
            raise ValueError
        local = Path(buf.value)
        if local != Path.home() / "AppData/Local" or local.drive.startswith("\\\\"):
            raise ValueError
        for parent in (Path.home(), local.parent, local):
            plain(parent, folder=True)
        return local / "JarvisAlpha"
    if sys.platform != "linux" or not Path(SYSTEM_PYTHON).is_file():
        raise ValueError
    import pwd

    uid = os.getuid()
    home = Path(pwd.getpwuid(uid).pw_dir)
    if not uid or uid != os.geteuid() or home != Path.home() or home == Path("/"):
        raise ValueError
    for path in (*home.parents, home):
        plain(path, folder=True)
        info = path.stat()
        if info.st_uid not in (0, uid) or info.st_mode & 0o022:
            raise ValueError
    if home.stat().st_uid != uid:
        raise ValueError
    return home / ".jarvis-alpha"


def launcher(key, previous):
    if not re.fullmatch(KEY, key) or not re.fullmatch(KEY + "|-", previous):
        raise ValueError
    if WINDOWS:
        return (f"@rem {key} {previous}\r\n@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
                f'"%~dp0{key}\\python\\python.exe" -I -B -S -X utf8 '
                f'"%~dp0{key}\\manage.py" start {key}\r\n'
                'if errorlevel 1 (pause & exit /b 1)\r\n').encode("ascii")
    return (f'#!/bin/sh\n# {key} {previous}\nset -eu\n'
            f'cd -P "$(dirname -- "$0")/{key}"\n'
            f'exec {SYSTEM_PYTHON} -I -B -S -X utf8 ./manage.py start {key}\n').encode("ascii")


def active(base):
    current = base / START
    try:
        plain(current)
    except FileNotFoundError:
        return "-", "-"
    body = current.read_bytes()
    words = body.splitlines()[0 if WINDOWS else 1].decode("ascii").split()
    key, previous = words[1:]
    if body != launcher(key, previous):
        raise ValueError("unknown launcher")
    return key, previous


def execute(root, check=False):
    python = root / "python/python.exe" if WINDOWS else Path(SYSTEM_PYTHON)
    cmd = [str(python), "-I", "-B", "-S", "-X", "utf8", str(root / "entry.py")]
    if check:
        subprocess.run([*cmd, "--check"], cwd=root, check=True, timeout=60)
        return 0
    return subprocess.call(cmd, cwd=root)


def install(source, base, *, rollback=False):
    if not rollback:
        key = verify(source)
    base.mkdir(mode=0o700, exist_ok=True)
    plain(base, folder=True)
    if not WINDOWS and (base.stat().st_uid != os.getuid() or base.stat().st_mode & 0o077):
        raise ValueError
    lock = base / ".install-lock"
    lock.mkdir()
    try:
        current, previous = active(base)
        if rollback:
            if previous == "-":
                raise ValueError("no previous version")
            key = previous
        release = base / key
        with tempfile.TemporaryDirectory(dir=base) as stage:
            if not rollback and not os.path.lexists(release):
                copy = Path(stage) / "release"
                shutil.copytree(source, copy, symlinks=True)
                verify(copy, key)
                copy.rename(release)
            verify(release, key)
            execute(release, check=True)
            verify(release, key)
            if current != key:
                candidate = Path(stage) / START
                candidate.write_bytes(launcher(key, current))
                if not WINDOWS:
                    candidate.chmod(0o700)
                os.replace(candidate, base / START)
    finally:
        lock.rmdir()
    return base / START


def main(args):
    if sys.version_info < (3, 11):
        sys.exit("Python 3.11+ necessário.")
    root = Path(__file__).resolve().parent
    if args == ["verify"]:
        print("Inventário conferido:", verify(root))
        return execute(root, check=True)
    if args == ["open"]:
        base = location()
        plain(base, folder=True)
        key, _ = active(base)
        if key == "-":
            sys.exit("Execute Instalar primeiro.")
        verify(base / key, key)
        return execute(base / key)
    if len(args) == 2 and args[0] == "start":
        verify(root, args[1])
        return execute(root)
    if args not in (["install"], ["rollback"]):
        return 2
    path = install(root, location(), rollback=args == ["rollback"])
    print("Pronto. Para abrir o JARVIS:", path)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv[1:]))
    except (OSError, ValueError, IndexError, subprocess.SubprocessError, KeyboardInterrupt):
        sys.exit("Operação interrompida. Confira integridade, versão, pasta e uso concorrente.")
