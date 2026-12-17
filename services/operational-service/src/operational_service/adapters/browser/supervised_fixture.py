"""In-process handoff for the isolated loopback fixture, not a desktop controller.

Only a trusted host calls the control methods. A view is a local freshness fence,
not authentication, a Core grant, or a serializable command. Taking over cancels
pending work; it cannot undo a GET already sent. Handing back arms ONE new GET.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

from .fixture_reader import (
    FixtureHttpReader,
    FixtureObservation,
    FixtureReadRequest,
    FixtureReadScope,
    ReadLimits,
    _Refused,
)


@dataclass(frozen=True, eq=False, slots=True)
class ControlView:
    mode: str
    revision: int


class _GuardedReader(FixtureHttpReader):
    def __init__(self, scope, limits, lock):
        super().__init__(scope, limits)
        self._lock = lock

    def _send(self, connection, request, cancel):
        # Linearize the final check and bounded dispatch with the human's stop.
        # Never hold the lock while receiving the response.
        with self._lock:
            if cancel is None or cancel.is_set():
                raise _Refused("cancelled")
            super()._send(connection, request, cancel)


class SupervisedFixture:
    """One immutable scope per host-controlled instance; no background work."""

    def __init__(self, scope: FixtureReadScope, limits: ReadLimits | None = None):
        self._lock = threading.Lock()
        self._reader = _GuardedReader(scope, limits, self._lock)
        self._view = ControlView("paused", 0)
        self._active: threading.Event | None = None

    def view(self) -> ControlView:
        with self._lock:
            return self._view

    def _advance(self, mode: str) -> ControlView:
        self._view = ControlView(mode, self._view.revision + 1)
        return self._view

    def pause(self) -> ControlView:
        with self._lock:
            if self._active is not None:
                self._active.set()
            return self._advance("human" if self._view.mode == "human" else "paused")

    def take_over(self) -> ControlView:
        with self._lock:
            if self._active is not None:
                self._active.set()
            return self._advance("human")

    def hand_back(self, view: ControlView, *, consent: bool) -> ControlView:
        with self._lock:
            if (consent is not True or view is not self._view or self._active is not None
                    or self._view.mode not in {"human", "paused"}):
                raise ValueError("fixture_handoff_refused")
            return self._advance("armed")

    def observe(self, view: ControlView, request: FixtureReadRequest) -> FixtureObservation:
        with self._lock:
            if view is not self._view or self._view.mode != "armed":
                return FixtureObservation("refused", "fixture_control_required")
            self._active = cancel = threading.Event()
            self._advance("reading")
        try:
            result = self._reader.observe(request, cancel=cancel)
        finally:
            with self._lock:
                self._active = None
                interrupted = cancel.is_set()
                if not interrupted:
                    self._advance("paused")
        if interrupted:
            return FixtureObservation("cancelled", "cancelled")
        return result
