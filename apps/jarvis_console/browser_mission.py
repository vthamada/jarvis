"""Browser lab host. No background service on import or automatic startup."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from uuid import uuid4

from apps.jarvis_console.bootstrap import ensure_src_paths

ensure_src_paths()

from job_service.browser_missions import (  # noqa: E402
    FINAL,
    IMAGE,
    JOB,
    ORDERS,
    BrowserMissions,
    JobStoreError,
    digest,
)

from apps.jarvis_api.agent_profiles import AgentProfiles  # noqa: E402
from apps.jarvis_api.browser_delegation import (  # noqa: E402
    bind_agents,
    check_agents,
    find_review,
    propose_reviewer,
    review_order,
)
from apps.jarvis_console.voice_pilot import _isolated_core  # noqa: E402
from tools.browser_broker import BrowserError, run_browser  # noqa: E402


def host_ready():
    """Keep 2 GiB for the host besides the guest's full memory ceiling."""
    from apps.jarvis_console.local_start_check import _memory

    try:
        ram, margin = _memory()
    except Exception:
        return False
    return all(type(n) is int and n >= 2048 + 768 for n in (ram, margin))


class BrowserTeam:
    """One trusted host workspace; no browser-originated grants or general model tool."""

    def __init__(self, profiles, queue, image_id, *, capabilities=None):
        if not IMAGE.fullmatch(image_id):
            raise ValueError
        self.profiles = profiles
        self.queue = queue
        self.image = image_id
        self._capabilities = capabilities

    def suggest(self, job, order, *, group_id, reader_id, reviewer_id):
        # Legacy workspaces have a single, manual catalog reviewer.
        skills = self._capabilities if self._capabilities is not None else {
            reviewer_id: "catalog-v1",
        }
        return propose_reviewer(self.profiles, group_id=group_id, reader_id=reader_id,
                                capabilities=skills, mission_id=job, order_id=order)

    def submit(self, job, order, *, group_id, reader_id, reviewer_id, authorized=False,
               delegate=False, ttl=300, proposal=None):
        if (authorized is not True or delegate is not True or not JOB.fullmatch(job)
                or order not in ORDERS or type(ttl) is not int or not 15 <= ttl <= 900):
            raise ValueError
        decision = None
        if proposal is not None:
            decision = self.suggest(job, order, group_id=group_id, reader_id=reader_id,
                                    reviewer_id=reviewer_id)
            if decision["status"] != "proposed" or decision["fingerprint"] != proposal:
                raise ValueError
            reviewer_id = decision["reviewer_id"]
        binding = bind_agents(self.profiles, group_id=group_id, reader_id=reader_id,
                              reviewer_id=reviewer_id, mission_id=job, order_id=order,
                              consent=delegate, proposal=decision, approved_fingerprint=proposal)
        self.queue.register_browser(binding, self.image, ttl=ttl)
        return self.status(job)

    def status(self, job):
        row = self.queue.inspect(job)
        mandate = row["mandate"]
        binding = mandate["binding"]
        if mandate["image_id"] != self.image:
            raise ValueError
        view = dict(mission_id=job, order_id=binding["order_id"], status=row["state"],
                    dispatches=row["dispatches"], cancel_requested=bool(row["cancelled"]),
                    reason=row["reason"], deadline=row["deadline"])
        if row["state"] in ("partial", "completed"):
            receipt = find_review(self.profiles, binding, mission_id=job, order_id=view["order_id"])
            expected = "verified" if row["state"] == "completed" else "missing"
            obs = row["observation"]
            if (not receipt or receipt != row["result"] or receipt["status"] != expected
                    or row["dispatches"] != 1 or row["cancelled"]
                    or obs != dict(catalog="orders-v1", order_id=view["order_id"],
                                   status="found" if expected == "verified" else "missing",
                                   quote=receipt["quote"])):
                raise ValueError
            view["review"] = receipt
            view["receipt"] = digest([row["fingerprint"], obs, receipt])
            view["artifact"] = obs["quote"] if row["state"] == "completed" else None
            if not view["artifact"]:
                view["gap"] = "order_not_found"
        return view

    def panel(self, *, cancel=None):
        """Only the pinned, synthetic workspace; never relay mandates or raw DOM."""
        jobs = self.queue.recent_ids()
        if cancel is not None:
            if cancel not in jobs:
                raise ValueError
            self.status(cancel)  # includes the host's image fence
            self.queue.cancel_browser(cancel)
        keys = ("mission_id", "order_id", "status", "dispatches", "cancel_requested",
                "artifact", "receipt", "gap")
        return [{key: view.get(key) for key in keys} for view in map(self.status, jobs)]

    def run(self, job):
        row = self.queue.inspect(job)
        if row["mandate"]["image_id"] != self.image:
            raise ValueError
        if row["state"] in FINAL:
            return self.status(job)
        if (row["state"] == "queued" and self.queue._now() < row["deadline"]
                and not host_ready()):
            return dict(self.status(job), deferred="host_headroom")
        claim = self.queue.claim_browser(job)
        if claim:
            self._dispatch(claim)
        # A new process may finish an observed task without another browser.
        with self.queue.review_window(job) as checkpoint:
            if checkpoint:
                row, result = checkpoint
                binding = row["mandate"]["binding"]
                try:
                    result.update(review_order(
                        self.profiles, binding, mission_id=job, order_id=binding["order_id"],
                        observation=row["observation"],
                    ))
                except ValueError:
                    result["status"] = "refused"
        return self.status(job)

    def _dispatch(self, row):
        job = row["id"]
        binding = row["mandate"]["binding"]

        def cancelled():
            return self.queue.stopped(job)

        try:
            check_agents(self.profiles, binding)
            remaining = int(row["deadline"] - self.queue._now())
            if remaining < 1:
                raise BrowserError("timeout")
            if cancelled():
                raise BrowserError("cancelled")
            observation = run_browser(
                {"catalog": "orders-v1", "order_id": binding["order_id"]},
                image_id=self.image, timeout_seconds=min(remaining, 85), cancelled=cancelled,
            )
        except BrowserError as exc:
            self.queue.record(job, failure=exc.code)
        except ValueError:
            self.queue.record(job, failure="scope_refused")
        else:
            self.queue.record(job, observation=observation)

    def work(self, *, maximum=1, wait=0):
        """Bounded foreground queue, including future submissions; never renew a mandate."""
        if (type(maximum) is not int or not 1 <= maximum <= 8
                or type(wait) is not int or not 0 <= wait <= 300):
            raise ValueError
        end = time.monotonic() + wait
        count = 0
        while count < maximum:
            jobs = self.queue.pending(1)
            if not jobs:
                if time.monotonic() >= end:
                    break
                time.sleep(min(0.5, max(0, end - time.monotonic())))
                continue
            outcome = self.run(jobs[0])
            if outcome.get("deferred") == "host_headroom" and time.monotonic() < end:
                # Only poll the host, before any claim; never replay a dispatch.
                time.sleep(min(3, max(0, end - time.monotonic())))
                continue
            yield outcome
            count += 1
            if outcome["status"] in ("uncertain", "queued", "started"):
                break


def _open(folder, image_id, initialize):
    if not folder.is_absolute() or folder.resolve() != folder or not IMAGE.fullmatch(image_id):
        raise ValueError
    marker = folder / "browser-team.json"
    if initialize:
        folder.mkdir(mode=0o700)
        profiles = AgentProfiles(_isolated_core(folder), authorized=True)
        ids = [profiles.create_agent(name=name, role=name, model_ref="default")["agent_id"]
               for name in ("Leitor", "Revisor", "Especialista em pedidos")]
        group = profiles.create_group(title="Pedidos", agent_ids=ids)
        route = dict(group_id=group["group_id"], reader_id=ids[0], reviewer_id=ids[1])
        capabilities = {ids[1]: "catalog-v1", ids[2]: "orders-v1"}
        with marker.open("x", encoding="utf-8") as f:
            json.dump({"image_id": image_id, "route": route, "capabilities": capabilities}, f)
    else:
        if not marker.is_file() or marker.resolve() != marker:
            raise ValueError
        settings = json.loads(marker.read_text(encoding="utf-8"))
        if image_id != settings["image_id"]:
            raise ValueError
        route = settings["route"]
        capabilities = settings.get("capabilities")
        profiles = AgentProfiles(_isolated_core(folder), authorized=True)
    return BrowserTeam(profiles, BrowserMissions(folder / "browser.db"), image_id,
                       capabilities=capabilities), route


def _web(team, workspace):
    """Separate paired Pulse instance. The worker and grants remain host-only."""
    from apps.jarvis_api.analysis_service import AnalysisService
    from apps.jarvis_api.local_server import create_server

    service = AnalysisService(workspace / "pulse")
    try:
        with create_server(service, browser_panel=team.panel) as server:
            print(f"http://127.0.0.1:{server.server_port}/", flush=True)
            print(f"Código local de uso único (120 s): {server.auth.pairing_secret}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        service.close()


def main(argv=None):
    parser = argparse.ArgumentParser(allow_abbrev=False, description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--image-id", required=True)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    suggest = commands.add_parser("suggest", allow_abbrev=False)
    suggest.add_argument("order", choices=ORDERS)
    suggest.add_argument("--id", required=True)
    submit = commands.add_parser("submit", allow_abbrev=False)
    submit.add_argument("order", choices=ORDERS)
    submit.add_argument("--proposal", help="Exact fingerprint from suggest for this order and ID")
    submit.add_argument("--authorize-read", action="store_true", required=True)
    submit.add_argument("--authorize-review", action="store_true", required=True)
    submit.add_argument("--ttl", type=int, default=300)
    submit.add_argument("--id", required=True)
    for command in ("status", "cancel", "run"):
        commands.add_parser(command).add_argument("id")
    commands.add_parser("web")
    worker = commands.add_parser("work", allow_abbrev=False)
    worker.add_argument("--maximum", type=int, default=1)
    worker.add_argument("--wait", type=int, default=0)
    opts = parser.parse_args(argv)

    def emit(item):
        print(json.dumps(item, ensure_ascii=True, sort_keys=True), flush=True)

    try:
        team, route = _open(opts.workspace, opts.image_id, opts.action == "init")
        if opts.action == "init":
            emit(dict(route, next_id="browser-" + uuid4().hex))
        elif opts.action == "suggest":
            emit(team.suggest(opts.id, opts.order, **route))
        elif opts.action == "submit":
            emit(team.submit(opts.id, opts.order, **route, authorized=opts.authorize_read,
                             delegate=opts.authorize_review, ttl=opts.ttl, proposal=opts.proposal))
        elif opts.action == "web":
            _web(team, opts.workspace)
        elif opts.action == "work":
            for result in team.work(maximum=opts.maximum, wait=opts.wait):
                emit(result)
        else:
            if not JOB.fullmatch(opts.id):
                raise ValueError
            if opts.action == "cancel":
                team.queue.cancel_browser(opts.id)
            emit(team.run(opts.id) if opts.action == "run" else team.status(opts.id))
        return 0
    except JobStoreError as exc:
        emit({"error": str(exc)})
    except (ValueError, OSError, KeyError, TypeError, RuntimeError, KeyboardInterrupt):
        emit({"error": "browser_mission_refused"})
    return 2


if __name__ == "__main__":
    sys.exit(main())
