"""Tests on made-up prices, written before running on real data. Each test checks one rule from the registration."""
import unittest
from datetime import date, timedelta

from tutorial import ma_crossover_v1 as M

START = date(2022, 1, 1)


def series(closes: list[float], first: date = START - timedelta(days=100)) -> list[M.Day]:
    """Days where each open equals the previous close (so fills are easy to check by hand)."""
    out, prev = [], closes[0]
    for k, c in enumerate(closes):
        out.append(M.Day(first + timedelta(days=k), prev, c))
        prev = c
    return out


def flat_tbill(rate: float = 0.0) -> M.Tbill:
    return M.Tbill({date(2000, 1, 1): rate})


class BacktestTests(unittest.TestCase):
    def test_stays_in_cash_while_prices_are_flat(self):
        prices = series([100.0] * 200)
        r = M.backtest(prices, flat_tbill(), START, START + timedelta(days=99), stress=1.0)
        self.assertEqual(r["trades"], [])
        self.assertAlmostEqual(r["curve"][-1][1], 1.0)

    def test_cash_earns_tbill_interest(self):
        prices = series([100.0] * 465)
        r = M.backtest(prices, flat_tbill(0.05), START, START + timedelta(days=364), stress=1.0)
        self.assertAlmostEqual(r["curve"][-1][1], (1 + 0.05 / 365) ** 365, places=9)

    def test_uptrend_buys_at_next_open_and_pays_costs(self):
        prices = series([100.0] * 100 + [100.0 + k for k in range(1, 101)])
        r = M.backtest(prices, flat_tbill(), START, START + timedelta(days=99), stress=1.0)
        trade = r["trades"][0]
        self.assertTrue(trade["closed_at_period_end"])
        # the first close above the flat history is on the period's first day (index 100), so the buy is at the
        # NEXT day's open (index 101); the position is sold at the last close
        bought_at, sold_at = prices[101].open, prices[199].close
        expected = (1 - M.COST_PER_SIDE) ** 2 * sold_at / bought_at - 1
        self.assertAlmostEqual(trade["return"], expected, places=6)

    def test_signal_uses_only_past_closes(self):
        # a jump on the first period day must not be bought before it happens
        prices = series([100.0] * 100 + [200.0] + [200.0] * 20)
        r = M.backtest(prices, flat_tbill(), START, START + timedelta(days=20), stress=1.0)
        self.assertGreater(r["trades"][0]["entry"], START.isoformat())

    def test_downtrend_sells(self):
        up = [100.0 + k for k in range(130)]
        down = [up[-1] - 2 * k for k in range(1, 61)]
        prices = series(up + down)
        r = M.backtest(prices, flat_tbill(), START, START + timedelta(days=89), stress=1.0)
        self.assertFalse(r["trades"][0].get("closed_at_period_end", False))

    def test_stress_doubles_costs(self):
        prices = series([100.0] * 100 + [100.0 + k for k in range(1, 101)])
        base = M.backtest(prices, flat_tbill(), START, START + timedelta(days=99), stress=1.0)["trades"][0]["return"]
        hard = M.backtest(prices, flat_tbill(), START, START + timedelta(days=99), stress=2.0)["trades"][0]["return"]
        self.assertLess(hard, base)


class MetricTests(unittest.TestCase):
    def test_max_drawdown(self):
        self.assertAlmostEqual(M.max_drawdown([1.0, 1.2, 0.9, 1.3, 1.0]), 0.25)

    def test_annualized(self):
        self.assertAlmostEqual(M.annualized(1.21, 730), 0.1, places=3)

    def test_all_pass_rules_are_needed(self):
        good = {"round_trips": 8, "annualized_return": 0.10, "tbill_annualized": 0.04, "max_drawdown": 0.2,
                "annualized_without_best_trade": 0.08,
                "halves": [{"strategy_growth": 1.1, "tbill_growth": 1.05}, {"strategy_growth": 1.1, "tbill_growth": 1.05}]}
        self.assertTrue(M.evaluate(good)["pass"])
        self.assertFalse(M.evaluate({**good, "round_trips": 7})["pass"])
        self.assertFalse(M.evaluate({**good, "annualized_without_best_trade": 0.069})["pass"])
        self.assertFalse(M.evaluate({**good, "max_drawdown": 0.26})["pass"])


if __name__ == "__main__":
    unittest.main()
