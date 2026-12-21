"""Closed-window scheduler metrics, including agents without service."""

import json

import pytest

from loco.benchmark import AgentWindow, benchmark_result
from loco.testing import SyncTestScheduler, mock_agent


def measure(agents, ticks=10, capacity=1):
    return benchmark_result(
        agents=agents, ticks=ticks, capacity=capacity, seed=7, policy="fifo",
        workload="burst", config={"preload": [2, 1]},
    )


def test_empty_window():
    result = measure({}, ticks=0)
    assert result["throughput"] is None
    assert result["utilization"] is None
    assert result["completion_fairness"] == 1.0
    assert result["starved_agents"] == []
    assert result["wait_ticks"] == {"p50": None, "p95": None, "p99": None}
    assert result["cost_per_success"] is None


def test_idle_interval_with_a_registered_agent():
    result = measure({"idle": AgentWindow((), 0, 0, 0, 0)})
    assert result["throughput"] == 0
    assert result["utilization"] == 0
    assert result["starved_agents"] == ["idle"]
    assert result["completion_fairness"] == 1
    assert result["cost_per_success"] is None


def test_no_completions_retains_idle_and_busy_agents():
    result = measure({
        "idle": AgentWindow((), pending=0, busy_slot_ticks=0, successes=0, cost=0),
        "busy": AgentWindow((), pending=1, busy_slot_ticks=6, successes=0, cost=2),
    })
    assert result["starved_agents"] == ["idle", "busy"]
    assert result["agents"]["idle"]["pending"] == 0
    assert result["agents"]["busy"]["pending"] == 1
    assert result["completion_fairness"] == 1.0
    assert result["throughput"] == 0
    assert result["utilization"] == 0.6
    assert result["cost_per_success"] is None
    assert all(v is None for v in result["wait_ticks"].values())


def test_partial_starvation_preserves_evidence_and_excludes_unfinished_waits():
    result = measure({
        "a": AgentWindow((4, 0), pending=0, busy_slot_ticks=3, successes=1, cost=5),
        "b": AgentWindow((), pending=1, busy_slot_ticks=1, successes=0, cost=2),
    }, capacity=2)
    assert result["completion_fairness"] == 0.5
    assert result["starved_agents"] == ["b"]
    assert result["wait_ticks"] == {"p50": 0, "p95": 4, "p99": 4}
    assert result["throughput"] == 0.2
    assert result["utilization"] == 0.2
    assert result["cost_per_success"] == 7
    saved = json.loads(json.dumps(result, allow_nan=False))
    assert saved["agents"]["a"]["wait_ticks"] == [4, 0]
    assert saved["agents"]["b"]["cost"] == 2
    assert (saved["policy"], saved["workload"], saved["seed"]) == ("fifo", "burst", 7)
    assert saved["config"] == {"preload": [2, 1]}
    assert (saved["ticks"], saved["capacity"]) == (10, 2)


def test_balanced_completions_and_pooled_nearest_ranks():
    result = measure({
        "a": AgentWindow(tuple(range(0, 100, 2)), 0, 50, 25, 50),
        "b": AgentWindow(tuple(range(1, 100, 2)), 0, 50, 25, 50),
    }, ticks=100)
    assert result["completion_fairness"] == 1.0
    assert result["starved_agents"] == []
    assert result["wait_ticks"] == {"p50": 49, "p95": 94, "p99": 98}
    assert result["throughput"] == result["utilization"] == 1.0
    assert result["cost_per_success"] == 2.0


def test_saved_run_survives_reusing_config_and_agent_maps():
    settings = {"rates": [0.25]}
    agents = {"a": AgentWindow((2,), 0, 1, 1, 3)}
    result = benchmark_result(
        agents=agents, seed=1, policy="loco", workload="steady", config=settings,
        capacity=1, ticks=4,
    )
    settings["rates"][0] = 0.75
    agents.clear()
    assert result["config"] == {"rates": [0.25]}
    assert result["agents"]["a"]["wait_ticks"] == (2,)


def test_one_tick_includes_the_unserved_agent():
    scheduler = SyncTestScheduler([mock_agent("a", 1), mock_agent("b", 1)], seed=42)
    scheduler.step()
    assert scheduler.jains_fairness() == 0.5
    scheduler.step()
    assert scheduler.jains_fairness() == 1.0


@pytest.mark.parametrize("row", [
    AgentWindow((0,), 0, 1, 2, 1),
    AgentWindow((-1,), 0, 1, 0, 1),
    AgentWindow((), 0, 11, 0, 0),
    AgentWindow((), 0, 0, 0, float("nan")),
])
def test_invalid_outcomes(row):
    with pytest.raises(ValueError):
        measure({"a": row})
