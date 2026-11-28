# queue-lab

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-34%20passing-brightgreen.svg)](#testing)

Queueing theory analysis and simulation from the terminal — zero dependencies.

`queue-lab` gives you exact analytic results for the classic queueing models
(M/M/1, M/M/c via Erlang C, M/D/1, and M/G/1 via the Pollaczek–Khinchine
formula), an event-driven discrete-event simulator for M/M/1 and M/M/c, and
a side-by-side analytic-vs-simulated comparison with a built-in Little's law
check. It is the kind of tool you reach for when sizing a call centre, a
server pool, a clinic waiting room, or any service system where "how long
will people wait?" is the question that matters.

## Features

- **Exact analytic models** — M/M/1, M/M/c (Erlang C), M/D/1, and M/G/1
  (Pollaczek–Khinchine, given service-time mean and variance). Outputs
  utilisation ρ, mean number in system L, mean number in queue Lq, mean
  time in system W, mean waiting time Wq, probability of waiting P(wait),
  and — for M/M/1 — the P(n customers) distribution.
- **Discrete-event simulation** — event-driven M/M/1 and M/M/c simulation
  (`heapq` + `random`), with configurable arrival/service rates, server
  count, horizon and seed. Reports average waiting time, time-averaged
  queue length, max queue length and server utilisation.
- **Analytic vs simulated comparison** — run both on the same parameters,
  averaged over replications, with a Little's law check (`L = λW`).
- **Validation** — stability (`λ < c·μ`) and positive rates are checked up
  front, with clear error messages instead of silent nonsense.
- **Machine-readable output** — every subcommand accepts `--json`.
- **Zero dependencies** — pure Python standard library, Python 3.9+.

## Installation

Requires Python 3.9 or later. No third-party packages are needed.

```bash
git clone https://github.com/zhengas2o3/queue-lab.git
cd queue-lab
pip install -e .
```

Or run it without installing, from the project root:

```bash
python3 -m queue_lab --help
```

## Quickstart

Analyse an M/M/1 queue with arrival rate λ = 2 and service rate μ = 3
(customers per time unit):

```bash
$ queue-lab analyze --model mm1 --lambda 2 --mu 3
Analytic results — M/M/1 (lambda=2.000000, mu=3.000000, servers=1)

metric                    value
------------------------  --------
rho (utilization)         0.666667
L  (mean in system)       2.000000
Lq (mean in queue)        1.333333
W  (mean time in system)  1.000000
Wq (mean waiting time)    0.666667
P(wait)                   0.666667
P(empty)                  0.333333

P(n customers in system):
n   P(n)
--  --------
0   0.333333
1   0.222222
2   0.148148
3   0.098765
4   0.065844
5   0.043896
6   0.029264
7   0.019509
8   0.013006
9   0.008671
10  0.005781
```

Check the theory against a simulation of the same queue:

```bash
$ queue-lab compare --model mm1 --lambda 2 --mu 3 --horizon 10000 --seed 42 --replications 3
Analytic vs simulated — M/M/1 (lambda=2.000000, mu=3.000000, servers=1, horizon=10000.000000, seed=42, replications=3)

metric                  analytic  simulated
----------------------  --------  ---------
Wq (mean waiting time)  0.666667  0.659823
Lq (mean queue length)  1.333333  1.307975
L  (mean in system)     2.000000  1.971473
rho (utilization)       0.666667  0.663498

Little's law check: L = lambda * W -> observed L=1.9715, expected L=1.9863, relative error=0.75% (holds)
```

More examples:

```bash
# Erlang C: 3 servers, lambda=4, mu=2
queue-lab analyze --model mmc --lambda 4 --mu 2 --servers 3

# Deterministic service: M/D/1
queue-lab analyze --model md1 --lambda 2 --mu 3

# General service times: M/G/1 with service-time variance 0.25
queue-lab analyze --model mg1 --lambda 2 --mu 3 --service-var 0.25

# Simulate an M/M/3 queue for 5000 time units, reproducibly
queue-lab simulate --model mmc --lambda 4 --mu 2 --servers 3 --horizon 5000 --seed 7

# Machine-readable output
queue-lab analyze --model mm1 --lambda 2 --mu 3 --json
```

## Project Structure

```
queue-lab/
├── queue_lab/
│   ├── __init__.py      # package version
│   ├── __main__.py      # `python -m queue_lab` entry point
│   ├── core.py          # analytic models + discrete-event simulator
│   └── cli.py           # argparse CLI (analyze / simulate / compare)
├── tests/
│   └── test_queue_lab.py
├── examples/
│   └── commands.txt     # example commands
├── pyproject.toml
├── README.md
└── LICENSE
```

## Testing

```bash
python3 -m unittest discover -s tests
```

34 tests cover the analytic models against textbook values (including the
Erlang C formula and the M/G/1 → M/M/1 reduction), input validation,
simulation reproducibility and accuracy, Little's law, and CLI end-to-end
behaviour.

## Roadmap

- M/M/c/K (finite capacity) and M/M/c/c loss systems
- M/G/c approximations and priority queues
- Batch arrivals and time-varying arrival rates
- Built-in plotting of queue-length trajectories (text-based sparklines)
- Export of simulation traces to CSV for further analysis

## License

MIT — see [LICENSE](LICENSE).
