"""Summarize one measured interval. See docs/metric_contract.md."""

from __future__ import annotations

import math
from copy import deepcopy
from dataclasses import asdict, dataclass

from loco.metrics import jains_fairness


@dataclass(frozen=True)
class AgentWindow:
    """One wait per completion, outstanding work at close, and totals for this interval."""

    wait_ticks: tuple[int, ...]
    pending: int
    busy_slot_ticks: int
    successes: int
    cost: float


def benchmark_result(
    *,
    agents: dict[str, AgentWindow],
    ticks: int,
    capacity: int,
    seed: int,
    policy: str,
    workload: str,
    config: dict[str, object],
) -> dict[str, object]:
    """Summarize a fixed-capacity run, including an entry for every registered agent."""
    if ticks < 0 or capacity < 1:
        raise ValueError("Expected nonnegative ticks and positive capacity")
    for row in agents.values():
        if not 0 <= row.successes <= len(row.wait_ticks):
            raise ValueError("Successes must be a subset of completions")
        if min(row.pending, row.busy_slot_ticks, row.cost) < 0 or not math.isfinite(row.cost):
            raise ValueError("Expected nonnegative counts and finite nonnegative cost")
        if any(wait < 0 for wait in row.wait_ticks):
            raise ValueError("Negative wait")
    busy = sum(row.busy_slot_ticks for row in agents.values())
    if busy > ticks * capacity:
        raise ValueError("Busy time exceeds available capacity")
    waits = sorted(wait for row in agents.values() for wait in row.wait_ticks)
    successes = sum(row.successes for row in agents.values())
    cost = math.fsum(row.cost for row in agents.values())
    if not ticks and (waits or cost):
        raise ValueError("An empty interval cannot contain completions or cost")
    counts = [len(row.wait_ticks) for row in agents.values()]

    def percentile(p: int) -> int | None:
        # Nearest rank, converted to a zero-based index.
        return waits[(p * len(waits) - 1) // 100] if waits else None

    return {
        "seed": seed,
        "policy": policy,
        "workload": workload,
        "config": deepcopy(config),
        "ticks": ticks,
        "capacity": capacity,
        "agents": {key: asdict(row) for key, row in agents.items()},
        "throughput": len(waits) / ticks if ticks else None,
        "utilization": busy / (capacity * ticks) if ticks else None,
        "wait_ticks": {f"p{p}": percentile(p) for p in (50, 95, 99)},
        "completion_fairness": jains_fairness(counts),
        "starved_agents": [key for key, row in agents.items() if not row.wait_ticks],
        "cost_per_success": cost / successes if successes else None,
    }
