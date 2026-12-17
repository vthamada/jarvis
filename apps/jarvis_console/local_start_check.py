"""Conservative Qwen host checks for Windows and Linux, no model loading."""

import ctypes
import http.client
import json
import sys
import time

_MODEL = "qwen3:4b-instruct"
_DIGEST = "0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0"


class _LinuxMemoryUnavailable(ValueError):
    pass


def _models(route):
    connection = http.client.HTTPConnection("127.0.0.1", 11434, timeout=3)
    try:
        connection.request("GET", route)
        response = connection.getresponse()
        if response.status != 200:
            raise ValueError
        payload = response.read(256001)
        if len(payload) > 256000:
            raise ValueError
        models = json.loads(payload)["models"]
        if type(models) is not list:
            raise ValueError
        return models
    finally:
        connection.close()


def _memory():
    if sys.platform == "linux":
        from apps.jarvis_console.linux_start import memory_mib

        try:
            return memory_mib()
        except (ValueError, OSError, KeyError) as exc:
            raise _LinuxMemoryUnavailable from exc
    if sys.platform != "win32":
        raise OSError
    status = (ctypes.c_uint64 * 8)()
    status[0] = ctypes.sizeof(status)
    if not ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError
    return status[2] >> 20, status[4] >> 20


def _sample():
    entry, = [m for m in _models("/api/tags") if m["name"] == _MODEL]
    if entry["digest"] != _DIGEST or entry["details"]["quantization_level"] != "Q4_K_M":
        raise ValueError
    loaded = _models("/api/ps")
    if loaded:
        resident, = loaded
        if (resident["model"] != _MODEL or resident["digest"] != _DIGEST
                or resident["context_length"] != 4096):
            raise ValueError
    return bool(loaded), _memory()


def require_qwen():
    previous = None
    for index in range(3):
        if index:
            time.sleep(2)
        try:
            loaded, (physical, commit) = _sample()
            if previous is not None and previous != loaded:
                raise ValueError
            previous = loaded
        except _LinuxMemoryUnavailable:
            print("Não foi possível verificar /proc e os limites de memória do Linux "
                  "(cgroup v2 ou Docker v1 compatível).", file=sys.stderr)
            raise ValueError from None
        except Exception:
            print("Confira Ollama local e Qwen 4B Q4_K_M (contexto 4096).", file=sys.stderr)
            raise ValueError from None
        # Margin for this reviewed machine, not a general hardware requirement.
        ram_needed, commit_needed = (2560, 3584) if loaded else (4096, 7168)
        if physical < ram_needed or commit < commit_needed:
            label = "margem Linux" if sys.platform == "linux" else "commit livre"
            print(f"Memória insuficiente (MiB). RAM livre: {physical}/{ram_needed}; "
                  f"{label}: {commit}/{commit_needed}.", file=sys.stderr)
            raise ValueError
