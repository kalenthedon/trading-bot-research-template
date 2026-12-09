from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import unittest

from research import fast_iter_carry_v1 as fc

HOUR, DAY = fc.HOUR, fc.DAY
T0 = fc.ms(datetime(2024, 1, 1, tzinfo=timezone.utc))


def flat_bars(price: float, start: int, end: int, high: float | None = None) -> fc.Bars:
    bars = fc.Bars()
    for t in range(start, end, HOUR):
        bars.o[t], bars.h[t], bars.l[t], bars.c[t] = price, high or price, price, price
    return bars


def funding_every_8h(rate: float, start: int, end: int) -> list[tuple[int, float]]:
    return [(t + 1, rate) for t in range(start, end, 8 * HOUR)]  # +1 ms like Binance calc_time


class CostTests(unittest.TestCase):
    def test_registered_round_trip(self):
        self.assertAlmostEqual(fc.BASE_ROUND_TRIP, 0.0038)
        self.assertAlmostEqual(fc.BASE_ROUND_TRIP * fc.STRESS, 0.0076)


class IdeaATests(unittest.TestCase):
    def test_flat_prices_earn_funding_minus_costs(self):
        end = T0 + 30 * DAY
        bars = flat_bars(100.0, T0 - 8 * DAY, end)
        funding = funding_every_8h(0.0002, T0 - 8 * DAY, end)  # S7 = 21 * 0.0002 = 0.0042 > 0.0038
        sleeve = fc.simulate_a(bars, bars, bars, funding, T0, end, stress=1.0)
        self.assertEqual(len(sleeve.trades), 1)
        trade = sleeve.trades[0]
        self.assertTrue(trade["closed_at_period_end"])
        self.assertEqual(trade["entry"], "2024-01-01T01:00Z")  # next bar after the first in-period signal
        received = sum(r for t, r in funding if fc.ms(datetime(2024, 1, 1, 1, tzinfo=timezone.utc)) <= t < end)
        self.assertAlmostEqual(trade["funding"], received, places=9)
        self.assertAlmostEqual(trade["costs"], 0.0038, places=9)
        self.assertAlmostEqual(trade["pnl"], received - 0.0038, places=9)

    def test_below_threshold_never_enters(self):
        end = T0 + 10 * DAY
        bars = flat_bars(100.0, T0 - 8 * DAY, end)
        funding = funding_every_8h(0.0001, T0 - 8 * DAY, end)  # S7 = 0.0021
        sleeve = fc.simulate_a(bars, bars, bars, funding, T0, end, stress=1.0)
        self.assertEqual(sleeve.trades, [])
        self.assertEqual(max(sleeve.equity.values()), 0.0)

    def test_exits_when_three_day_funding_turns_negative(self):
        end = T0 + 20 * DAY
        bars = flat_bars(100.0, T0 - 8 * DAY, end)
        funding = funding_every_8h(0.0003, T0 - 8 * DAY, T0 + 5 * DAY) + funding_every_8h(-0.0005, T0 + 5 * DAY, end)
        sleeve = fc.simulate_a(bars, bars, bars, funding, T0, end, stress=2.0)
        self.assertFalse(sleeve.trades[0]["closed_at_period_end"])
        self.assertAlmostEqual(sleeve.trades[0]["costs"], 0.0076, places=9)

    def test_liquidation_uses_short_high_once_but_equity_uses_closes(self):
        end = T0 + 3 * DAY
        spot = flat_bars(100.0, T0 - 8 * DAY, end)
        mark = flat_bars(100.0, T0 - 8 * DAY, end)
        for t in range(T0 + DAY, T0 + DAY + 5 * HOUR, HOUR):
            mark.h[t] = 150.0  # intrabar spike above 1.45x entry
        funding = funding_every_8h(0.0003, T0 - 8 * DAY, end)
        sleeve = fc.simulate_a(spot, spot, mark, funding, T0, end, stress=1.0)
        self.assertEqual(sleeve.liquidations, 1)
        # Hedged legs marked at the same close: no phantom loss from mixing intrabar extremes (amendment 2).
        self.assertGreater(sleeve.equity[T0 + DAY], -0.0038)


class IdeaBTests(unittest.TestCase):
    def _contract(self, start, expiry, entry_price, settle_price):
        fut = fc.Bars()
        settle_t = fc.ms(datetime.combine(expiry, datetime.min.time(), timezone.utc) + timedelta(hours=7))
        for t in range(start, settle_t + HOUR, HOUR):
            fut.o[t] = fut.h[t] = fut.l[t] = fut.c[t] = entry_price
        return fut

    def test_basis_captured_at_settlement(self):
        expiry, prev = date(2024, 3, 29), date(2023, 12, 29)
        entry_t = fc.ms(datetime(2023, 12, 30, 8, tzinfo=timezone.utc))
        end = fc.ms(datetime(2024, 4, 15, tzinfo=timezone.utc))
        spot = flat_bars(100.0, entry_t - DAY, end)
        index = flat_bars(100.0, entry_t - DAY, end)
        fut = self._contract(entry_t - DAY, expiry, 102.0, 100.0)
        prev_fut = self._contract(entry_t - 60 * DAY, prev, 101.0, 100.0)
        sleeve = fc.simulate_b("X", spot, index, entry_t, end, 1.0,
                               contracts=[("X_231229", prev, prev_fut), ("X_240329", expiry, fut)])
        entered = [t for t in sleeve.trades if t.get("entered")]
        self.assertEqual(len(entered), 1)
        self.assertAlmostEqual(entered[0]["basis_in"], 0.02)
        # gain = q*(102-100) with q = 1/100 -> 0.02; costs: entry (100*.0012 + 102*.0007)/100, exit (100*.0012 + 100*.0007)/100
        expected_costs = (0.0012 + 1.02 * 0.0007) + (0.0012 + 0.0007)
        self.assertAlmostEqual(entered[0]["costs"], expected_costs, places=9)
        self.assertAlmostEqual(entered[0]["pnl"], 0.02 - expected_costs, places=9)

    def test_skips_contract_when_basis_below_stressed_cost(self):
        expiry, prev = date(2024, 3, 29), date(2023, 12, 29)
        entry_t = fc.ms(datetime(2023, 12, 30, 8, tzinfo=timezone.utc))
        end = fc.ms(datetime(2024, 4, 15, tzinfo=timezone.utc))
        spot = flat_bars(100.0, entry_t - DAY, end)
        fut = self._contract(entry_t - DAY, expiry, 100.5, 100.0)
        sleeve = fc.simulate_b("X", spot, spot, entry_t, end, 2.0,
                               contracts=[("X_231229", prev, fut), ("X_240329", expiry, fut)])
        self.assertFalse(any(t.get("entered") for t in sleeve.trades))


class SummaryTests(unittest.TestCase):
    def test_holdout_has_eleven_quarters(self):
        start, end = fc.PERIODS["holdout"]
        sleeve = fc.Sleeve(equity={t: 0.0 for t in range(fc.ms(start), fc.ms(end), HOUR)})
        self.assertEqual(fc.summarize([sleeve], start, end, 0.04)["quarters_total"], 11)


if __name__ == "__main__":
    unittest.main()
