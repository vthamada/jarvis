"""Exercise the Linux-only boundaries with synthetic procfs and account metadata."""

import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from apps.jarvis_api import __main__ as api
from apps.jarvis_console import launch_jarvis as launch
from apps.jarvis_console import linux_start as linux
from apps.jarvis_console import local_start_check as check


def _write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="ascii")


def _group(path, *, current, limit, high="max"):
    _write(path / "memory.current", str(current << 20))
    _write(path / "memory.max", "max" if limit is None else str(limit << 20))
    _write(path / "memory.high", high)
    _write(path / "memory.swap.max", "max")
    _write(path / "memory.swap.current", "0")


@pytest.fixture
def environment(tmp_path):
    proc, root = tmp_path / "proc", tmp_path / "cgroup"
    _write(proc / "meminfo", (
        "MemAvailable: 8388608 kB\nSwapFree: 2097152 kB\n"
        "CommitLimit: 7340032 kB\nCommitted_AS: 4194304 kB\n"
    ))
    _write(proc / "self/cgroup", "0::/user.slice/app.scope\n")
    _write(proc / "sys/vm/overcommit_memory", "0")
    _write(root / "cgroup.controllers", "cpu memory io\n")
    _group(root / "user.slice", current=2000, limit=8000)
    _group(root / "user.slice/app.scope", current=500, limit=None)
    return proc, root


def test_ancestor_high_swap_and_strict_commit_caps(environment):
    proc, root = environment
    assert linux.memory_mib(proc, root) == (6000, 8048)
    leaf = root / "user.slice/app.scope"
    _write(leaf / "memory.high", str(5200 << 20))
    _write(leaf / "memory.swap.max", str(800 << 20))
    _write(leaf / "memory.swap.current", str(250 << 20))
    assert linux.memory_mib(proc, root) == (4700, 5250)
    _write(proc / "sys/vm/overcommit_memory", "2")
    assert linux.memory_mib(proc, root) == (4700, 3072)
    _write(leaf / "memory.high", "0")
    assert linux.memory_mib(proc, root) == (0, 550)


def test_namespace_root_memory_limit_and_full_host(environment):
    proc, root = environment
    _write(proc / "self/cgroup", "0::/\n")
    assert linux.memory_mib(proc, root) == (8192, 10240)
    _group(root, current=400, limit=1600)
    assert linux.memory_mib(proc, root) == (1200, 3248)


def test_partial_mount_does_not_imply_unlimited_memory(environment):
    proc, root = environment
    _write(root / "memory.current", "8192")
    with pytest.raises(ValueError):
        linux.memory_mib(proc, root)


@pytest.mark.parametrize("row", [
    "0::/../../outside", "0::relative", "1:memory:/\n0::/", "0::/\n0::/", "", "0::/missing",
])
def test_incomplete_or_mixed_limits_are_not_host_capacity(environment, row):
    proc, root = environment
    _write(proc / "self/cgroup", row)
    with pytest.raises((ValueError, OSError)):
        linux.memory_mib(proc, root)


_LOCATION = "/docker/" + "b" * 64
_MOUNT = (f"525 520 0:70 {_LOCATION} /sys/fs/cgroup/memory "
          "ro,nosuid,nodev,noexec,relatime master:35 - cgroup cgroup rw,memory")
_UNLIMITED = 9223372036854771712


def _docker(environment, *, limit=_UNLIMITED, combined=_UNLIMITED):
    proc, root = environment
    directory = root / "memory"
    _write(proc / "self/cgroup", f"8:cpu:/\n5:memory:{_LOCATION}\n")
    _write(proc / "self/mountinfo", f"12 13 0:5 / /proc rw - proc proc rw\n{_MOUNT}\n")
    _write(directory / "memory.use_hierarchy", "1")
    _write(directory / "memory.limit_in_bytes", str(limit))
    _write(directory / "memory.usage_in_bytes", "2539520")
    summary = f"cache 0\nhierarchical_memory_limit {limit}\ntotal_rss 0\n"
    if combined is not None:
        _write(directory / "memory.memsw.limit_in_bytes", str(combined))
        _write(directory / "memory.memsw.usage_in_bytes", "2539520")
        summary += f"hierarchical_memsw_limit {combined}\n"
    _write(directory / "memory.stat", summary)
    return directory


def test_docker_same_unmounted_row_never_bypasses_memory_limits(environment):
    proc, root = environment
    _docker(environment, limit=512 << 20, combined=768 << 20)
    _write(proc / "self/cgroup", f"5:memory:{_LOCATION}\n0::{_LOCATION}\n")
    physical, combined = linux.memory_mib(proc, root)
    assert 0 < physical < 512 and physical <= combined < 768
    _write(proc / "self/mountinfo", _MOUNT + "\n1 2 0:3 / /unified ro - cgroup2 cgroup rw\n")
    with pytest.raises(ValueError):
        linux.memory_mib(proc, root)


def test_docker_v1_unlimited_still_uses_host_and_strict_commit(environment):
    proc, root = environment
    _docker(environment)
    _write(proc / "meminfo", (
        "MemAvailable: 6872836 kB\nSwapFree: 2097152 kB\n"
        "CommitLimit: 7340032 kB\nCommitted_AS: 4194304 kB\n"
    ))
    assert linux.memory_mib(proc, root) == (6711, 8759)
    _write(proc / "sys/vm/overcommit_memory", "2")
    assert linux.memory_mib(proc, root) == (6711, 3072)


def test_docker_v1_caps_ram_and_combined_memory_without_double_count(environment):
    directory = _docker(environment, limit=6000 << 20, combined=8000 << 20)
    _write(directory / "memory.usage_in_bytes", str(1500 << 20))
    _write(directory / "memory.memsw.usage_in_bytes", str(2000 << 20))
    assert linux.memory_mib(*environment) == (4500, 6000)
    _write(directory / "memory.memsw.usage_in_bytes", str(7000 << 20))
    assert linux.memory_mib(*environment) == (1000, 1000)
    _write(directory / "memory.memsw.usage_in_bytes", str(8200 << 20))
    assert linux.memory_mib(*environment) == (0, 0)


def test_docker_v1_no_memsw_means_no_swap_not_free_swap(environment):
    directory = _docker(environment, limit=6000 << 20, combined=None)
    _write(directory / "memory.usage_in_bytes", str(1000 << 20))
    assert linux.memory_mib(*environment) == (5000, 5000)
    _write(directory / "memory.memsw.usage_in_bytes", "0")
    with pytest.raises(ValueError):
        linux.memory_mib(*environment)


@pytest.mark.parametrize("text", [
    _MOUNT.replace(_LOCATION, "/docker/" + "a" * 64),
    _MOUNT.replace("rw,memory", "rw,cpu"),
    _MOUNT.replace("/sys/fs/cgroup/memory", "/tmp/other"),
    _MOUNT.replace(" - cgroup", " - tmpfs"),
    _MOUNT + "\n" + _MOUNT,
    _MOUNT + "\n12 13 0:5 / /sys/fs/cgroup/memory/memory.stat rw - tmpfs tmpfs rw",
    "", "broken",
])
def test_docker_v1_refuses_ambiguous_or_mismatched_mounts(environment, text):
    _docker(environment)
    _write(environment[0] / "self/mountinfo", text)
    with pytest.raises(ValueError):
        linux.memory_mib(*environment)


@pytest.mark.parametrize("row", [
    "5:memory:/docker/../x", "5:memory:/", "5:memory:/docker/short",
    f"5:memory:{_LOCATION}\n0::/", f"5:memory:{_LOCATION}\n6:memory:{_LOCATION}",
])
def test_docker_v1_refuses_unverified_namespaces(environment, row):
    _docker(environment)
    _write(environment[0] / "self/cgroup", row)
    with pytest.raises(ValueError):
        linux.memory_mib(*environment)


@pytest.mark.parametrize("name,value", [
    ("memory.use_hierarchy", "0"), ("memory.usage_in_bytes", "-1"),
    ("memory.stat", "hierarchical_memory_limit 100\nhierarchical_memsw_limit 200"),
    ("memory.stat", "cache 300"),
    ("memory.stat", "hierarchical_memory_limit 1\nhierarchical_memory_limit 1"),
    ("memory.memsw.limit_in_bytes", "5000"), ("memory.memsw.usage_in_bytes", "bogus"),
])
def test_docker_v1_incomplete_or_hidden_accounting_refused(environment, name, value):
    directory = _docker(environment)
    _write(directory / name, value)
    with pytest.raises((ValueError, KeyError)):
        linux.memory_mib(*environment)


def test_cgroup_does_not_pass_qwen_preflight_with_free_host_ram(environment, monkeypatch, capsys):
    proc, root = environment
    sample = linux.memory_mib
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(linux, "memory_mib", lambda: sample(proc, root))
    model = dict(name=check._MODEL, details={"quantization_level": "Q4_K_M"}, digest=check._DIGEST)
    monkeypatch.setattr(check, "_models", lambda path: [model] if path == "/api/tags" else [])
    monkeypatch.setattr(check.time, "sleep", lambda _: None)
    check.require_qwen()
    _write(root / "user.slice/memory.max", str(4000 << 20))
    with pytest.raises(ValueError):
        check.require_qwen()
    assert "2000/4096" in capsys.readouterr().err
    _write(root / "user.slice/memory.max", "invalid")
    with pytest.raises(ValueError):
        check.require_qwen()
    assert "cgroup v2" in capsys.readouterr().err


@pytest.fixture
def account(tmp_path, monkeypatch):
    home = tmp_path / "person"
    private = home / ".jarvis-private"
    metadata = {p: (0, stat.S_IFDIR | 0o755) for p in home.parents}
    metadata[home] = (1234, stat.S_IFDIR | 0o755)

    def lstat(path):
        if path not in metadata:
            raise FileNotFoundError
        uid, mode = metadata[path]
        return SimpleNamespace(st_uid=uid, st_mode=mode)

    def mkdir(path, mode):
        assert path == private and path not in metadata
        metadata[path] = (1234, stat.S_IFDIR | mode)

    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(Path, "mkdir", mkdir)
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr(linux, "_account", lambda: (1234, home))
    monkeypatch.setattr(sys, "platform", "linux")
    return private, metadata


@pytest.mark.parametrize("target,uid,mode", [
    ("parent", 0, stat.S_IFDIR | 0o777),
    ("home", 2345, stat.S_IFDIR | 0o755),
    ("home", 1234, stat.S_IFLNK | 0o700),
    ("private", 1234, stat.S_IFDIR | 0o750),
    ("private", 2345, stat.S_IFDIR | 0o700),
    ("private", 1234, stat.S_IFLNK | 0o700),
])
def test_foreign_or_redirected_paths_fail_closed(account, target, uid, mode):
    private, metadata = account
    path = {"home": private.parent, "parent": private.parent.parent, "private": private}[target]
    metadata[path] = (uid, mode)
    with pytest.raises(ValueError):
        launch._private(launch._parse([]))
    assert metadata[path] == (uid, mode)


def test_home_must_match_system_account(account, monkeypatch):
    private, _ = account
    monkeypatch.setattr(Path, "home", lambda: private.parent.parent / "other")
    with pytest.raises(ValueError):
        launch._private(launch._parse([]))


@pytest.mark.parametrize("real,effective", [(0, 0), (1234, 0), (1234, 1235)])
def test_root_and_setuid_are_rejected(monkeypatch, real, effective):
    monkeypatch.setitem(sys.modules, "pwd", SimpleNamespace())
    monkeypatch.setattr(linux.os, "getuid", lambda: real, raising=False)
    monkeypatch.setattr(linux.os, "geteuid", lambda: effective, raising=False)
    with pytest.raises(ValueError):
        linux._account()


def test_changed_account_at_confirmation_fails_before_creation(account, monkeypatch):
    private, metadata = account
    other = private.parent.parent / "other"
    candidate = linux.private_directory()
    metadata[other] = (1234, stat.S_IFDIR | 0o700)
    monkeypatch.setattr(Path, "home", lambda: other)
    monkeypatch.setattr(linux, "_account", lambda: (1234, other))
    with pytest.raises(ValueError):
        linux.private_directory(prepare=candidate)
    assert candidate not in metadata and other / candidate.name not in metadata


@pytest.mark.parametrize("flags", [[], ["--chat", "studio", "--studio", "example/4b"]])
def test_linux_launch_only_prepares_on_consent(account, monkeypatch, flags):
    private, metadata = account
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    checks = []
    monkeypatch.setattr(launch, "_check_qwen", lambda: checks.append("qwen"))
    answers = iter(["", "INICIAR"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))

    def capture(args, *, review_workspace):
        assert Path(args[args.index("--conversation-workspace") + 1]) == (
            private / "start-workspaces"
        )
        assert private not in metadata
        profile = SimpleNamespace(
            model="test", resource_ids=(), group_history_enabled=True,
            interaction_scope="dialogue_tools", agent_availability=lambda: ("configured", 6),
        )
        return 0 if review_workspace(profile, None, None, None) else 2

    monkeypatch.setattr(api, "main", capture)
    assert launch.main([*flags, "--run"]) == 2
    assert private not in metadata and not checks
    assert launch.main([*flags, "--run"]) == 0
    assert checks == ([] if flags else ["qwen"])
    assert metadata[private] == (1234, stat.S_IFDIR | 0o700)
    assert linux.private_directory(prepare=private) == private
