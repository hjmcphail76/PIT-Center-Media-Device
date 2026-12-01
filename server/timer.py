import asyncio
import contextlib
import math
import time
from typing import Awaitable, Callable


class MatchTimer:
    """A countdown timer that reports its progress through a callback.

    This is a class because the timer has to remember things between calls:
    the running background task, the configured duration, and how many seconds
    are left. A group of functions would need global variables for that.

    The timer knows nothing about WebSockets. It just calls `on_tick(remaining)`
    whenever the whole-second value changes, and main.py decides what to do
    with that (broadcast it to the browsers).
    """

    def __init__(self, duration: int, on_tick: Callable[[int], Awaitable[None]]):
        self.duration = duration      # seconds in a full match
        self.remaining = duration     # seconds left right now
        self._on_tick = on_tick
        self._task: asyncio.Task | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        """Begin a countdown from the full duration. Ignored if already running,
        so a double-tap on the tablet can't restart the match."""
        if self.running:
            return
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """Stop the countdown and reset it to the full duration."""
        if self._task is not None:
            self._task.cancel()
            # Wait for the cancelled task to actually finish, so it can't send
            # one last stale tick after our reset tick below.
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.remaining = self.duration
        await self._on_tick(self.remaining)

    async def _run(self) -> None:
        # Compare against a fixed end time instead of doing sleep(1) in a loop,
        # so small delays can't pile up into drift over a 2:30 match.
        end = time.monotonic() + self.duration
        last = None
        while True:
            self.remaining = max(0, math.ceil(end - time.monotonic()))
            if self.remaining != last:
                await self._on_tick(self.remaining)
                last = self.remaining
            if self.remaining == 0:
                break
            await asyncio.sleep(0.1)
