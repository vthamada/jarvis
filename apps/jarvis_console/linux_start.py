"""Linux account and resource boundaries for the local operator only."""

import os
import re
import stat
from pathlib import Path, PurePosixPath


def _account():
    import pwd

    uid = os.getuid()
    if not uid or uid != os.geteuid():
        raise ValueError
    return uid, Path(pwd.getpwuid(uid).pw_dir)


def private_directory(*, prepare: Path | None = None) -> Path:
    """Check the OS account before review and again just before workspace creation."""
    uid, home = _account()
    if (not home.is_absolute() or home == Path(home.anchor) or ".." in home.parts
            or home != Path.home() or any(p.casefold().startswith("onedrive") for p in home.parts)):
        raise ValueError
    for ancestor in (*reversed(home.parents), home):
        info = ancestor.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid not in (0, uid)
                or info.st_mode & 0o022 or (ancestor == home and info.st_uid != uid)):
            raise ValueError
    private = home / ".jarvis-private"
    if prepare is not None and prepare != private:
        raise ValueError
    try:
        info = private.lstat()
    except FileNotFoundError:
        if prepare is None:
            return private
        private.mkdir(mode=0o700)
        info = private.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != uid
            or stat.S_IMODE(info.st_mode) != 0o700):
        raise ValueError
    return private


def _number(token):
    if not token.isascii() or not token.isdecimal():
        raise ValueError
    return int(token)


def _headroom(directory, limit_name, usage_name, available):
    limit = (directory / limit_name).read_text(encoding="ascii").strip()
    if limit == "max":
        return available
    used = (directory / usage_name).read_text(encoding="ascii").strip()
    return min(available, max(0, _number(limit) - _number(used)))


def _docker_v1_mount(proc, root, location):
    """Only the observed private Docker bind, not arbitrary v1 mount layouts."""
    if not re.fullmatch(r"/docker/[0-9a-f]{64}", location):
        raise ValueError
    expected = "/sys/fs/cgroup/memory"
    matches = 0
    for line in (proc / "self/mountinfo").read_text(encoding="utf-8").splitlines():
        prefix, _, suffix = line.partition(" - ")
        fields = prefix.split()
        if len(fields) < 6:
            raise ValueError
        fs_type, _, options = suffix.split()
        if fs_type == "cgroup2":
            raise ValueError
        memory = fs_type == "cgroup" and "memory" in options.split(",")
        if fields[4] == expected:
            if not memory or fields[3] != location:
                raise ValueError
            matches += 1
        elif memory or fields[4].startswith(expected + "/"):
            raise ValueError
    directory = root / "memory"
    if matches != 1 or not stat.S_ISDIR(directory.lstat().st_mode):
        raise ValueError
    return directory


def _docker_v1_limits(directory, ram, swap):
    def read(name):
        path = directory / name
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError
        return path.read_text(encoding="ascii").strip()

    if read("memory.use_hierarchy") != "1":
        raise ValueError
    limits = {}
    for row in read("memory.stat").splitlines():
        key, value = row.split()
        if key in ("hierarchical_memory_limit", "hierarchical_memsw_limit"):
            if key in limits:
                raise ValueError
            limits[key] = _number(value)
    # A stricter hidden ancestor cannot be budgeted without its aggregate usage.
    limit = _number(read("memory.limit_in_bytes"))
    if limits["hierarchical_memory_limit"] != limit:
        raise ValueError
    used = _number(read("memory.usage_in_bytes"))
    ram = min(ram, max(0, limit - used))
    try:
        combined = _number(read("memory.memsw.limit_in_bytes"))
    except FileNotFoundError:
        try:
            read("memory.memsw.usage_in_bytes")
        except FileNotFoundError:
            return ram, 0
        raise ValueError from None
    if limits["hierarchical_memsw_limit"] != combined or combined < limit:
        raise ValueError
    # memsw is RAM plus swap, not a separate pool. Samples are not simultaneous.
    total_used = max(used, _number(read("memory.memsw.usage_in_bytes")))
    available = max(0, combined - total_used)
    ram = min(ram, available)
    return ram, min(swap, available - ram)


def _cgroup_limits(proc, root, ram, swap):
    # Read only the process' visible hierarchy. A child cannot override a parent cap.
    groups = (proc / "self/cgroup").read_text(encoding="utf-8").splitlines()
    paths, legacy = [], []
    for row in groups:
        version, controllers, location = row.split(":", 2)
        if "memory" in controllers.split(","):
            if not _number(version) or controllers != "memory":
                raise ValueError
            legacy.append(location)
        if version == "0" and not controllers:
            paths.append(location)
    if legacy:
        location, = legacy
        # Docker Desktop can expose an unmapped unified row for the same group.
        # Only the unique v1 memory mount may be visible; reject competing mounts.
        if paths and paths != [location]:
            raise ValueError
        directory = _docker_v1_mount(proc, root, location)
        return _docker_v1_limits(directory, ram, swap)
    path, = paths
    path = PurePosixPath(path)
    if path.anchor != "/" or ".." in path.parts or "\\" in str(path):
        raise ValueError
    current = root
    (root / "cgroup.controllers").stat()
    for part in path.parts:
        if part != "/":
            current = current / part
            if not stat.S_ISDIR(current.lstat().st_mode):
                raise ValueError
        # The global root has no memory.max, a container namespace root may have one.
        try:
            (current / "memory.max").stat()
        except FileNotFoundError:
            if (current / "memory.current").exists():
                raise ValueError
            if current != root and "memory" in (
                current.parent / "cgroup.subtree_control"
            ).read_text(encoding="ascii").split():
                raise ValueError
            continue
        ram = _headroom(current, "memory.max", "memory.current", ram)
        ram = _headroom(current, "memory.high", "memory.current", ram)
        if swap:
            swap = _headroom(current, "memory.swap.max", "memory.swap.current", swap)
    return ram, swap


def memory_mib(proc=Path("/proc"), root=Path("/sys/fs/cgroup")):
    """Available RAM and backing headroom. Linux commit is binding only in mode 2."""
    memory = {}
    for row in (proc / "meminfo").read_text(encoding="ascii").splitlines():
        key, _, raw = row.partition(":")
        if key in ("MemAvailable", "SwapFree", "CommitLimit", "Committed_AS"):
            value, unit = raw.split()
            if unit != "kB" or key in memory:
                raise ValueError
            memory[key] = _number(value) * 1024
    ram, swap = _cgroup_limits(proc, root, memory["MemAvailable"], memory["SwapFree"])
    margin = ram + swap
    mode = (proc / "sys/vm/overcommit_memory").read_text(encoding="ascii").strip()
    if mode == "2":
        margin = min(margin, max(0, memory["CommitLimit"] - memory["Committed_AS"]))
    elif mode not in ("0", "1"):
        raise ValueError
    return ram >> 20, margin >> 20
