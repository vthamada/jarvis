"""Two independent, host-selected synthetic analysts. Not a provider or grant.

No model receives a connector or ledger. Only complete numeric briefs can be
offered to the existing Core report reader; partials remain visible to the host.
"""

import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event

from apps.jarvis_console.mission_items import run_items


@dataclass(frozen=True)
class Metric:
    items: tuple[str, ...]
    allowed: frozenset[str]


def _summarize(name, batch):
    values = [r["value"] for r in batch["results"].values() if r["quality"] == "known"]
    if name == "volume":
        return f"Volume confirmado: {sum(values)} unidades em {len(values)} itens."
    return f"Maior espera observada: {max(values)} ms em {len(values)} itens."


def prepare_brief(path: Path, *, project: str, task: str, snapshot: str, volume: Metric,
                  latency: Metric, read, now: int, cancelled: Event, after_commit=None):
    """Bounded pilot: two lanes; at most 64 item slots and 3 attempts per slot.

    read(metric, item) is a trusted, scope-bound synthetic port. The host must
    assign a new snapshot when the source changes. No concurrent Core access.
    """
    metrics = {"volume": volume, "latency": latency}
    if (type(task) is not str or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,96}", task)
            or not isinstance(cancelled, Event) or not callable(read)
            or (after_commit is not None and not callable(after_commit))):
        raise ValueError("mission_brief_contract")
    for metric in metrics.values():
        if (type(metric) is not Metric or type(metric.items) is not tuple
                or not 1 <= len(metric.items) <= 32 or type(metric.allowed) is not frozenset
                or any(type(item) is not str or not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,128}", item)
                       for item in metric.items)
                or not metric.allowed.issubset(metric.items)
                or len(set(metric.items)) != len(metric.items)):
            raise ValueError("mission_brief_metric")

    def collect(name):
        metric = metrics[name]
        return run_items(
            path, project=project, task=f"brief:{task}:{name}", snapshot=snapshot,
            items=metric.items, read=partial(_read_metric, read, name), now=now,
            allowed=metric.allowed,
            cancelled=cancelled, after_commit=partial(after_commit, name) if after_commit else None,
        )

    with ThreadPoolExecutor(max_workers=2, thread_name_prefix="mission-read") as pool:
        batches = dict(zip(metrics, pool.map(collect, metrics), strict=True))
    states = {batch["status"] for batch in batches.values()}
    if cancelled.is_set():
        states.add("cancelled")
    priority = ("cancelled", "review", "waiting", "partial", "complete")
    status = next(s for s in priority if s in states)
    reports = {}
    if status == "complete":
        reports = {name: _summarize(name, batch) for name, batch in batches.items()}
    return {
        "status": status, "batches": batches, "reports": reports,
        "digests": {name: sha256(text.encode()).hexdigest() for name, text in reports.items()},
        "attempts": sum(len(batch["receipts"]) for batch in batches.values()),
    }


def _read_metric(read, name, item):
    value = read(name, item)
    if type(value) is int and value < 0:
        return None  # No negative units or delays in this contract.
    return value


@contextmanager
def mission_reports(path: Path, *, approved: bool, **options):
    """Prepare ephemeral synthetic inputs, not permission to dispatch to any model.

    The trusted host holds the context open until the last Core reader closes.
    Never project the item list, raw receipts, or an incomplete pair into files.
    """
    if approved is not True:
        raise PermissionError("mission_approval_required")
    brief = prepare_brief(path, **options)
    reports = {}
    if brief["status"] != "complete":
        yield brief, reports
        return
    with TemporaryDirectory(dir=path.parent, prefix="mission-reports-") as directory:
        for name, text in brief["reports"].items():
            target = Path(directory) / (name + ".txt")
            with target.open("xb") as stream:
                stream.write(text.encode("utf-8"))
            reports[name] = target
        yield brief, reports
