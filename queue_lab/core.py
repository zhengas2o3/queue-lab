"""Analytic queueing models and a discrete-event simulator.

All analytic functions return a plain ``dict`` with the same keys so the
CLI can render them uniformly::

    rho        utilisation (per-server utilisation for multi-server models)
    L          mean number of customers in the system
    Lq         mean number of customers waiting in the queue
    W          mean time a customer spends in the system
    Wq         mean time a customer spends waiting in the queue
    p_wait     probability an arriving customer has to wait
    p_empty    probability the system is empty (when defined)
    pmf        P(n customers in the system) for n = 0..k (M/M/1 only)

Time units are whatever the caller uses for the rates: if ``lam`` and
``mu`` are customers per minute, then ``W`` and ``Wq`` are in minutes.
"""

from __future__ import annotations

import heapq
import math
import random
from collections import deque
from typing import Dict, List, Optional

__all__ = [
    "QueueingError",
    "validate",
    "mm1",
    "mmc",
    "md1",
    "mg1",
    "analyze",
    "simulate",
    "littles_law_check",
    "compare",
]


class QueueingError(ValueError):
    """Raised when queue parameters are invalid or the queue is unstable."""


def validate(lam: float, mu: float, servers: int = 1) -> None:
    """Validate rates and server count; raise :class:`QueueingError`."""
    if not (lam > 0):
        raise QueueingError("arrival rate lambda must be positive")
    if not (mu > 0):
        raise QueueingError("service rate mu must be positive")
    if servers < 1:
        raise QueueingError("number of servers must be at least 1")
    if lam >= servers * mu:
        raise QueueingError(
            "unstable queue: lambda ({}) must be less than "
            "servers * mu ({})".format(lam, servers * mu)
        )


def _result(model: str, lam: float, mu: float, servers: int, rho: float,
            L: float, Lq: float, p_wait: float,
            p_empty: Optional[float] = None,
            pmf: Optional[List[float]] = None) -> Dict:
    W = L / lam
    Wq = Lq / lam
    return {
        "model": model,
        "lambda": lam,
        "mu": mu,
        "servers": servers,
        "rho": rho,
        "L": L,
        "Lq": Lq,
        "W": W,
        "Wq": Wq,
        "p_wait": p_wait,
        "p_empty": p_empty,
        "pmf": pmf,
    }


def mm1(lam: float, mu: float, pmf_max: int = 10) -> Dict:
    """Exact M/M/1 results.  ``rho = lam / mu``; ``L = rho / (1 - rho)``."""
    validate(lam, mu, 1)
    rho = lam / mu
    L = rho / (1.0 - rho)
    Lq = rho * rho / (1.0 - rho)
    pmf = [(1.0 - rho) * rho ** n for n in range(pmf_max + 1)]
    return _result("M/M/1", lam, mu, 1, rho, L, Lq, rho,
                   p_empty=1.0 - rho, pmf=pmf)


def mmc(lam: float, mu: float, servers: int) -> Dict:
    """Exact M/M/c results via the Erlang C formula."""
    validate(lam, mu, servers)
    a = lam / mu                      # offered load (erlangs)
    rho = a / servers                 # per-server utilisation
    # P0 = 1 / (sum_{k=0}^{c-1} a^k/k! + a^c / (c! (1-rho)))
    partial = sum(a ** k / math.factorial(k) for k in range(servers))
    tail = a ** servers / (math.factorial(servers) * (1.0 - rho))
    p_empty = 1.0 / (partial + tail)
    # Erlang C: probability an arrival must wait.
    erlang_c = tail * p_empty
    Lq = erlang_c * rho / (1.0 - rho)
    L = Lq + a
    return _result("M/M/c", lam, mu, servers, rho, L, Lq, erlang_c,
                   p_empty=p_empty)


def md1(lam: float, mu: float) -> Dict:
    """Exact M/D/1 results (deterministic service, mean 1/mu).

    ``Wq = rho / (2 * mu * (1 - rho))`` — half the M/M/1 waiting time.
    """
    validate(lam, mu, 1)
    rho = lam / mu
    Wq = rho / (2.0 * mu * (1.0 - rho))
    Lq = lam * Wq
    L = Lq + rho
    return _result("M/D/1", lam, mu, 1, rho, L, Lq, rho,
                   p_empty=1.0 - rho)


def mg1(lam: float, mu: float, service_var: float) -> Dict:
    """Exact M/G/1 results via the Pollaczek-Khinchine formula.

    ``service_var`` is the variance of the service time (mean ``1/mu``).
    ``Wq = lam * E[S^2] / (2 * (1 - rho))`` with ``E[S^2] = var + 1/mu^2``.
    With exponential service (``var = 1/mu^2``) this reduces to M/M/1.
    """
    validate(lam, mu, 1)
    if service_var < 0:
        raise QueueingError("service-time variance must be non-negative")
    rho = lam / mu
    e_s2 = service_var + 1.0 / (mu * mu)
    Wq = lam * e_s2 / (2.0 * (1.0 - rho))
    Lq = lam * Wq
    L = Lq + rho
    return _result("M/G/1", lam, mu, 1, rho, L, Lq, rho,
                   p_empty=1.0 - rho)


def analyze(model: str, lam: float, mu: float, servers: int = 1,
            service_var: Optional[float] = None) -> Dict:
    """Dispatch to the analytic model named by ``model``.

    ``model`` is one of ``mm1``, ``mmc``, ``md1``, ``mg1``.
    ``service_var`` is required for ``mg1``.
    """
    model = model.lower()
    if model == "mm1":
        return mm1(lam, mu)
    if model == "mmc":
        return mmc(lam, mu, servers)
    if model == "md1":
        return md1(lam, mu)
    if model == "mg1":
        if service_var is None:
            raise QueueingError("M/G/1 requires --service-var")
        return mg1(lam, mu, service_var)
    raise QueueingError("unknown model {!r} (mm1|mmc|md1|mg1)".format(model))


# ---------------------------------------------------------------------------
# Discrete-event simulation
# ---------------------------------------------------------------------------

def simulate(lam: float, mu: float, servers: int = 1,
             horizon: float = 1000.0, seed: Optional[int] = None) -> Dict:
    """Event-driven simulation of an M/M/1 or M/M/c queue.

    Arrivals are Poisson (exponential inter-arrival times) and service
    times are exponential.  The simulation runs until ``horizon``; time
    averages are integrated exactly over the event history.

    Returns a dict with ``avg_wait`` (mean waiting time of customers who
    entered service), ``avg_queue_length`` (time-averaged number waiting),
    ``avg_system_length`` (time-averaged number in system),
    ``max_queue_length``, ``utilization`` (fraction of server capacity
    busy), ``arrivals`` and ``served``.
    """
    validate(lam, mu, servers)
    if horizon <= 0:
        raise QueueingError("simulation horizon must be positive")
    rng = random.Random(seed)

    # Event heap: (time, sequence, kind, payload).  "departure" events
    # sort before "arrival" events at the same time so a freed server can
    # immediately take the next waiting customer.
    events: List = []
    seq = 0

    def push(time: float, kind: str) -> None:
        nonlocal seq
        heapq.heappush(events, (time, 0 if kind == "departure" else 1, seq, kind))
        seq += 1

    push(rng.expovariate(lam), "arrival")

    now = 0.0
    queue: deque = deque()          # arrival times of waiting customers
    busy = 0                        # servers currently busy
    waits: List[float] = []         # waiting time of each served customer
    max_queue = 0
    area_queue = 0.0                # integral of queue length over time
    area_system = 0.0               # integral of number in system over time
    area_busy = 0.0                 # integral of busy servers over time
    arrivals = 0
    served = 0

    while events:
        time, _, _, kind = heapq.heappop(events)
        if time > horizon:
            break
        dt = time - now
        area_queue += len(queue) * dt
        area_system += (busy + len(queue)) * dt
        area_busy += busy * dt
        now = time
        if kind == "arrival":
            arrivals += 1
            push(now + rng.expovariate(lam), "arrival")
            if busy < servers:
                busy += 1
                waits.append(0.0)
                served += 1
                push(now + rng.expovariate(mu), "departure")
            else:
                queue.append(now)
                max_queue = max(max_queue, len(queue))
        else:  # departure
            if queue:
                arrived_at = queue.popleft()
                waits.append(now - arrived_at)
                served += 1
                push(now + rng.expovariate(mu), "departure")
            else:
                busy -= 1
    # Close out the final interval up to the horizon.
    dt = horizon - now
    area_queue += len(queue) * dt
    area_system += (busy + len(queue)) * dt
    area_busy += busy * dt

    avg_wait = sum(waits) / len(waits) if waits else 0.0
    return {
        "model": "M/M/{}".format(servers) if servers > 1 else "M/M/1",
        "lambda": lam,
        "mu": mu,
        "servers": servers,
        "horizon": horizon,
        "seed": seed,
        "arrivals": arrivals,
        "served": served,
        "avg_wait": avg_wait,
        "avg_queue_length": area_queue / horizon,
        "avg_system_length": area_system / horizon,
        "max_queue_length": max_queue,
        "utilization": area_busy / (servers * horizon),
    }


def littles_law_check(lam: float, L: float, W: float) -> Dict:
    """Check Little's law ``L = lambda * W`` for measured/simulated values.

    Returns the expected ``L`` from ``lam * W``, the observed ``L``, and
    the relative error.  A healthy simulation should land within a few
    percent once the horizon is long enough.
    """
    expected_L = lam * W
    rel_error = abs(L - expected_L) / expected_L if expected_L else 0.0
    return {
        "lambda": lam,
        "L_observed": L,
        "W_observed": W,
        "L_expected": expected_L,
        "relative_error": rel_error,
        "holds": rel_error < 0.05,
    }


def compare(model: str, lam: float, mu: float, servers: int = 1,
            horizon: float = 1000.0, seed: Optional[int] = None,
            replications: int = 1) -> Dict:
    """Run the analytic model and the simulation side by side.

    The simulation is repeated ``replications`` times (seeds
    ``seed, seed+1, ...`` when a seed is given) and averaged, so the
    comparison is not hostage to a single random run.
    """
    if replications < 1:
        raise QueueingError("replications must be at least 1")
    analytic = analyze(model, lam, mu, servers)
    sim_model = {"mm1": "mm1", "mmc": "mmc"}.get(model.lower())
    if sim_model is None:
        raise QueueingError(
            "simulation is only available for mm1 and mmc, not {!r}".format(model))
    runs = [
        simulate(lam, mu, servers, horizon,
                 None if seed is None else seed + i)
        for i in range(replications)
    ]
    keys = ["avg_wait", "avg_queue_length", "avg_system_length",
            "max_queue_length", "utilization"]
    avg = {k: sum(r[k] for r in runs) / len(runs) for k in keys}
    # Little's law on the averaged simulation: W = Wq + 1/mu.
    sim_W = avg["avg_wait"] + 1.0 / mu
    return {
        "model": model,
        "lambda": lam,
        "mu": mu,
        "servers": servers,
        "horizon": horizon,
        "seed": seed,
        "replications": replications,
        "analytic": analytic,
        "simulation": dict(avg, arrivals=sum(r["arrivals"] for r in runs) / len(runs),
                           served=sum(r["served"] for r in runs) / len(runs)),
        "littles_law": littles_law_check(
            lam, avg["avg_system_length"], sim_W),
    }
