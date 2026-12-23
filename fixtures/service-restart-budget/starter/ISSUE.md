# Service restart budget

RestartBudget(max_attempts=3, stable_seconds=60) tracks automatic recovery. healthy(now) records continuous healthy uptime; repeated health ticks must not restart that interval. consume(now) marks a failure, clears the healthy interval and returns the next 1-based attempt, or None if exhausted. Continuous health reaching the threshold resets the budget, including a failure exactly at the threshold without an intervening health tick. Downtime and rapid failed restarts must not reset it. reset() explicitly clears all state. Times are monotonic seconds.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
