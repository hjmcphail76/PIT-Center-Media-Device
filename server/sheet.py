import asyncio
import contextlib
import csv
import io
import logging
import urllib.request
from typing import Awaitable, Callable

log = logging.getLogger("sheet")


def clean_rows(raw_rows) -> list[list[str]]:
    """Tidy the raw CSV: trim whitespace, drop rows that are completely empty,
    and drop columns that are completely empty."""
    rows = [[cell.strip() for cell in row] for row in raw_rows]
    rows = [row for row in rows if any(row)]  # an empty string counts as False
    if not rows:
        return []

    # Pad short rows so every row has the same number of cells.
    width = max(len(row) for row in rows)
    rows = [row + [""] * (width - len(row)) for row in rows]

    keep = [i for i in range(width) if any(row[i] for row in rows)]
    return [[row[i] for i in keep] for row in rows]


class SheetWatcher:
    """Polls a Google Sheet (as CSV) and calls `on_change(rows)` whenever the
    cleaned contents differ from last time.

    Like MatchTimer, this knows nothing about WebSockets. main.py decides what
    to do with a change (broadcast it to the displays). Only the server talks
    to Google, no matter how many displays are open.
    """

    def __init__(
        self,
        url: str,
        interval: float,
        on_change: Callable[[list[list[str]]], Awaitable[None]],
    ):
        self.url = url
        self.interval = interval          # seconds between checks
        self.rows: list[list[str]] = []   # latest cleaned data (header first)
        self._on_change = on_change
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _fetch(self) -> list[list[str]]:
        # Blocking network call. _run() runs it in a worker thread so it can't
        # freeze the server (timers, WebSockets) while waiting on Google.
        with urllib.request.urlopen(self.url, timeout=10) as response:
            text = response.read().decode("utf-8-sig")  # -sig drops any BOM
        return clean_rows(csv.reader(io.StringIO(text)))

    async def _run(self) -> None:
        while True:
            try:
                rows = await asyncio.to_thread(self._fetch)
                if rows != self.rows:
                    self.rows = rows
                    await self._on_change(rows)
            except Exception as err:
                # Network hiccup, Google error, etc. Keep the last good data
                # on screen and try again next time.
                log.warning("Sheet fetch failed: %s", err)
            await asyncio.sleep(self.interval)
