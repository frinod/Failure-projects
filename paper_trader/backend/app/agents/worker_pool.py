"""
app/agents/worker_pool.py
=========================
Real worker-pool scaling for the "Hire Agent" control.

Unlike pure bookkeeping, this provides an ACTUAL concurrency pool: hiring a bot
grows the pool's worker count, and the universe scan dispatches per-symbol
analyses across those workers concurrently. More workers -> more parallel
symbol scans during volatile periods (the spec's use case).

Scope honesty
-------------
  Workers are threads (ThreadPoolExecutor), not separate OS processes. For this
  workload the heavy cost is network I/O (data fetch) plus light CPU, so
  threads give real concurrency benefit (I/O releases the GIL). This is genuine
  parallelism for the scan, not a fake animation. True multi-PROCESS scaling
  across machines would need a task queue (Celery/RQ) -- out of scope.

The pool is rebuilt when the hired count changes. Base size = CPU-reasonable
default; each hired instance of a scanning bot adds a worker.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Callable, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# Scanning bots whose hired instances add real workers.
_SCAN_BOTS = {"ChartBot", "CandleBot", "QuantBot", "NewsBot"}
_BASE_WORKERS = 4


class WorkerPool:
    """Thread-backed pool whose size tracks hired scanning-bot instances."""

    def __init__(self) -> None:
        self._executor: Optional[ThreadPoolExecutor] = None
        self._size = 0
        self._active = 0

    def _target_size(self) -> int:
        from app.agents.registry_status import hired_counts
        extra = sum(c for bot, c in hired_counts().items() if bot in _SCAN_BOTS)
        return _BASE_WORKERS + extra

    def _ensure(self) -> ThreadPoolExecutor:
        target = self._target_size()
        if self._executor is None or target != self._size:
            if self._executor is not None:
                self._executor.shutdown(wait=False)
            self._executor = ThreadPoolExecutor(max_workers=target,
                                                thread_name_prefix="scanbot")
            self._size = target
        return self._executor

    @property
    def size(self) -> int:
        self._ensure()
        return self._size

    @property
    def active(self) -> int:
        return self._active

    def map_scan(self, fn: Callable, items: List) -> List[Tuple]:
        """
        Run fn(item) across the pool concurrently; return (item, result) pairs.
        Used by the universe scan. Blocking call (run via asyncio.to_thread).
        """
        ex = self._ensure()
        futures = {ex.submit(fn, it): it for it in items}
        results: List[Tuple] = []
        from concurrent.futures import as_completed
        self._active = len(futures)
        try:
            for fut in as_completed(futures):
                it = futures[fut]
                try:
                    results.append((it, fut.result()))
                except Exception as exc:  # noqa: BLE001
                    results.append((it, {"error": str(exc)}))
        finally:
            self._active = 0
        return results

    def status(self) -> Dict:
        return {"pool_size": self.size, "base_workers": _BASE_WORKERS,
                "active": self._active, "scan_bots": sorted(_SCAN_BOTS)}


_pool: Optional[WorkerPool] = None


def get_worker_pool() -> WorkerPool:
    global _pool
    if _pool is None:
        _pool = WorkerPool()
    return _pool
