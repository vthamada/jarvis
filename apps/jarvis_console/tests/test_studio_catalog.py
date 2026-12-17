"""Listing local instances is never permission to load, log in or infer."""
import json

import pytest

from apps.jarvis_console import launch_jarvis as launch
from apps.jarvis_console import studio_picker as picker


def _response(monkeypatch, data, *, status=200, mime="application/json"):
    operations = []

    class Peer:
        def __init__(self, host, port, *, timeout):
            assert (host, port) == ("127.0.0.1", 1234) and 0 < timeout <= 4

        def request(self, method, path):
            operations.append((method, path))

        def getresponse(self):
            self.status = status
            return self

        def getheader(self, name):
            return mime if name.lower() == "content-type" else None

        def read(self, size):
            return data[:size]

        def close(self):
            operations.append("closed")

    monkeypatch.setattr("http.client.HTTPConnection", Peer)
    return operations


def model(key, kind="llm", loaded=True, instance=None):
    instances = [{"id": instance or key}] if loaded else []
    return {"type": kind, "key": key, "loaded_instances": instances, "description": "private"}


def test_only_already_loaded_unambiguous_public_llm_ids(monkeypatch):
    rows = [model("pilot/b"), model("pilot/a"), model("emb", "embedding"),
            model("decline", "decision"), model("not-loaded", loaded=False),
            model("other", instance="custom"), model("host\nname"), model("x/../model")]
    calls = _response(monkeypatch, json.dumps({"models": rows}).encode())
    assert picker.loaded_models() == ("pilot/a", "pilot/b")
    assert calls == [("GET", "/api/v1/models"), "closed"]


@pytest.mark.parametrize("status,mime,data", [
    (401, "application/json", b"private"), (403, "application/json", b"private"),
    (302, "application/json", b"private"), (200, "text/html", b'{"models":[]}'),
    (200, "application/json", b'{"models":[],"models":[]}'),
    (200, "application/json", b'{"models":{}}'),
    (200, "application/json", b'{"models":[null]}'),
    (200, "application/json", json.dumps({"models": [model("a"), model("a")]}).encode()),
    pytest.param(200, "application/json", b'{"models":[]}' + b" " * 256000, id="oversized-body"),
])
def test_bad_catalog_rejected_without_raw_body(monkeypatch, status, mime, data, capsys):
    calls = _response(monkeypatch, data, status=status, mime=mime)
    with pytest.raises(ValueError) as exc:
        picker.loaded_models()
    streams = capsys.readouterr()
    assert "private" not in streams.out + streams.err + str(exc.value)
    assert calls == [("GET", "/api/v1/models"), "closed"]


def test_preview_does_not_consult_catalog(monkeypatch):
    choices = iter(["1", "n", "s", "?"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    monkeypatch.setattr(picker, "loaded_models", lambda: pytest.fail("no catalog in preview"))
    assert launch.main(["--menu"]) == 2


def test_redirected_execution_does_not_read_input_or_catalog(monkeypatch):
    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("no automatic menu"))
    monkeypatch.setattr(picker, "loaded_models", lambda: pytest.fail("no automatic discovery"))
    assert launch.main(["--menu", "--run"]) == 2


@pytest.mark.parametrize("choice", ["", "0", "01", "2", "-1", "١", "api", "1.0"])
def test_only_an_explicit_index_can_select_a_destination(monkeypatch, choice):
    answers = iter(["s", choice])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    monkeypatch.setattr(picker, "loaded_models", lambda: ("pilot/a",))
    with pytest.raises(ValueError):
        picker.select_model()


def test_ambiguous_instance_alias_is_never_offered(monkeypatch):
    rows = [model("pilot/a"), model("pilot/b", instance="pilot/a")]
    _response(monkeypatch, json.dumps({"models": rows}).encode())
    assert picker.loaded_models() == ()
