"""Owned stdio peer only. No socket, Codex, model or credential-store access.

Used only via an injected process factory, which must remain non-live evidence.
The only files written are synthetic request log/PID markers supplied by tests.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

SYNTHETIC_EMAIL = "private-native-fixture@example.invalid"
SYNTHETIC_ACCOUNT_ID = "workspace-native-fixture-sensitive"
FINAL_TEXT = "Conversa sintética local concluída."


def main():
    mode, log_path, pid_path = sys.argv[1:]
    Path(pid_path).write_text(str(os.getpid()), encoding="ascii")
    logged_in = not (mode.startswith("login-") or mode == "account-null")
    thread_serial = 0
    account_reads = 0
    login_id = "fixture-login"

    def emit(value):
        sys.stdout.write(json.dumps(value, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    def result(request, value):
        emit({"id": request["id"], "result": value})

    def stall():
        while True:
            time.sleep(0.05)

    def completed_login(*, success=True, identity=None):
        return {
            "method": "account/login/completed",
            "params": {
                "loginId": identity or login_id,
                "success": success,
                "error": None if success else "synthetic-sensitive-login-detail",
                "onboardingEntrypoint": None,
            },
        }

    for line in sys.stdin:
        request = json.loads(line)
        with Path(log_path).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(request, ensure_ascii=False) + "\n")
        method, params = request.get("method"), request.get("params", {})
        if method == "initialize":
            if mode == "initialize-stall":
                stall()
            if mode == "initialize-native-item":
                emit(
                    {
                        "method": "item/started",
                        "params": {"item": {"type": "commandExecution", "id": "early-native"}},
                    }
                )
            result(
                request,
                {
                    "userAgent": "owned-native-fixture/0.166.0-alpha.5.1",
                    "codexHome": os.environ.get("CODEX_HOME", ""),
                    "platformFamily": "windows",
                    "platformOs": "windows",
                },
            )
        elif method == "initialized":
            continue
        elif method == "account/login/start":
            if mode == "login-start-stall":
                stall()
            if mode == "login-api-key-result":
                result(request, {"type": "apiKey"})
                continue
            auth_url = "https://auth.openai.com/oauth/authorize?state=synthetic-private-state"
            if mode == "login-untrusted-url":
                auth_url = "https://untrusted.example.invalid/authorize"
            response = {"type": "chatgpt", "loginId": login_id, "authUrl": auth_url}
            logged_in = mode != "login-failed"
            completion = completed_login(success=logged_in)
            if mode == "login-success-with-error":
                completion["params"]["error"] = "synthetic-sensitive-login-detail"
            if mode == "login-wrong-id":
                completion = completed_login(identity="unrelated-login")
            if mode == "login-early":
                emit(completion)
                result(request, response)
            else:
                result(request, response)
                if mode != "login-wait-stall":
                    emit(completion)
        elif method == "account/login/cancel":
            result(request, {"status": "canceled"})
        elif method == "account/read":
            account_reads += 1
            if mode == "account-read-stall":
                stall()
            account = None
            routing = None
            if mode == "account-api-key":
                account = {"type": "apiKey"}
            elif logged_in:
                account = {
                    "type": "chatgpt",
                    "email": SYNTHETIC_EMAIL,
                    "planType": "plus",
                    "workspaceName": "Synthetic private fixture",
                }
                routing = {
                    "chatgptAccountId": SYNTHETIC_ACCOUNT_ID,
                    "backendOrigin": "https://chatgpt.com",
                    "accountRoutingOverride": "NO_CONSTRAINT",
                }
                if mode == "account-email-fallback":
                    routing = None
                elif mode == "account-routing-base-instead-of-origin":
                    routing["backendOrigin"] = "https://chatgpt.com/backend-api/codex"
                elif mode == "account-routing-foreign-origin":
                    routing["backendOrigin"] = "https://untrusted.example.invalid"
                elif mode == "account-identity-unavailable":
                    routing = None
                    account["email"] = None
                elif mode == "account-changing" and account_reads > 1:
                    routing["chatgptAccountId"] = "different-native-fixture-account"
            result(
                request,
                {
                    "account": account,
                    "requiresOpenaiAuth": mode != "account-no-auth-required",
                    "workspaceRouting": routing,
                },
            )
        elif method == "model/list":
            model = "not-the-authorized-model" if mode == "wrong-model-catalog" else "gpt-6.1-sol"
            result(
                request,
                {
                    "data": [
                        {
                            "id": model,
                            "model": model,
                            "displayName": "Synthetic model",
                            "description": "Owned fake peer; never an account catalog",
                            "hidden": False,
                            "isDefault": True,
                            "defaultReasoningEffort": "low",
                            "supportedReasoningEfforts": [
                                {"reasoningEffort": "low", "description": "Synthetic"}
                            ],
                        }
                    ],
                    "nextCursor": None,
                },
            )
        elif method == "thread/start":
            thread_serial += 1
            thread_id, cwd = f"fixture-thread-{thread_serial}", params["cwd"]
            provider = "jarvis_plan" if mode == "admission-provider" else "openai"
            model = "other-model" if mode == "admission-model" else "gpt-6.1-sol"
            admitted = {
                "model": model,
                "modelProvider": provider,
                "cwd": cwd,
                "runtimeWorkspaceRoots": [cwd],
                "instructionSources": [],
                "approvalPolicy": "never",
                "approvalsReviewer": "user",
                "activePermissionProfile": None,
                "sandbox": {"type": "readOnly", "networkAccess": False},
                "thread": {
                    "id": thread_id,
                    "sessionId": thread_id,
                    "model": model,
                    "modelProvider": provider,
                    "cwd": cwd,
                    "ephemeral": True,
                    "path": None,
                    "turns": [],
                    "forkedFromId": None,
                    "parentThreadId": None,
                    "cliVersion": "0.166.0-alpha.5.1",
                    "environments": [
                        {"environmentId": "local", "cwd": cwd, "runtimeWorkspaceRoots": [cwd]}
                    ],
                },
            }
            if mode == "admission-instructions":
                admitted["instructionSources"] = ["untrusted/AGENTS.md"]
            elif mode == "admission-write":
                admitted["sandbox"] = {"type": "workspaceWrite", "networkAccess": False}
            elif mode == "admission-network":
                admitted["sandbox"]["networkAccess"] = True
            elif mode == "admission-persistent":
                admitted["thread"]["ephemeral"] = False
            elif mode == "admission-remote-environment":
                admitted["thread"]["environments"][0]["environmentId"] = "remote"
            elif mode == "admission-multiple-environments":
                admitted["thread"]["environments"].append(
                    {"environmentId": "remote", "cwd": cwd, "runtimeWorkspaceRoots": [cwd]}
                )
            result(request, admitted)
        elif method == "turn/start":
            if mode == "turn-eof":
                return
            if mode == "turn-stall":
                stall()
            if mode == "turn-malformed":
                sys.stdout.write('{"id":\n')
                sys.stdout.flush()
                continue
            if mode == "turn-duplicate-json":
                sys.stdout.write('{"id":1,"id":1,"result":{}}\n')
                sys.stdout.flush()
                continue
            thread_id, turn_id = params["threadId"], f"fixture-turn-{thread_serial}"
            result(request, {"turn": {"id": turn_id, "status": "inProgress"}})
            emit(
                {
                    "method": "turn/started",
                    "params": {
                        "threadId": thread_id,
                        "turn": {"id": turn_id, "status": "inProgress"},
                    },
                }
            )
            if mode == "native-shell-request":
                emit(
                    {
                        "id": "unsafe-request",
                        "method": "item/commandExecution/requestApproval",
                        "params": {
                            "threadId": thread_id,
                            "turnId": turn_id,
                            "command": "synthetic-not-executed",
                        },
                    }
                )
                continue
            if mode.startswith("native-item:"):
                emit(
                    {
                        "method": "item/completed",
                        "params": {
                            "threadId": thread_id,
                            "turnId": turn_id,
                            "item": {"type": mode.split(":", 1)[1], "id": "native-action"},
                        },
                    }
                )
                continue
            text = FINAL_TEXT
            if mode == "sensitive-stderr":
                sys.stderr.write("access_token=synthetic-fixture-secret\n")
                sys.stderr.flush()
                emit({"method": "error", "params": {"message": "synthetic-fixture-secret"}})
                continue
            item = {
                "type": "agentMessage",
                "id": "fixture-final",
                "phase": "final_answer",
                "text": text,
            }
            emit(
                {
                    "method": "item/completed",
                    "params": {
                        "threadId": thread_id,
                        "turnId": turn_id,
                        "item": item,
                    },
                }
            )
            if mode == "turn-duplicate-final":
                emit(
                    {
                        "method": "item/completed",
                        "params": {
                            "threadId": thread_id,
                            "turnId": turn_id,
                            "item": {**item, "id": "other-final"},
                        },
                    }
                )
            emit(
                {
                    "method": "turn/completed",
                    "params": {
                        "threadId": thread_id,
                        "turn": {
                            "id": turn_id,
                            "status": "completed",
                            "error": None,
                            "items": [item],
                        },
                    },
                }
            )
        elif method == "turn/interrupt":
            result(request, {})
        elif "id" in request:
            emit(
                {
                    "id": request["id"],
                    "error": {"code": -32601, "message": "unsupported synthetic method"},
                }
            )


if __name__ == "__main__":
    main()
