"""queue-lab — queueing theory analysis and simulation from the terminal.

Pure standard-library implementation of classic queueing models:

* Analytic (exact) models: M/M/1, M/M/c (Erlang C), M/D/1 and M/G/1
  via the Pollaczek-Khinchine formula.
* Discrete-event simulation of M/M/1 and M/M/c queues (``heapq`` based),
  with an analytic-vs-simulated comparison and a Little's law check.
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
