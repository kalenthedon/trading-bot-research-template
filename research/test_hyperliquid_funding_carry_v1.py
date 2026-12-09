import unittest
from datetime import date, datetime, timezone

from research import hyperliquid_funding_carry_v1 as H
from research.fast_iter_carry_v1 import DAY, HOUR, Bars, ms

T0 = ms(datetime(2025, 1, 1, tzinfo=timezone.utc))


def flat_bars(start: int, hours: int, price: float = 100.0, path: dict[int, float] | None = None) -> Bars:
    b = Bars()
    for i in range(hours):
        t = start + i * HOUR
        p = (path or {}).get(i, price)
        b.o[t] = b.h[t] = b.l[t] = b.c[t] = p
    return b


def tbill(rate: float = 0.0) -> H.TbillCurve:
    return H.TbillCurve({date(2024, 12, 1): rate})


class SignalTests(unittest.TestCase):
    def test_windows_are_trailing_7_and_3_days(self):
        funding = [(T0 + i * HOUR, 0.0001) for i in range(-200, 10)]
        sig = H.signals(funding, T0, T0 + 10 * HOUR)
        s7, s3 = sig[T0 + HOUR]
        self.assertAlmostEqual(s7, 168 * 0.0001)
        self.assertAlmostEqual(s3, 72 * 0.0001)

    def test_base_round_trip_matches_registration(self):
        self.assertAlmostEqual(H.BASE_ROUND_TRIP, 0.0037)
        self.assertEqual(H.ENTRY_S7, 0.0037)


class SimulateTests(unittest.TestCase):
    def run_sleeve(self, rate, hours=400, path=None, tb=0.0, stress=1.0):
        start = T0
        funding = [(start + i * HOUR + 50, rate) for i in range(-200, hours)]
        spot = flat_bars(start - 300 * HOUR, hours + 300, path={k + 300: v for k, v in (path or {}).items()})
        mark = flat_bars(start - 300 * HOUR, hours + 300, path={k + 300: v for k, v in (path or {}).items()})
        return H.simulate("BTC", spot, mark, funding, tbill(tb), start, start + hours * HOUR, stress)

    def test_enters_on_signal_and_collects_funding_from_next_hour(self):
        s = self.run_sleeve(0.0001, hours=100)
        self.assertEqual(s.entries, 1)
        trade = s.trades[0]
        self.assertEqual(trade["why"], "period_end")
        # entered at T0+1h; funding stamped at T0+2h .. T0+99h pays (98 payments; last bar close exit at T0+99h)
        self.assertAlmostEqual(trade["funding"], 98 * 0.0001 * H.NOTIONAL, places=6)
        self.assertAlmostEqual(trade["costs"], H.BASE_ROUND_TRIP * H.NOTIONAL, places=6)
        self.assertAlmostEqual(trade["price_pnl"], 0.0)

    def test_no_entry_below_threshold_and_idle_cash_earns_tbill(self):
        s = self.run_sleeve(0.00001, hours=24 * 365, tb=0.04)
        self.assertEqual(s.entries, 0)
        self.assertAlmostEqual(s.equity[T0 + (24 * 365 - 1) * HOUR], 0.04 * 24 * 365 / H.HOURS_PER_YEAR, places=6)

    def test_exit_when_three_day_funding_turns_negative(self):
        start = T0
        funding = [(start + i * HOUR, 0.0001 if i < 50 else -0.0005) for i in range(-200, 200)]
        b = flat_bars(start - 300 * HOUR, 500)
        s = H.simulate("BTC", b, b, funding, tbill(), start, start + 200 * HOUR, 1.0)
        self.assertEqual(s.trades[0]["why"], "signal_exit")
        self.assertEqual(s.entries, 1)  # amendment 1: no re-entry while the 3-day sum is negative

    def test_rebalance_at_thirty_percent_and_liquidation_flag(self):
        path = {i: 100.0 for i in range(0, 50)}
        path.update({i: 131.0 for i in range(50, 60)})
        path.update({i: 150.0 for i in range(60, 100)})
        s = self.run_sleeve(0.0001, hours=100, path=path)
        # 131 >= 100 * 1.30 rebalances at the next open; 150 is below 131 * 1.30 and 131 * 1.45
        self.assertEqual((s.rebalances, s.liquidations), (1, 0))
        self.assertEqual(s.trades[0]["why"], "rebalance")
        self.assertEqual(s.entries, 1)  # a rebalance reopen is not a new entry
        # a one-bar jump past entry * 1.45 is a liquidation event
        jump = {i: 100.0 for i in range(0, 50)}
        jump.update({i: 150.0 for i in range(50, 100)})
        s = self.run_sleeve(0.0001, hours=100, path=jump)
        self.assertEqual((s.rebalances, s.liquidations), (1, 1))

    def test_hedged_price_moves_cancel(self):
        path = {i: 100.0 + i * 0.1 for i in range(100)}
        s = self.run_sleeve(0.0001, hours=100, path=path)
        self.assertAlmostEqual(sum(t["price_pnl"] for t in s.trades), 0.0, places=9)


class EvaluateTests(unittest.TestCase):
    def test_all_rules_needed(self):
        full = {"entries": 6, "excess_on_deployed": 0.031, "portfolio_return": 0.2, "tbill_only_return": 0.1,
                "quarters_positive": 5, "max_drawdown": 0.05, "liquidations": 0}
        ok = H.evaluate(full, {"excess_on_deployed": 0.03}, {**full})
        self.assertTrue(ok["pass"])
        bad = H.evaluate({**full, "liquidations": 1}, {"excess_on_deployed": 0.03}, {**full})
        self.assertFalse(bad["pass"])
        bad = H.evaluate(full, {"excess_on_deployed": 0.029}, {**full})
        self.assertFalse(bad["checks"]["6_without_best_trade"])


if __name__ == "__main__":
    unittest.main()
