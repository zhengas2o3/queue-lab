"""Tests for queue-lab: analytic models, simulation and the CLI."""

import io
import json
import math
import unittest
from contextlib import redirect_stdout
from unittest import mock

from queue_lab import __version__
from queue_lab.cli import main
from queue_lab.core import (
    QueueingError,
    analyze,
    compare,
    littles_law_check,
    md1,
    mg1,
    mm1,
    mmc,
    simulate,
    validate,
)


class TestMM1(unittest.TestCase):
    def test_known_values_lambda2_mu3(self):
        # lambda=2, mu=3 -> rho=2/3, L=2, W=1, Lq=4/3, Wq=2/3.
        r = mm1(2, 3)
        self.assertAlmostEqual(r["rho"], 2 / 3)
        self.assertAlmostEqual(r["L"], 2.0)
        self.assertAlmostEqual(r["W"], 1.0)
        self.assertAlmostEqual(r["Lq"], 4 / 3)
        self.assertAlmostEqual(r["Wq"], 2 / 3)
        self.assertAlmostEqual(r["p_wait"], 2 / 3)
        self.assertAlmostEqual(r["p_empty"], 1 / 3)

    def test_littles_law_analytic(self):
        r = mm1(2, 3)
        self.assertAlmostEqual(r["L"], r["lambda"] * r["W"])
        self.assertAlmostEqual(r["Lq"], r["lambda"] * r["Wq"])

    def test_pmf_sums_to_near_one(self):
        r = mm1(2, 3, pmf_max=50)
        self.assertAlmostEqual(sum(r["pmf"]), 1.0, places=6)
        self.assertAlmostEqual(r["pmf"][0], 1 / 3)
        self.assertAlmostEqual(r["pmf"][1], 2 / 9)

    def test_low_utilisation(self):
        r = mm1(0.5, 4)
        self.assertAlmostEqual(r["rho"], 0.125)
        self.assertAlmostEqual(r["L"], 0.125 / 0.875)


class TestMMC(unittest.TestCase):
    def test_mmc_reduces_to_mm1_with_one_server(self):
        a, b = mm1(2, 3), mmc(2, 3, 1)
        for key in ("rho", "L", "Lq", "W", "Wq", "p_wait"):
            self.assertAlmostEqual(a[key], b[key], msg=key)

    def test_erlang_c_known_values(self):
        # lambda=4, mu=2, c=3: a=2, rho=2/3.
        # P0 = 1 / (1 + 2 + 2 + 8/(6*(1/3))) = 1/9; Erlang C = 4/9.
        r = mmc(4, 2, 3)
        self.assertAlmostEqual(r["rho"], 2 / 3)
        self.assertAlmostEqual(r["p_empty"], 1 / 9)
        self.assertAlmostEqual(r["p_wait"], 4 / 9)
        self.assertAlmostEqual(r["Lq"], 8 / 9)
        self.assertAlmostEqual(r["Wq"], 2 / 9)
        self.assertAlmostEqual(r["L"], 26 / 9)
        self.assertAlmostEqual(r["W"], 13 / 18)

    def test_more_servers_reduce_waiting(self):
        r1, r3 = mmc(3, 2, 2), mmc(3, 2, 3)
        self.assertGreater(r1["Wq"], r3["Wq"])
        self.assertAlmostEqual(r1["rho"], 0.75)
        self.assertAlmostEqual(r3["rho"], 0.5)


class TestMD1AndMG1(unittest.TestCase):
    def test_md1_waiting_is_half_mm1(self):
        a, b = mm1(2, 3), md1(2, 3)
        self.assertAlmostEqual(b["Wq"], a["Wq"] / 2)
        self.assertAlmostEqual(b["Wq"], (2 / 3) / (2 * 3 * (1 - 2 / 3)))

    def test_mg1_reduces_to_mm1_with_exponential_variance(self):
        # Exponential service has variance 1/mu^2.
        a, b = mm1(2, 3), mg1(2, 3, service_var=1 / 9)
        for key in ("rho", "L", "Lq", "W", "Wq", "p_wait"):
            self.assertAlmostEqual(a[key], b[key], places=9, msg=key)

    def test_mg1_reduces_to_md1_with_zero_variance(self):
        a, b = md1(2, 3), mg1(2, 3, service_var=0.0)
        for key in ("rho", "L", "Lq", "W", "Wq"):
            self.assertAlmostEqual(a[key], b[key], places=9, msg=key)

    def test_mg1_negative_variance_rejected(self):
        with self.assertRaises(QueueingError):
            mg1(2, 3, service_var=-1.0)


class TestValidation(unittest.TestCase):
    def test_unstable_mm1_rejected(self):
        with self.assertRaises(QueueingError):
            mm1(3, 3)
        with self.assertRaises(QueueingError):
            mm1(5, 2)

    def test_unstable_mmc_rejected(self):
        with self.assertRaises(QueueingError):
            mmc(6, 2, 3)  # lambda == c * mu
        with self.assertRaises(QueueingError):
            mmc(7, 2, 3)

    def test_nonpositive_rates_rejected(self):
        for lam, mu in ((0, 3), (-1, 3), (2, 0), (2, -1)):
            with self.assertRaises(QueueingError):
                validate(lam, mu)

    def test_zero_servers_rejected(self):
        with self.assertRaises(QueueingError):
            validate(1, 2, 0)

    def test_analyze_unknown_model(self):
        with self.assertRaises(QueueingError):
            analyze("mm9", 1, 2)

    def test_analyze_mg1_needs_variance(self):
        with self.assertRaises(QueueingError):
            analyze("mg1", 1, 2)


class TestSimulation(unittest.TestCase):
    def test_fixed_seed_is_reproducible(self):
        a = simulate(2, 3, horizon=500, seed=42)
        b = simulate(2, 3, horizon=500, seed=42)
        self.assertEqual(a, b)

    def test_different_seeds_differ(self):
        a = simulate(2, 3, horizon=500, seed=42)
        b = simulate(2, 3, horizon=500, seed=43)
        self.assertNotEqual(a["avg_wait"], b["avg_wait"])

    def test_waiting_close_to_analytic(self):
        # Long run: simulated Wq should be within 25% of the exact 2/3.
        r = simulate(2, 3, horizon=20000, seed=7)
        self.assertAlmostEqual(r["avg_wait"], 2 / 3, delta=2 / 3 * 0.25)
        self.assertAlmostEqual(r["utilization"], 2 / 3, delta=0.05)

    def test_mmc_simulation_close_to_analytic(self):
        r = simulate(4, 2, servers=3, horizon=20000, seed=7)
        self.assertAlmostEqual(r["avg_wait"], 2 / 9, delta=2 / 9 * 0.3)
        self.assertAlmostEqual(r["utilization"], 2 / 3, delta=0.05)
        self.assertGreater(r["max_queue_length"], 0)

    def test_simulation_counts_are_sane(self):
        r = simulate(2, 3, horizon=1000, seed=1)
        self.assertGreater(r["arrivals"], 1500)   # ~lambda * horizon
        self.assertLess(r["arrivals"], 2500)
        self.assertGreater(r["served"], 0)
        self.assertGreaterEqual(r["avg_wait"], 0.0)
        self.assertGreaterEqual(r["avg_queue_length"], 0.0)
        self.assertLessEqual(r["utilization"], 1.0)

    def test_simulation_rejects_unstable(self):
        with self.assertRaises(QueueingError):
            simulate(5, 2, horizon=100)

    def test_littles_law_holds_in_simulation(self):
        r = simulate(2, 3, horizon=20000, seed=7)
        W = r["avg_wait"] + 1 / 3
        check = littles_law_check(2, r["avg_system_length"], W)
        self.assertLess(check["relative_error"], 0.05)
        self.assertTrue(check["holds"])

    def test_littles_law_helper(self):
        check = littles_law_check(2, 2.0, 1.0)
        self.assertAlmostEqual(check["L_expected"], 2.0)
        self.assertAlmostEqual(check["relative_error"], 0.0)
        self.assertTrue(check["holds"])
        bad = littles_law_check(2, 3.0, 1.0)
        self.assertFalse(bad["holds"])


class TestCompare(unittest.TestCase):
    def test_compare_returns_both_sides(self):
        c = compare("mm1", 2, 3, horizon=5000, seed=11, replications=3)
        self.assertAlmostEqual(c["analytic"]["L"], 2.0)
        self.assertAlmostEqual(c["simulation"]["avg_wait"], 2 / 3, delta=0.2)
        self.assertIn("littles_law", c)

    def test_compare_rejects_md1(self):
        with self.assertRaises(QueueingError):
            compare("md1", 2, 3)


class TestCLI(unittest.TestCase):
    def _run(self, argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(argv)
        return code, buf.getvalue()

    def test_analyze_mm1_text(self):
        code, out = self._run(
            ["analyze", "--model", "mm1", "--lambda", "2", "--mu", "3"])
        self.assertEqual(code, 0)
        self.assertIn("M/M/1", out)
        self.assertIn("0.666667", out)  # rho = 2/3

    def test_analyze_json(self):
        code, out = self._run(
            ["analyze", "--model", "mm1", "--lambda", "2", "--mu", "3",
             "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertAlmostEqual(data["L"], 2.0)
        self.assertAlmostEqual(data["W"], 1.0)

    def test_analyze_mmc_json(self):
        code, out = self._run(
            ["analyze", "--model", "mmc", "--lambda", "4", "--mu", "2",
             "--servers", "3", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertAlmostEqual(data["p_wait"], 4 / 9)

    def test_simulate_cli(self):
        code, out = self._run(
            ["simulate", "--model", "mm1", "--lambda", "2", "--mu", "3",
             "--horizon", "1000", "--seed", "5"])
        self.assertEqual(code, 0)
        self.assertIn("Simulation results", out)

    def test_compare_cli(self):
        code, out = self._run(
            ["compare", "--model", "mm1", "--lambda", "2", "--mu", "3",
             "--horizon", "1000", "--seed", "5"])
        self.assertEqual(code, 0)
        self.assertIn("Analytic vs simulated", out)
        self.assertIn("Little's law check", out)

    def test_unstable_cli_returns_error(self):
        with mock.patch("sys.stderr", new=io.StringIO()):
            code = main(["analyze", "--model", "mm1",
                         "--lambda", "5", "--mu", "2"])
        self.assertEqual(code, 2)

    def test_version_string(self):
        self.assertEqual(__version__, "0.1.0")


if __name__ == "__main__":
    unittest.main()
