"""Owned stdio fixture. Never imports Codex, uses credentials or opens a socket."""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def main():
    mode, log_path, marker_path = sys.argv[1:]
    Path(marker_path).write_text(str(os.getpid()), encoding="ascii")
    thread_id, turn_id = "fixture-thread", "fixture-turn"

    def emit(value):
        sys.stdout.write(json.dumps(value, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    def item(kind="agentMessage", identity="answer", *, text="Synthetic exact answer.", turn=None):
        return {
            "method": "item/completed",
            "params": {
                "threadId": thread_id,
                "turnId": turn or turn_id,
                "item": {"type": kind, "id": identity, "phase": "final_answer", "text": text},
            },
        }

    for line in sys.stdin:
        request = json.loads(line)
        with Path(log_path).open("a", encoding="utf-8") as log:
            log.write(json.dumps(request) + "\n")
        method = request.get("method")
        if method == "initialize":
            emit({"id": request["id"], "result": {"userAgent": "owned-fixture"}})
        elif method == "initialized":
            continue
        elif method == "thread/start":
            cwd = request["params"]["cwd"]
            admitted = {
                "model": "gpt-6.1-sol",
                "modelProvider": "jarvis_plan",
                "cwd": cwd,
                "approvalPolicy": "never",
                "approvalsReviewer": "user",
                "instructionSources": [],
                "activePermissionProfile": None,
                "sandbox": {"type": "readOnly", "networkAccess": False},
                "runtimeWorkspaceRoots": [cwd],
                "thread": {
                    "id": thread_id,
                    "model": "gpt-6.1-sol",
                    "modelProvider": "jarvis_plan",
                    "cwd": cwd,
                    "ephemeral": True,
                    "path": None,
                    "turns": [],
                    "forkedFromId": None,
                    "parentThreadId": None,
                },
            }
            if mode.startswith("admission:"):
                field = mode.split(":", 1)[1]
                if field == "sandbox":
                    admitted[field] = {"type": "dangerFullAccess"}
                elif field == "instructionSources":
                    admitted[field] = ["unexpected instruction source"]
                elif field == "runtimeWorkspaceRoots":
                    admitted[field] = []
                else:
                    admitted[field] = "unexpected"
            emit(
                {
                    "id": request["id"],
                    "result": {
                        **admitted,
                    },
                }
            )
        elif method == "turn/start":
            if mode == "eof":
                return
            if mode == "malformed":
                sys.stdout.write('{"id":3,"result":\n')
                sys.stdout.flush()
                continue
            if mode == "duplicate-json":
                sys.stdout.write('{"id":3,"id":3,"result":{}}\n')
                sys.stdout.flush()
                continue
            if mode == "oversize-line":
                sys.stdout.write(" " * 512_002 + "\n")
                sys.stdout.flush()
                continue
            if mode == "stall":
                while True:
                    time.sleep(0.1)
            reply = {
                "id": request["id"],
                "result": {
                    "turn": {"id": turn_id, "status": "inProgress"},
                },
            }
            started = {
                "method": "turn/started",
                "params": {
                    "threadId": thread_id,
                    "turn": {"id": turn_id, "status": "inProgress"},
                },
            }
            if mode == "early-items":
                emit(started)
                emit(item())
                emit(reply)
            else:
                emit(reply)
                emit(started)
                if mode == "server-request":
                    emit(
                        {
                            "id": "unsafe-request",
                            "method": "item/tool/call",
                            "params": {
                                "threadId": thread_id,
                                "turnId": turn_id,
                                "tool": "shell",
                            },
                        }
                    )
                    continue
                if mode.startswith("native:"):
                    emit(item(mode.split(":", 1)[1]))
                    continue
                if mode == "wrong-turn":
                    emit(item(turn="other-turn"))
                    continue
                if mode == "sensitive-stderr":
                    sys.stderr.write("access_token=synthetic-stderr-secret\n")
                    sys.stderr.flush()
                    emit({"method": "error", "params": {"message": "synthetic-stderr-secret"}})
                    continue
                if mode == "wire-limit":
                    for _ in range(405):
                        emit({"method": "fixture/noop", "params": {"padding": "a" * 10_000}})
                    continue
                emit(item())
                if mode == "duplicate-final":
                    emit(item(identity="another-answer"))
                elif mode == "duplicate-item":
                    emit(item())
            final = {"id": turn_id, "status": "completed", "error": None}
            if mode == "failed-turn":
                final.update(status="failed", error={"message": "private synthetic failure"})
            if mode == "wrong-completion":
                final["id"] = "other-turn"
            emit({"method": "turn/completed", "params": {"threadId": thread_id, "turn": final}})


if __name__ == "__main__":
    main()
