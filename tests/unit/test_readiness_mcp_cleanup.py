"""Exercise readiness teardown without starting a process or deleting any paths."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from apps.jarvis_mcp.readiness_client import FixedReadinessMcpClient
from apps.jarvis_mcp.readiness_contracts import ReadinessBinding


def _locked(code=32, path="owned-cwd"):
    error = PermissionError(13, "locked", path)
    error.winerror = code
    return error


def _session():
    binding = ReadinessBinding("operator://owned-readiness", "session://owned-readiness")
    client = FixedReadinessMcpClient(binding, authorized=True)
    process = Mock(returncode=None)
    process.stdin.wait_closed = AsyncMock()

    async def exit_child():
        process.stdin.close.assert_called_once()
        process.returncode = 0
        return 0

    process.wait = AsyncMock(side_effect=exit_child)
    client._process = process
    client._directory = SimpleNamespace(name="owned-cwd", cleanup=Mock())
    return client, process, client._directory


def test_transient_cwd_lock_retries_only_cleanup_after_exit(monkeypatch):
    client, process, directory = _session()
    delay = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", delay)

    def cleanup():
        process.wait.assert_awaited_once()
        process.stdin.wait_closed.assert_awaited_once()
        assert not client.process_running
        if directory.cleanup.call_count <= 2:
            raise _locked()

    directory.cleanup.side_effect = cleanup
    asyncio.run(client.close())
    assert delay.await_count == 2 and directory.cleanup.call_count == 3
    assert client._directory is None
    assert [e.stage for e in client.events] == ["close"]
    process.stdin.write.assert_not_called()
    process.terminate.assert_not_called()
    process.kill.assert_not_called()


def test_persistent_cwd_lock_is_bounded_and_visible(monkeypatch):
    client, process, directory = _session()
    delay = AsyncMock()
    monkeypatch.setattr(asyncio, "sleep", delay)
    directory.cleanup.side_effect = _locked()
    with pytest.raises(PermissionError) as exc:
        asyncio.run(client.close())
    assert exc.value.winerror == 32
    assert 1 < directory.cleanup.call_count <= 5
    assert 0 < sum(call.args[0] for call in delay.await_args_list) <= 0.4
    assert client._directory is directory and not client.events
    process.wait.assert_awaited_once()


@pytest.mark.parametrize("error", [_locked(5), _locked(path="other")])
def test_other_permission_failures_surface_immediately(error):
    client, _, directory = _session()
    directory.cleanup.side_effect = error
    with pytest.raises(PermissionError) as exc:
        asyncio.run(client.close())
    assert exc.value is error and not client.events
    directory.cleanup.assert_called_once()


def test_cancellation_during_backoff_keeps_directory_for_later_close(monkeypatch):
    client, process, directory = _session()
    monkeypatch.setattr(asyncio, "sleep", AsyncMock(side_effect=asyncio.CancelledError))
    directory.cleanup.side_effect = [_locked(), None]
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(client.close())
    assert not client.events and client._directory is directory
    assert not client.process_running
    asyncio.run(client.close())
    assert client._directory is None and directory.cleanup.call_count == 2
    assert [e.stage for e in client.events] == ["close"]
    process.stdin.close.assert_called_once()


def test_cleanup_waits_for_owned_child_after_escalation():
    client, process, directory = _session()

    async def wait():
        if process.wait.await_count < 3:
            raise TimeoutError
        process.returncode = 1
        return 1

    def cleanup():
        assert process.returncode == 1
        process.terminate.assert_called_once()
        process.kill.assert_called_once()
        process.stdin.wait_closed.assert_awaited_once()

    process.wait.side_effect = wait
    directory.cleanup.side_effect = cleanup
    asyncio.run(client.close())
    directory.cleanup.assert_called_once()
    assert not client.process_running


def test_exit_wait_cancellation_does_not_claim_close_or_remove_a_live_cwd():
    client, process, directory = _session()
    process.wait.side_effect = asyncio.CancelledError
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(client.close())
    assert client.process_running and not client.events
    directory.cleanup.assert_not_called()
