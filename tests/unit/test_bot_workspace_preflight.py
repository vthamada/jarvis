import json
import subprocess
from types import SimpleNamespace

import pytest

from tools import bot_workspace_preflight as preflight


def test_docker_is_not_a_vm_and_cannot_authorize_dispatch():
    host = preflight.Host("CoreSingleLanguage", 5000, 8000, "available", False)
    plan = preflight.assess(host, "linux_container", 2)
    assert plan["status"] == "candidate" and plan["reasons"] == []
    assert plan["separate_guest_kernel"] is False
    assert plan["authority"] == "none" and plan["provisioning_performed"] is False
    vm = preflight.assess(host, "hyperv_vm", 1)
    assert vm["status"] == "defer"
    assert "hyperv_edition_unsupported_or_unknown" in vm["reasons"]


def test_report_low_resources_even_if_wsl_hypervisor_exists():
    plan = preflight.assess(
        preflight.Host("CoreSingleLanguage", 750, 2200, "unreachable", False),
        "linux_container", 2,
    )
    assert plan["status"] == "defer"
    assert plan["estimates"]["available_memory_needed_mib"] == 3072
    assert plan["estimates"]["system_disk_needed_mib"] == 6144
    assert set(plan["reasons"]) == {
        "docker_linux_engine_unconfirmed", "ram_below_estimate", "system_disk_below_estimate",
    }


def test_two_desktops_cannot_use_the_smaller_headless_estimate():
    host = preflight.Host("CoreSingleLanguage", 6144, 16384, "available", False)
    assert preflight.assess(host, "linux_container", 2)["status"] == "candidate"
    desktops = preflight.assess(host, "linux_desktop_container", 2)
    assert desktops["status"] == "defer" and desktops["reasons"] == ["ram_below_estimate"]
    assert desktops["estimates"]["available_memory_needed_mib"] == 10240
    assert not desktops["separate_guest_kernel"]


def test_unknown_evidence_and_vm_service_are_fail_closed():
    host = preflight.Host("Professional", None, None, "not_probed", None)
    plan = preflight.assess(host, "hyperv_vm", 1)
    assert plan["status"] == "defer"
    assert set(plan["reasons"]) == {
        "hyperv_service_unconfirmed", "ram_unknown", "system_disk_unknown",
    }


@pytest.mark.parametrize("count", [False, 0, 9])
def test_invalid_bot_count_refused(count):
    with pytest.raises(ValueError, match="invalid_workspace_request"):
        preflight.assess(preflight.Host(None, None, None, "not_probed", None),
                         "hyperv_vm", count)


def test_local_docker_probe_does_not_inherit_remote_context(monkeypatch, tmp_path):
    executable = tmp_path / "docker.exe"
    executable.touch()
    monkeypatch.setenv("DOCKER_CONTEXT", "remote")
    monkeypatch.setenv("DOCKER_HOST", "tcp://outside.invalid:1234")

    def run(args, **kwargs):
        assert args == [
            str(executable), "--host", "npipe:////./pipe/dockerDesktopLinuxEngine",
            "version", "--format", "{{.Server.Os}}",
        ]
        assert "DOCKER_CONTEXT" not in kwargs["env"] and "DOCKER_HOST" not in kwargs["env"]
        assert kwargs["stdin"] == subprocess.DEVNULL and kwargs["timeout"] == 5
        return subprocess.CompletedProcess(args, 0, stdout=b"linux\r\n")

    monkeypatch.setattr(preflight.subprocess, "run", run)
    assert preflight._docker_status(executable) == "available"


def test_daemon_timeout_does_not_confirm_backend(monkeypatch, tmp_path):
    executable = tmp_path / "docker.exe"
    executable.touch()

    def run(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(preflight.subprocess, "run", run)
    assert preflight._docker_status(executable) == "unreachable"


def test_virtualbox_candidate_on_home_is_independent_of_docker_and_hyperv():
    host = preflight.Host("CoreSingleLanguage", 4096, 12288, "unreachable", False, True)
    plan = preflight.assess(host, "virtualbox_vm", 1)
    assert plan["status"] == "candidate" and plan["reasons"] == []
    assert plan["estimates"] == {
        "available_memory_needed_mib": 4096,
        "system_disk_needed_mib": 12288,
    }
    assert plan["observed"]["virtualbox_installed"] is True
    assert plan["separate_guest_kernel"] is True
    assert plan["authority"] == "none" and plan["provisioning_performed"] is False


@pytest.mark.parametrize("installed", [None, False])
def test_virtualbox_defers_without_installation_evidence(installed):
    host = preflight.Host("Professional", 8192, 32768, "available", True, installed)
    plan = preflight.assess(host, "virtualbox_vm", 1)
    assert plan["status"] == "defer"
    assert plan["reasons"] == ["virtualbox_installation_unconfirmed"]
    assert plan["observed"]["virtualbox_installed"] is installed


def test_virtualbox_installed_does_not_replace_resource_checks():
    host = preflight.Host("Core", 6143, 20479, "not_probed", None, True)
    plan = preflight.assess(host, "virtualbox_vm", 2)
    assert plan["status"] == "defer"
    assert set(plan["reasons"]) == {"ram_below_estimate", "system_disk_below_estimate"}


def test_virtualbox_inventory_uses_executable_files_not_guest_directories(tmp_path):
    (tmp_path / "VirtualBox VMs").mkdir()
    assert preflight._virtualbox_installed(tmp_path) is False
    app = tmp_path / "Oracle" / "VirtualBox"
    app.mkdir(parents=True)
    (app / "VirtualBox.exe").touch()
    assert preflight._virtualbox_installed(tmp_path) is False
    (app / "VBoxManage.exe").mkdir()
    assert preflight._virtualbox_installed(tmp_path) is False
    (app / "VBoxManage.exe").rmdir()
    (app / "VBoxManage.exe").touch()
    assert preflight._virtualbox_installed(tmp_path) is True


@pytest.mark.parametrize(("drive_type", "programs"), [
    (4, r"C:\Program Files"),
    (3, r"\\host.invalid\share\Program Files"),
])
def test_virtualbox_program_files_rejects_remote_paths(monkeypatch, drive_type, programs):
    def drive_type_probe(_drive):
        return drive_type

    monkeypatch.setattr(preflight.ctypes, "windll", SimpleNamespace(
        kernel32=SimpleNamespace(GetDriveTypeW=drive_type_probe),
    ), raising=False)
    monkeypatch.setenv("ProgramW6432", programs)
    assert preflight._virtualbox_program_files("C:") is None


@pytest.mark.skipif(preflight.sys.platform != "win32", reason="Windows local host probe")
def test_windows_virtualbox_probe_uses_no_subprocess(monkeypatch):
    def forbid(*args, **kwargs):
        pytest.fail("VirtualBox inventory must not launch a subprocess")

    monkeypatch.setattr(preflight.subprocess, "run", forbid)
    host = preflight.probe_windows("virtualbox_vm")
    assert host.docker_linux_engine == "not_probed"


def test_virtualbox_cli_has_no_authority_and_preserves_existing_v1_observations(
    monkeypatch, capsys
):
    host = preflight.Host("Core", 5000, 20000, "not_probed", False, True)

    def fake_probe(backend):
        assert backend == "virtualbox_vm"
        return host

    monkeypatch.setattr(preflight, "probe_windows", fake_probe)
    assert preflight.main(["virtualbox_vm", "--concurrent-bots", "1"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["backend"] == "virtualbox_vm"
    assert report["schema_version"] == "jarvis-bot-workspace-preflight-v1"
    assert report["status"] == "candidate" and report["authority"] == "none"
    assert preflight.assess(host, "hyperv_vm", 1)["observed"] == {
        "windows_edition": "Core",
        "available_memory_mib": 5000,
        "system_drive_free_mib": 20000,
        "docker_linux_engine": "not_probed",
        "hyperv_service_installed": False,
    }
