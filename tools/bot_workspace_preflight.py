"""Read-only Windows preflight for isolated JARVIS bot workspaces."""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_MIB = 1024**2
_HOST_MEMORY_RESERVE_MIB = 2048
_HOST_DISK_RESERVE_MIB = 4096
_DOCKER_PIPE = "npipe:////./pipe/dockerDesktopLinuxEngine"
_ESTIMATES = {
    "linux_container": (512, 1024),
    "linux_desktop_container": (4096, 4096),
    "hyperv_vm": (2048, 8192),
    "virtualbox_vm": (2048, 8192),
}
_VM_BACKENDS = {"hyperv_vm", "virtualbox_vm"}
_KNOWN_EDITIONS = frozenset({
    "Core", "CoreSingleLanguage", "Professional", "ProfessionalN",
    "ProfessionalWorkstation", "ProfessionalEducation", "Enterprise", "EnterpriseN",
    "EnterpriseS", "Education", "EducationN",
})
_HYPERV_EDITIONS = _KNOWN_EDITIONS - {"Core", "CoreSingleLanguage"}


@dataclass(frozen=True)
class Host:
    edition: str | None
    available_memory_mib: int | None
    system_drive_free_mib: int | None
    docker_linux_engine: str
    hyperv_service_installed: bool | None
    virtualbox_installed: bool | None = None


def assess(host: Host, backend: str, concurrent_bots: int) -> dict[str, object]:
    """Estimate only this host's launch margin; never issue a dispatch or grant."""
    if backend not in _ESTIMATES or type(concurrent_bots) is not int:
        raise ValueError("invalid_workspace_request")
    if not 1 <= concurrent_bots <= 8:
        raise ValueError("invalid_workspace_request")
    per_bot_memory, per_bot_disk = _ESTIMATES[backend]
    required_memory = _HOST_MEMORY_RESERVE_MIB + per_bot_memory * concurrent_bots
    required_disk = _HOST_DISK_RESERVE_MIB + per_bot_disk * concurrent_bots
    reasons = []
    if backend not in _VM_BACKENDS:
        if host.docker_linux_engine != "available":
            reasons.append("docker_linux_engine_unconfirmed")
    elif backend == "virtualbox_vm":
        if host.virtualbox_installed is not True:
            reasons.append("virtualbox_installation_unconfirmed")
    elif host.edition not in _HYPERV_EDITIONS:
        reasons.append("hyperv_edition_unsupported_or_unknown")
    elif host.hyperv_service_installed is not True:
        reasons.append("hyperv_service_unconfirmed")
    for available, required, resource in (
        (host.available_memory_mib, required_memory, "ram"),
        (host.system_drive_free_mib, required_disk, "system_disk"),
    ):
        if available is None:
            reasons.append(resource + "_unknown")
        elif available < required:
            reasons.append(resource + "_below_estimate")
    observed = {
        "windows_edition": host.edition,
        "available_memory_mib": host.available_memory_mib,
        "system_drive_free_mib": host.system_drive_free_mib,
        "docker_linux_engine": host.docker_linux_engine,
        "hyperv_service_installed": host.hyperv_service_installed,
    }
    if backend == "virtualbox_vm":
        observed["virtualbox_installed"] = host.virtualbox_installed
    return {
        "schema_version": "jarvis-bot-workspace-preflight-v1",
        "status": "defer" if reasons else "candidate",
        "backend": backend,
        "concurrent_bots": concurrent_bots,
        "separate_guest_kernel": backend in _VM_BACKENDS,
        "reasons": reasons,
        "observed": observed,
        "estimates": {
            "available_memory_needed_mib": required_memory,
            "system_disk_needed_mib": required_disk,
        },
        "provisioning_performed": False,
        "authority": "none",
    }


class _MemoryInfo(ctypes.Structure):
    _fields_ = [
        ("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
        ("physical_total", ctypes.c_ulonglong), ("physical_free", ctypes.c_ulonglong),
        ("page_total", ctypes.c_ulonglong), ("page_free", ctypes.c_ulonglong),
        ("virtual_total", ctypes.c_ulonglong), ("virtual_free", ctypes.c_ulonglong),
        ("extended_virtual_free", ctypes.c_ulonglong),
    ]


def _available_ram():
    try:
        info = _MemoryInfo(length=ctypes.sizeof(_MemoryInfo))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(info)):
            return int(info.physical_free) // _MIB
    except (AttributeError, OSError):
        pass
    return None


def _docker_status(executable: Path) -> str:
    if not executable.is_file():
        return "cli_absent"
    # The explicit local pipe prevents selecting a remote Docker context.
    # Never launch the app/daemon, query images, use a registry or run a guest.
    env = {key: value for key, value in os.environ.items()
           if key.upper() not in {"DOCKER_CONTEXT", "DOCKER_HOST", "DOCKER_TLS",
                                  "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"}}
    try:
        completed = subprocess.run(
            [str(executable), "--host", _DOCKER_PIPE, "version", "--format", "{{.Server.Os}}"],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=5, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=env,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unreachable"
    if completed.returncode != 0:
        return "unreachable"
    return "available" if completed.stdout.strip() == b"linux" else "not_linux"


def _virtualbox_installed(programs: Path) -> bool | None:
    """Look for local installation files; never run them or inspect guests."""
    app = programs / "Oracle" / "VirtualBox"

    def reparse(info: os.stat_result) -> bool:
        return bool(
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        )

    try:
        # Check from the drive root down, before looking up the next component.
        for parent in (*reversed(app.parents), app):
            info = parent.lstat()
            if reparse(info) or not stat.S_ISDIR(info.st_mode):
                return None
        for name in ("VirtualBox.exe", "VBoxManage.exe"):
            info = (app / name).lstat()
            if reparse(info) or not stat.S_ISREG(info.st_mode):
                return False
    except FileNotFoundError:
        return False
    except OSError:
        return None
    return True


def _virtualbox_program_files(drive: str) -> Path | None:
    if re.fullmatch(r"[A-Za-z]:", drive) is None:
        return None
    try:
        # DRIVE_FIXED: do not probe a mapped share or removable volume.
        if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(drive + "\\")) != 3:
            return None
    except (AttributeError, OSError):
        return None
    programs = Path(os.environ.get("ProgramW6432") or os.environ.get(
        "ProgramFiles", drive + r"\Program Files",
    ))
    if not programs.is_absolute() or programs.drive.lower() != drive.lower():
        return None
    if ".." in programs.parts:
        return None
    return programs


def probe_windows(backend: str | None = None) -> Host:
    if sys.platform != "win32":
        return Host(None, None, None, "not_probed", None)
    import winreg

    edition = disk = hyperv = None
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion") as key:
            value, _ = winreg.QueryValueEx(key, "EditionID")
            edition = value if value in _KNOWN_EDITIONS else None
    except OSError:
        pass
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\vmms"):
            hyperv = True
    except FileNotFoundError:
        hyperv = False
    except OSError:
        pass
    drive = os.environ.get("SystemDrive", "")
    if backend == "virtualbox_vm":
        programs = _virtualbox_program_files(drive)
        if programs is None:
            return Host(edition, _available_ram(), None, "not_probed", hyperv)
        try:
            disk = shutil.disk_usage(drive + "\\").free // _MIB
        except OSError:
            pass
        return Host(edition, _available_ram(), disk, "not_probed", hyperv,
                    _virtualbox_installed(programs))
    if re.fullmatch(r"[A-Za-z]:", drive):
        try:
            disk = shutil.disk_usage(drive + "\\").free // _MIB
        except OSError:
            pass
    programs = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    docker = programs / "Docker" / "Docker" / "resources" / "bin" / "docker.exe"
    return Host(edition, _available_ram(), disk, _docker_status(docker), hyperv)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("backend", choices=tuple(_ESTIMATES))
    parser.add_argument("--concurrent-bots", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args(argv)
    print(json.dumps(assess(probe_windows(args.backend), args.backend, args.concurrent_bots),
                     sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
