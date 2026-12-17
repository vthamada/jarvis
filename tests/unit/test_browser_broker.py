"""No Docker, browser, sockets or child processes here."""
import io
import json
from pathlib import Path

import pytest

from tools import browser_broker as broker

IMAGE = "sha256:" + "7" * 64
CID = "9" * 64
REQUEST = {"catalog": "orders-v1", "order_id": "P-101"}
RESULT = {**REQUEST, "status": "found", "quote": "P-101 | Separado | 17 unidades"}


def run(request=REQUEST, **overrides):
    options = dict(image_id=IMAGE, timeout_seconds=30, cancelled=lambda: False)
    return broker.run_browser(request, **(options | overrides))


class Docker:
    def __init__(self):
        self.calls = []
        self.image = IMAGE + "|linux|null"
        self.result = json.dumps(RESULT)
        self.left = ""
        self.failure = None
        self.bad_field = None
        self.stuck = False

    def invoke(self, client, args, deadline, cancelled=None, data=None):
        self.calls.append(args)
        if args[:2] == ["image", "inspect"]:
            assert args[-1] == IMAGE
            return self.image
        if args[0] == "run":
            self.name = args[args.index("--name") + 1]
            self.owner = args[args.index("--label") + 1].split("=")[1]
            self.request = json.loads(data)
            if self.failure:
                raise broker.BrowserError(self.failure)
            return self.result
        assert cancelled is None and data is None
        if args[:2] == ["container", "ls"]:
            assert f"name=^/{self.name}$" in args
            return self.left
        if args[:2] == ["container", "inspect"]:
            assert args[-1] == CID
            fields = [CID, "/" + self.name, IMAGE, self.owner]
            if self.bad_field is not None:
                fields[self.bad_field] = "other"
            return "|".join(fields)
        assert args == ["container", "rm", "--force", CID]
        if not self.stuck:
            self.left = ""
        return CID


@pytest.fixture
def docker(monkeypatch):
    fake = Docker()
    monkeypatch.setattr(broker, "_client", lambda config: ["mock"])
    monkeypatch.setattr(broker, "_invoke", fake.invoke)
    return fake


def test_fixed_run_is_private_and_fresh(docker):
    assert run() == RESULT
    first = docker.name, docker.owner
    assert docker.request == REQUEST
    assert len(docker.calls) == 3
    args = docker.calls[1]
    for flag, expected in {
        "--pull": "never", "--user": "10001:10001", "--network": "none", "--cap-drop": "ALL",
        "--security-opt": "no-new-privileges", "--memory": "768m", "--memory-swap": "768m",
        "--cpus": "1", "--pids-limit": "128", "--shm-size": "128m", "--log-driver": "none",
        "--tmpfs": "/tmp:rw,nosuid,nodev,size=128m,mode=1777",
    }.items():
        assert args[args.index(flag) + 1] == expected
    assert {"--read-only", "--rm", "--init"} <= set(args)
    assert not set(args).intersection({"--mount", "-v", "--volume", "--privileged", "--env"})
    assert args[-1] == IMAGE and "P-101" not in str(args)
    request = {**REQUEST, "order_id": "P-303"}
    docker.result = json.dumps({**request, "status": "missing", "quote": None})
    assert run(request)["quote"] is None
    assert first[0] != docker.name and first[1] != docker.owner


@pytest.mark.parametrize("request_body", [
    None, {}, {**REQUEST, "path": "/tmp"}, {**REQUEST, "order_id": "P-101\n"},
    {**REQUEST, "catalog": "other"}, {**REQUEST, "order_id": 101},
])
def test_no_dynamic_guest_command(docker, request_body):
    with pytest.raises(broker.BrowserError, match="invalid_request"):
        run(request_body)
    assert not docker.calls


@pytest.mark.parametrize("options", [
    {"image_id": "tag:latest"}, {"image_id": IMAGE + "\n"}, {"image_id": ""}, {"cancelled": None},
    {"timeout_seconds": 0}, {"timeout_seconds": 121}, {"timeout_seconds": True},
])
def test_invalid_options_inert(docker, options):
    with pytest.raises(broker.BrowserError, match="invalid_options"):
        run(**options)
    assert not docker.calls


@pytest.mark.parametrize("image", ["wrong|linux|null", IMAGE + "|windows|null",
                                   IMAGE + '|linux|{"/data":{}}'])
def test_image_and_volumes_are_checked_before_run(docker, image):
    docker.image = image
    with pytest.raises(broker.BrowserError, match="image_unverified"):
        run()
    assert len(docker.calls) == 1


@pytest.mark.parametrize("reply", [
    "", '[]', '{"catalog":"orders-v1","catalog":"orders-v1","order_id":"P-101",'
    '"status":"missing","quote":null}', json.dumps({**RESULT, "order_id": "P-202"}),
    json.dumps({**RESULT, "quote": 8}), json.dumps({**RESULT, "quote": "x\n"}),
    json.dumps({**RESULT, "leak": True}), json.dumps({**RESULT, "status": "missing"}),
])
def test_unbound_output_never_returned(docker, reply):
    docker.result = reply
    with pytest.raises(broker.BrowserError, match="invalid_result"):
        run()
    assert docker.calls[-1][:2] == ["container", "ls"]


@pytest.mark.parametrize("reason", ["cancelled", "timeout", "output_limit", "guest_failed"])
def test_cleanup_on_interruption_no_resubmit(docker, reason):
    docker.left = CID
    docker.failure = reason
    with pytest.raises(broker.BrowserError) as error:
        run()
    assert error.value.code == reason
    assert [call[0] for call in docker.calls].count("run") == 1
    assert docker.calls[-2] == ["container", "rm", "--force", CID]
    assert docker.calls[-1][:2] == ["container", "ls"]


@pytest.mark.parametrize("field", range(4))
def test_does_not_remove_unverified_guest(docker, field):
    docker.left = CID
    docker.bad_field = field
    with pytest.raises(broker.BrowserError, match="cleanup_unconfirmed"):
        run()
    assert all("rm" not in call for call in docker.calls)


def test_unconfirmed_removal_cannot_be_success(docker):
    docker.left = CID
    docker.stuck = True
    with pytest.raises(broker.BrowserError, match="cleanup_unconfirmed"):
        run()
    assert [cmd[1] for cmd in docker.calls].count("rm") == 1


def test_cancellation_revalidated_before_delivery(docker):
    with pytest.raises(broker.BrowserError, match="cancelled"):
        run(cancelled=lambda: True)
    assert docker.calls == []
    with pytest.raises(broker.BrowserError, match="cancelled"):
        run(cancelled=lambda: len(docker.calls) == 3)


def test_explicit_local_docker_hosts(monkeypatch):
    monkeypatch.setattr(Path, "is_file", lambda path: True)
    monkeypatch.setattr(broker.sys, "platform", "linux")
    assert broker._client("clean")[-1] == "unix:///var/run/docker.sock"
    monkeypatch.setattr(broker.sys, "platform", "win32")
    assert broker._client("clean")[-1] == "npipe:////./pipe/dockerDesktopLinuxEngine"


def test_cli_no_environment_secrets_and_bounded_output(monkeypatch):
    monkeypatch.setenv("DOCKER_HOST", "remote")
    monkeypatch.setenv("DOCKER_CONTEXT", "personal")
    monkeypatch.setenv("HTTPS_PROXY", "private")
    monkeypatch.setenv("SECRET", "private")

    class Child:
        def __init__(self, argv, **options):
            assert not ({"DOCKER_HOST", "DOCKER_CONTEXT", "HTTPS_PROXY", "SECRET"}
                        & options["env"].keys())
            assert options["shell"] is False
            self.stdout = io.BytesIO(b"X" * (broker._LIMIT + 1))
            self.stdin = io.BytesIO()
            self.returncode = 0

        def wait(self, timeout):
            pass

        def poll(self):
            return self.returncode

    monkeypatch.setattr(broker.subprocess, "Popen", Child)
    with pytest.raises(broker.BrowserError, match="output_limit"):
        broker._invoke(["docker"], ["run"], broker.time.monotonic() + 10, data=b"{}\n")
