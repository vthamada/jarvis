"""Smoke test only in a disposable Linux home with network disabled and no external peers."""
from __future__ import annotations

import http.client
import json
import os
import pty
import re
import select
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path


class Catalog(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.requests.append(self.path)
        key = "qwen/qwen3-1.7b"
        payload = {"models": [{"key": key, "type": "llm", "loaded_instances": [{"id": key}]}]}
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode())


def trial():
    root = Path.home()
    program = root / ".jarvis-alpha/jarvis"
    if root != Path("/var/www") or (root / ".jarvis-private").exists():
        raise ValueError("expected clean Docker home")
    server = HTTPServer(("127.0.0.1", 1234), Catalog)
    child, fd = pty.fork()
    if not child:
        if not program.stat().st_mode & 0o100:
            raise PermissionError("missing owner execute bit")
        os.execv("/bin/sh", ["sh", str(program)])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    transcript = b""
    end = time.monotonic() + 70
    try:
        for marker, answer in (
            ("Enter para sair:", "2"), ("[s/N]", "s"), ("vazio cancela", "1"),
            ("digite INICIAR:", "INICIAR"), ("Conversation workspace:", None),
        ):
            while marker.encode() not in transcript:
                if time.monotonic() >= end:
                    raise TimeoutError(marker)
                if select.select([fd], [], [], 1)[0]:
                    transcript += os.read(fd, 8192)
            if answer:
                os.write(fd, answer.encode() + b"\n")
        port = re.search(rb"http://127\.0\.0\.1:(\d+)/", transcript)
        assert port and Catalog.requests == ["/api/v1/models"] * 2
        client = http.client.HTTPConnection("127.0.0.1", int(port[1]), timeout=8)
        client.request("GET", "/")
        page = client.getresponse()
        assert page.status == 200 and b"live-app.mjs" in page.read()
        code = re.search(rb"Pairing code .*?: ([0-9a-f]{64})", transcript)
        assert code
        headers = {"X-Jarvis-Client": "local-web-v1", "Content-Type": "application/json",
                   "Origin": "http://127.0.0.1:" + port[1].decode()}
        client.request("POST", "/api/pair", json.dumps({"secret": code[1].decode()}), headers)
        reply = client.getresponse()
        assert reply.status == 200, reply.status
        headers["Cookie"] = reply.getheader("Set-Cookie").split(";")[0]
        headers["X-Jarvis-CSRF"] = json.loads(reply.read())["csrf_token"]
        client.request("POST", "/api/conversations", "{}", headers)
        conversation = client.getresponse()
        assert conversation.status == 201, conversation.status
        conversation.read()
        client.request("GET", "/api/conversations", headers=headers)
        history = client.getresponse()
        assert history.status == 200 and history.read(), history.status
        print("PASS: pairing, conversation creation and history retrieval.")
        client.close()
        assert (root / ".jarvis-private/alpha-v1/start-workspaces").is_dir()
        print("PASS: installed launcher, Studio catalog x2, consent, workspace, HTTP 200.")
    except Exception:
        print(transcript.partition(b"Pairing")[0].decode(errors="replace")[-1200:])
        raise
    finally:
        os.killpg(child, signal.SIGINT)
        os.waitpid(child, 0)
        os.close(fd)
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    trial()
