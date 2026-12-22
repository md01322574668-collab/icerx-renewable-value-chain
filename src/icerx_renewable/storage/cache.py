"""Read-lock-free atomic storage primitives and asynchronous refresh coordination."""

from __future__ import annotations

import asyncio
import os
import tempfile
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Generic, TypeVar

from filelock import FileLock
from filelock import Timeout as FileLockTimeout

T = TypeVar("T")


def atomic_write_text(path: Path, content: str) -> None:
    """Readers see the complete old or new payload; no partial in-place write."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix="icerx-",
            suffix=".tmp",
            delete=False,
        ) as file:
            temporary = Path(file.name)
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


class CacheLockUnavailable(OSError):
    """The cache directory cannot support a writer lock."""


class CacheLockTimeout(TimeoutError):
    """A writer did not finish within the refresh wait budget."""


@asynccontextmanager
async def refresh_lock(path: Path, *, timeout: float = 60.0) -> AsyncIterator[None]:
    """Cross-process writer lock. Readers never call or wait on this lock.

    Nonblocking acquisition and cancellable sleep avoid parking an asyncio
    worker thread with an orphaned lock if its caller cancels.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = FileLock(str(path) + ".refresh.lock")
    except OSError as error:
        raise CacheLockUnavailable("Cannot prepare cache writer lock") from error
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        try:
            lock.acquire(timeout=0)
        except FileLockTimeout:
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise CacheLockTimeout("Timed out waiting for another cache refresh") from None
            await asyncio.sleep(min(0.05, remaining))
        except OSError as error:
            raise CacheLockUnavailable("Cannot acquire cache writer lock") from error
        else:
            break
    try:
        yield
    finally:
        lock.release()


class SingleFlight(Generic[T]):
    """Share one in-flight asyncio task per key and loop, including failures.

    The tiny threading lock protects only the task map. It never covers user
    work, cache reads or network I/O. The cross-process writer lock plus cache
    revision checks cover callers in different loops/worker processes.
    """

    def __init__(self) -> None:
        self._guard = Lock()
        self._tasks: dict[tuple[asyncio.AbstractEventLoop, str], asyncio.Task[T]] = {}

    async def run(self, key: str, work: Callable[[], Awaitable[T]]) -> T:
        identity = (asyncio.get_running_loop(), key)
        with self._guard:
            current = self._tasks.get(identity)
            if current is None or current.done():

                async def execute() -> T:
                    return await work()

                current = asyncio.create_task(execute())
                self._tasks[identity] = current

                def clean(finished: asyncio.Task[T]) -> None:
                    # Retrieve an orphaned exception to avoid event-loop
                    # warnings when every waiting request was cancelled.
                    if not finished.cancelled():
                        finished.exception()
                    with self._guard:
                        if self._tasks.get(identity) is finished:
                            del self._tasks[identity]

                current.add_done_callback(clean)
        return await asyncio.shield(current)
