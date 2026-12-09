from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone

from research import basis_carry_v1 as bc

T0 = datetime(2024, 1, 1, tzinfo=timezone.utc)
H = bc.HOUR


def t_of(day: int, hour: int = 8) -> int:
    return int((T0 + timedelta(days=day, hours=hour)).timestamp() * 1000)


def market(days=120, expiry_day=90, basis=0.05, spot=100.0, spike=None, asset="BTC", name="BTC-X"):
    """Spot flat; future = spot*(1+basis*remaining/total) converging linearly to spot at expiry."""
    so, sc, fo, fh, fc = {}, {}, {}, {}, {}
    for k in range(days * 24):
        t = int((T0 + timedelta(hours=k)).timestamp() * 1000)
        so[t] = sc[t] = spot
        rem = max(0.0, (t_of(expiry_day) - t) / (t_of(expiry_day) - t_of(0)))
        f = spot * (1 + basis * rem)
        if t <= t_of(expiry_day):
            fo[t] = fc[t] = f
            fh[t] = f * (spike if spike and k == 30 * 24 else 1.0)
    ct = bc.Contract(name, asset, t_of(expiry_day), fo, fh, fc, first_ms=t_of(-2))
    return [ct], {asset: bc.Spot(so, sc)}


TBILL = {T0.date() + timedelta(days=k): 0.04 for k in range(400)}


def run(venue="inverse", stress=1.0, **kw):
    cts, spots = market(**kw)
    return bc.simulate(cts, spots, TBILL, venue, T0, T0 + timedelta(days=110), stress)


class BasisCarryTests(unittest.TestCase):
    def test_held_to_expiry_locks_basis_minus_costs(self):
        book = run(basis=0.05)
        tr = book.trades[0]
        self.assertEqual(tr["reason"], "expiry")
        qty = bc.SLOT / 100
        expected = qty * 100 * 0.05 - 2 * bc.COST_RT / 2 * qty * 100
        self.assertAlmostEqual(tr["pnl"], expected, places=9)

    def test_linear_uses_more_capital(self):
        inv, lin = run("inverse", basis=0.05).trades[0], run("linear", basis=0.05).trades[0]
        self.assertAlmostEqual(lin["pnl"] * 1.5, inv["pnl"], places=9)

    def test_low_basis_never_enters(self):
        self.assertEqual(run(basis=0.005).trades, [])

    def test_threshold_uses_stressed_cost(self):
        # 90 days, basis 1.9%: net at 1x = (0.019-0.003)*365/90 = 6.5% < 7%; never enters at either stress
        self.assertEqual(run(basis=0.019, stress=1.0).trades, [])
        self.assertEqual(len(run(basis=0.03, stress=1.0).trades), 1)
        # basis 2.2%: 1x net 7.7% enters, 2x net 6.5% does not
        self.assertEqual(len(run(basis=0.022, stress=1.0).trades), 1)
        self.assertEqual(run(basis=0.022, stress=2.0).trades, [])

    def test_linear_liquidation_on_spike(self):
        book = run("linear", basis=0.05, spike=1.5)
        self.assertEqual(book.trades[0]["reason"], "liquidated")
        self.assertLess(book.trades[0]["pnl"], -0.05)
        inv = run("inverse", basis=0.05, spike=1.5)
        self.assertEqual(inv.trades[0]["reason"], "expiry")

    def test_idle_cash_earns_tbill_and_rules_shape(self):
        book = run(basis=0.005)
        self.assertAlmostEqual(book.cash, book.tbill_only)
        self.assertGreater(book.cash, 1.0)
        res = bc.evaluate(run(basis=0.05))
        self.assertEqual(len(res["rules"]), 5)
        self.assertFalse(res["rules"]["1_entries_ge_10"])
        self.assertGreater(res["excess_on_deployed"], 0.03)

    def test_no_entry_in_first_24h_of_listing(self):
        cts, spots = market(basis=0.05)
        ct = cts[0]
        first = t_of(0)
        for t in [k for k in ct.o if k < first]:
            del ct.o[t], ct.h[t], ct.c[t]
        ct.first_ms = first
        book = bc.simulate(cts, spots, TBILL, "inverse", T0, T0 + timedelta(days=110), 1.0)
        self.assertEqual(book.trades[0]["entry"], "2024-01-02")

    def test_early_exit_when_basis_collapses(self):
        cts, spots = market(basis=0.05)
        ct = cts[0]
        for t in list(ct.o):
            if t >= t_of(20):
                ct.o[t] = ct.c[t] = ct.h[t] = 100.0  # basis gone at day 20
        book = bc.simulate(cts, spots, TBILL, "inverse", T0, T0 + timedelta(days=110), 1.0)
        self.assertEqual(book.trades[0]["reason"], "early_exit")
        self.assertEqual(book.trades[0]["exit"], "2024-01-21")


if __name__ == "__main__":
    unittest.main()
