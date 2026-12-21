# Scheduler benchmark metrics

One `loco.benchmark.benchmark_result` describes one policy, workload and seed
over `ticks` logical ticks at fixed `capacity`. Start a fresh interval at tick
zero and stop before tick `ticks`. Keep a full configuration in the JSON-compatible `config` field,
including resolved policy parameters, load, arrivals, initial queues, and cost unit.
Keep one `AgentWindow` per registered agent, even if the queue stayed empty.
Aggregate independent runs only after saving their individual results.

Each row records queue wait in ticks for each completion, pending work at the
end (including in-flight work), occupied slot-ticks, successful completions,
and cost incurred in the window. Include failed attempts and unfinished work
in cost and occupancy. Count a success only when a completed task succeeds.
A task finishing in the window contributes its full pre-service wait, even
if it arrived earlier. A task still waiting contributes no wait sample.

| Field | Definition and units | Empty case |
| --- | --- | --- |
| `throughput` | Total completions / ticks, in tasks per tick | Zero for no completions, `None` for zero ticks |
| `utilization` | Occupied slot-ticks / (capacity × ticks), a fraction | Zero for no occupancy, `None` for zero ticks |
| `wait_ticks` | Pool completed waits, sort, take one-based rank `ceil(p × count / 100)` for p = 50, 95, 99 | Each is `None` without completions |
| `completion_fairness` | For completion counts c over n agents, (sum c)² / (n × sum c²), unitless | 1 by convention when no task completed or n = 0 |
| `starved_agents` | IDs with zero completions in the window. List length is a count of agents | All registered IDs if no completions, empty if no agents |
| `cost_per_success` | Sum of all costs / number of successes, in configured units per success | `None` for zero successes |

The fairness and zero-completion definitions match
[the hardened simulation](../simulation/loco_simulation_hardened.py).
Zero service can include idle agents. Inspect `pending` to distinguish a
backlog from an empty queue. Always read fairness alongside throughput and
the zero-completion list. With counts [1, 0], fairness is 0.5 even if the
only served task had zero wait.

The simulation retains its historical mean-wait comparison for reproduction.
Its zero-filled group means are unsuitable as percentile samples. The live
`SchedulerMetrics.resource_utilization()` is an instantaneous reading.
`OutcomeTracker.cost_per_outcome` averages costs within a single label.
Neither provides the corresponding window aggregate above.
