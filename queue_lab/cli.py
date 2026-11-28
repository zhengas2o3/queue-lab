"""Command-line interface for queue-lab.

Subcommands:

* ``analyze``  — exact analytic results for M/M/1, M/M/c, M/D/1, M/G/1
* ``simulate`` — discrete-event simulation of M/M/1 or M/M/c
* ``compare``  — analytic vs simulated results side by side

Every subcommand accepts ``--json`` for machine-readable output.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List, Optional

from . import __version__
from .core import QueueingError, analyze, compare, simulate

MODEL_CHOICES = ["mm1", "mmc", "md1", "mg1"]
SIM_MODEL_CHOICES = ["mm1", "mmc"]


def _fmt(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return "{:.6f}".format(value)
    return str(value)


def _table(rows: List[List[str]], headers: List[str]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    lines = [
        "  ".join(h.ljust(w) for h, w in zip(headers, widths)),
        "  ".join("-" * w for w in widths),
    ]
    for row in rows:
        lines.append("  ".join(c.ljust(w) for c, w in zip(row, widths)))
    return "\n".join(lines)


def _print_result(result: Dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2))
        return
    print(_format_human(result))


def _format_human(result: Dict) -> str:
    if "analytic" in result:  # compare output
        return _format_compare(result)
    if "arrivals" in result:  # simulation output
        return _format_simulation(result)
    return _format_analytic(result)


def _format_analytic(a: Dict) -> str:
    lines = [
        "Analytic results — {} (lambda={}, mu={}, servers={})".format(
            a["model"], _fmt(a["lambda"]), _fmt(a["mu"]), a["servers"]),
        "",
        _table([
            ["rho (utilization)", _fmt(a["rho"])],
            ["L  (mean in system)", _fmt(a["L"])],
            ["Lq (mean in queue)", _fmt(a["Lq"])],
            ["W  (mean time in system)", _fmt(a["W"])],
            ["Wq (mean waiting time)", _fmt(a["Wq"])],
            ["P(wait)", _fmt(a["p_wait"])],
            ["P(empty)", _fmt(a["p_empty"])],
        ], ["metric", "value"]),
    ]
    if a.get("pmf"):
        lines.append("")
        lines.append("P(n customers in system):")
        lines.append(_table(
            [[str(n), _fmt(p)] for n, p in enumerate(a["pmf"])],
            ["n", "P(n)"]))
    return "\n".join(lines)


def _format_simulation(s: Dict) -> str:
    return "\n".join([
        "Simulation results — {} (lambda={}, mu={}, servers={}, "
        "horizon={}, seed={})".format(
            s["model"], _fmt(s["lambda"]), _fmt(s["mu"]), s["servers"],
            _fmt(s["horizon"]), s["seed"]),
        "",
        _table([
            ["arrivals", _fmt(s["arrivals"])],
            ["served", _fmt(s["served"])],
            ["avg waiting time (Wq)", _fmt(s["avg_wait"])],
            ["avg queue length (Lq)", _fmt(s["avg_queue_length"])],
            ["avg system length (L)", _fmt(s["avg_system_length"])],
            ["max queue length", _fmt(s["max_queue_length"])],
            ["server utilization", _fmt(s["utilization"])],
        ], ["metric", "value"]),
    ])


def _format_compare(c: Dict) -> str:
    a, s = c["analytic"], c["simulation"]
    ll = c["littles_law"]
    rows = [
        ["Wq (mean waiting time)", _fmt(a["Wq"]), _fmt(s["avg_wait"])],
        ["Lq (mean queue length)", _fmt(a["Lq"]), _fmt(s["avg_queue_length"])],
        ["L  (mean in system)", _fmt(a["L"]), _fmt(s["avg_system_length"])],
        ["rho (utilization)", _fmt(a["rho"]), _fmt(s["utilization"])],
    ]
    return "\n".join([
        "Analytic vs simulated — {} (lambda={}, mu={}, servers={}, "
        "horizon={}, seed={}, replications={})".format(
            a["model"], _fmt(a["lambda"]), _fmt(a["mu"]), a["servers"],
            _fmt(c["horizon"]), c["seed"], c["replications"]),
        "",
        _table(rows, ["metric", "analytic", "simulated"]),
        "",
        "Little's law check: L = lambda * W -> "
        "observed L={:.4f}, expected L={:.4f}, "
        "relative error={:.2%} ({})".format(
            ll["L_observed"], ll["L_expected"], ll["relative_error"],
            "holds" if ll["holds"] else "does NOT hold"),
    ])


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--lambda", dest="lam", type=float, required=True,
                        help="arrival rate (customers per time unit)")
    parser.add_argument("--mu", type=float, required=True,
                        help="service rate (customers per time unit)")
    parser.add_argument("--json", action="store_true",
                        help="print machine-readable JSON output")


def _add_servers(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--servers", type=int, default=1,
                        help="number of servers (default: 1)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="queue-lab",
        description="Queueing theory analysis and simulation "
                    "(M/M/1, M/M/c, M/D/1, M/G/1).")
    parser.add_argument("--version", action="version",
                        version="queue-lab {}".format(__version__))
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="exact analytic results")
    p.add_argument("--model", choices=MODEL_CHOICES, default="mm1",
                   help="queueing model (default: mm1)")
    _add_common(p)
    _add_servers(p)
    p.add_argument("--service-var", type=float, default=None,
                   help="service-time variance (required for mg1)")

    p = sub.add_parser("simulate", help="discrete-event simulation")
    p.add_argument("--model", choices=SIM_MODEL_CHOICES, default="mm1",
                   help="queueing model (default: mm1)")
    _add_common(p)
    _add_servers(p)
    p.add_argument("--horizon", type=float, default=1000.0,
                   help="simulation horizon in time units (default: 1000)")
    p.add_argument("--seed", type=int, default=None,
                   help="random seed (reproducible runs)")
    p.add_argument("--replications", type=int, default=1,
                   help="independent replications to average (default: 1)")

    p = sub.add_parser("compare", help="analytic vs simulated side by side")
    p.add_argument("--model", choices=SIM_MODEL_CHOICES, default="mm1",
                   help="queueing model (default: mm1)")
    _add_common(p)
    _add_servers(p)
    p.add_argument("--horizon", type=float, default=1000.0,
                   help="simulation horizon in time units (default: 1000)")
    p.add_argument("--seed", type=int, default=None,
                   help="random seed (reproducible runs)")
    p.add_argument("--replications", type=int, default=1,
                   help="independent replications to average (default: 1)")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "analyze":
            result = analyze(args.model, args.lam, args.mu, args.servers,
                             args.service_var)
        elif args.command == "simulate":
            runs = [simulate(args.lam, args.mu, args.servers, args.horizon,
                             None if args.seed is None else args.seed + i)
                    for i in range(args.replications)]
            if args.replications == 1:
                result = runs[0]
            else:
                keys = ["avg_wait", "avg_queue_length", "avg_system_length",
                        "max_queue_length", "utilization"]
                result = dict(runs[0])
                for key in keys:
                    result[key] = sum(r[key] for r in runs) / len(runs)
                result["arrivals"] = sum(r["arrivals"] for r in runs) / len(runs)
                result["served"] = sum(r["served"] for r in runs) / len(runs)
                result["replications"] = args.replications
        elif args.command == "compare":
            result = compare(args.model, args.lam, args.mu, args.servers,
                             args.horizon, args.seed, args.replications)
        else:  # pragma: no cover - argparse enforces the choice
            raise QueueingError("unknown command")
    except QueueingError as exc:
        print("queue-lab: error: {}".format(exc), file=sys.stderr)
        return 2
    _print_result(result, args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
