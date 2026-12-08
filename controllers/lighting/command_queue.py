# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Command admission for the existing lighting controller event loop."""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from dataclasses import dataclass
from threading import Lock

from common.logging.structured import operation
from ui.lighting.lighting_values import LightingOperation


@dataclass(slots=True)
class _Command:
    run: Callable[[], Awaitable[None]]
    result: Future[None]
    operation_id: str | None
    key: LightingOperation | None


class LightingCommandQueue:
    """Serialize commands and collapse trailing unstarted slider updates."""

    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._lock = Lock()
        self._pending: deque[_Command] = deque()
        self._running = False
        self._closed = False

    def submit(
        self,
        run: Callable[[], Awaitable[None]],
        operation_id: str | None,
        key: LightingOperation | None = None,
    ) -> Future[None]:
        result: Future[None] = Future()
        superseded: Future[None] | None = None
        with self._lock:
            if self._closed:
                result.set_exception(RuntimeError("lighting controller is closed"))
                return result
            if key is not None:
                for command in reversed(self._pending):
                    if command.key is None:
                        break
                    if command.key is key:
                        self._pending.remove(command)
                        superseded = command.result
                        break
            self._pending.append(_Command(run, result, operation_id, key))
            if not self._running:
                self._running = True
                self._loop.call_soon_threadsafe(self._start)
        if superseded is not None:
            superseded.cancel()
        return result

    def _start(self) -> None:
        self._loop.create_task(self._drain())

    async def _drain(self) -> None:
        while True:
            with self._lock:
                if not self._pending:
                    self._running = False
                    return
                command = self._pending.popleft()
            if not command.result.set_running_or_notify_cancel():
                continue
            try:
                with operation(command.operation_id):
                    await command.run()
            except asyncio.CancelledError:
                command.result.set_exception(RuntimeError("lighting controller shut down"))
                raise
            except Exception as error:
                command.result.set_exception(error)
            else:
                command.result.set_result(None)

    def shutdown(self, finalize: Callable[[], Awaitable[None]]) -> Future[None]:
        """Cancel queued work and run cleanup after an active command finishes."""
        result: Future[None] = Future()
        with self._lock:
            self._closed = True
            pending = tuple(self._pending)
            self._pending.clear()
            self._pending.append(_Command(finalize, result, None, None))
            if not self._running:
                self._running = True
                self._loop.call_soon_threadsafe(self._start)
        for command in pending:
            command.result.cancel()
        return result

    def cancel_pending(self) -> None:
        """Resolve anything still queued after the event loop has stopped."""
        with self._lock:
            pending = tuple(self._pending)
            self._pending.clear()
        for command in pending:
            command.result.cancel()
