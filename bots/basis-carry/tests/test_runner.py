from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from basis_carry import runner as R
from basis_carry import strategy as S
from basis_carry.deribit import Client, DeribitError

DAY = S.DAY_MS
NOW = int(datetime(2027, 1, 4, 8, 5, tzinfo=timezone.utc).timestamp() * 1000)  # decision hour


class FakeExchange:
    """Deribit-shaped fake: inverse futures, IOC sells fill at the bid, market buys fill at the ask."""

    def __init__(self, mark=104.0, index=100.0, days=100, fill=True, spot_fill=True):
        self.inst = {"instrument_name": "BTC-X", "base_currency": "BTC", "contract_size": 10.0,
                     "expiration_timestamp": NOW + days * DAY, "creation_timestamp": NOW - 60 * DAY,
                     "settlement_period": "quarter"}
        self.mark, self.index, self.fill, self.spot_fill = mark, index, fill, spot_fill
        self.coin = 0.0  # coin bought by the strategy on spot
        self.pos: dict[str, float] = {}
        self.orders: list[tuple] = []
        self.cancelled = 0
        self.ts = NOW

    def futures(self, currency):
        return [self.inst] if currency == "BTC" else []

    def ticker(self, name):
        return {"mark_price": self.mark, "index_price": self.index, "best_bid_price": self.mark - 0.5,
                "best_ask_price": self.mark + 0.5, "timestamp": self.ts}

    def tickers(self, currency):
        return {"BTC-X": self.ticker("BTC-X")} if currency == "BTC" else {}

    def positions(self, currency):
        return [{"instrument_name": k, "size": -v, "direction": "sell"} for k, v in self.pos.items()
                if v and currency == "BTC"]

    def sell(self, name, amount, price, label):
        self.orders.append(("sell", name, amount, label))
        filled = amount if self.fill else 0
        self.pos[name] = self.pos.get(name, 0) + filled
        return {"order": {"filled_amount": filled, "average_price": price, "order_id": "o1"},
                "trades": [{"fee": 0.0000005 * filled}] if filled else []}

    def buy_to_close(self, name, amount, label):
        self.orders.append(("buy", name, amount, label))
        self.pos[name] = max(0.0, self.pos.get(name, 0) - amount)
        return {"order": {"filled_amount": amount, "average_price": self.mark + 0.5, "order_id": "o2"},
                "trades": [{"fee": 0.0000005 * amount}]}

    def spot_ticker(self, currency):
        return {"best_ask_price": self.index * 1.001, "best_bid_price": self.index * 0.999, "index_price": self.index}

    def spot_buy(self, name, coin, limit, label):
        self.orders.append(("spot_buy", name, coin, label))
        filled = coin if self.spot_fill else 0.0
        self.coin += filled
        return {"order": {"filled_amount": filled, "average_price": self.index * 1.001, "order_id": "s1"},
                "trades": [{"fee": 0.0005 * filled * self.index, "fee_currency": "USDC"}] if filled else []}

    def spot_sell(self, name, coin, label):
        self.orders.append(("spot_sell", name, coin, label))
        self.coin -= coin
        return {"order": {"filled_amount": coin, "average_price": self.index * 0.999, "order_id": "s2"},
                "trades": [{"fee": 0.0005 * coin * self.index, "fee_currency": "USDC"}]}

    def cancel_all(self):
        self.cancelled += 1

    def public(self, method, **kw):
        assert method == "get_delivery_prices"
        return {"data": [{"delivery_price": self.index}]}


class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = R.Store(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def run_cycle(self, ex, now=NOW, tbill=0.04):
        return R.cycle(ex, self.store, now_ms=now, tbill=tbill, capital_usd=500.0)

    def test_rich_basis_enters_one_slot_short_at_bid(self):
        ex = FakeExchange(mark=104.0)  # 4% over 100 days: net (0.04-0.006)*3.65 = 12.4% >= 7%
        status = self.run_cycle(ex)
        self.assertEqual(status["actions"][0]["entry"], "BTC-X")
        self.assertEqual(ex.orders[0][0], "spot_buy")
        side, name, face, label = ex.orders[1]
        self.assertEqual((side, name), ("sell", "BTC-X"))
        self.assertEqual(face % 10, 0)
        self.assertAlmostEqual(face, 125 * 103.5 / 100, delta=10)
        self.assertEqual(len(self.store.state["positions"]), 1)

    def test_thin_basis_or_outside_decision_hour_does_nothing(self):
        self.run_cycle(FakeExchange(mark=101.0))
        self.assertEqual(self.store.state["positions"], [])
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex, now=NOW + 3 * 3_600_000)
        self.assertEqual(ex.orders, [])

    def test_one_decision_per_day(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        ex.inst = dict(ex.inst, instrument_name="BTC-Y")
        self.run_cycle(ex, now=NOW + 600_000)
        self.assertEqual(len([o for o in ex.orders if o[0] == "sell"]), 1)

    def test_listing_day_and_short_tenor_skipped(self):
        ex = FakeExchange(mark=104.0)
        ex.inst["creation_timestamp"] = NOW - 3_600_000
        self.run_cycle(ex)
        self.assertEqual(ex.orders, [])
        self.store.state["last_decision_day"] = None
        self.run_cycle(FakeExchange(mark=104.0, days=20))
        self.assertEqual(self.store.state["positions"], [])

    def test_unfilled_future_unwinds_the_coin(self):
        ex = FakeExchange(mark=104.0, fill=False)
        self.run_cycle(ex)
        self.assertEqual(self.store.state["positions"], [])
        self.assertEqual([o[0] for o in ex.orders], ["spot_buy", "sell", "spot_sell"])
        self.assertAlmostEqual(ex.coin, 0.0)

    def test_unfilled_spot_places_no_future(self):
        ex = FakeExchange(mark=104.0, spot_fill=False)
        self.run_cycle(ex)
        self.assertEqual([o[0] for o in ex.orders], ["spot_buy"])
        self.assertEqual(self.store.state["positions"], [])

    def test_exits_and_kill_sell_the_coin(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        self.assertGreater(ex.coin, 0)
        self.store.kill_flag.touch()
        self.run_cycle(ex, now=NOW + 600_000)
        self.assertAlmostEqual(ex.coin, 0.0)
        self.assertEqual(ex.orders[-1][0], "spot_sell")

    def test_virtual_spot_mode_places_no_spot_orders(self):
        ex = FakeExchange(mark=104.0)
        with mock.patch.object(R, "SPOT_LEG", "virtual"):
            self.run_cycle(ex)
        self.assertEqual([o[0] for o in ex.orders], ["sell"])
        self.assertEqual(self.store.state["positions"][0]["spot_leg"], "virtual")

    def test_drill_skipped_while_strategy_positions_open(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        n = len(ex.orders)
        with mock.patch.object(R, "_now_ms", return_value=NOW + 600_000):
            self.assertEqual(R.drill(ex, self.store), {"skipped": "strategy positions open"})
        self.assertEqual(len(ex.orders), n)
        self.assertEqual(len(self.store.state["positions"]), 1)

    def test_early_exit_when_basis_collapses_next_day(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        ex.mark, ex.ts = 100.1, NOW + DAY
        status = self.run_cycle(ex, now=NOW + DAY)
        self.assertIn("early_exit", status["actions"][0])
        self.assertEqual(self.store.state["positions"], [])
        self.assertEqual(self.store.state["round_trips"], 1)
        self.assertGreater(self.store.state["realized_usd"], 0)

    def test_kill_flag_flattens_and_halts(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        self.store.kill_flag.touch()
        status = self.run_cycle(ex, now=NOW + 600_000)
        self.assertEqual(status["state"], "halted")
        self.assertEqual(ex.pos["BTC-X"], 0)
        self.assertTrue(status["actions"][0]["kill"]["flat"])
        self.assertEqual(ex.cancelled, 1)
        ex.mark = 110.0  # still halted next cycle: no new orders
        n = len(ex.orders)
        self.run_cycle(ex, now=NOW + DAY)
        self.assertEqual(len(ex.orders), n)

    def test_unreconciled_exchange_position_halts(self):
        ex = FakeExchange(mark=101.0)
        ex.pos["BTC-X"] = 50.0  # exchange holds something state does not
        status = self.run_cycle(ex)
        self.assertEqual(status["halted"]["reason"], "unreconciled_positions")
        self.assertEqual(ex.pos["BTC-X"], 0)

    def test_loss_cap_kills(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        self.store.state["realized_usd"] = -130.0  # beyond 25% of $500
        status = self.run_cycle(ex, now=NOW + 600_000)
        self.assertEqual(status["halted"]["reason"], "loss_cap")

    def test_daily_stop_blocks_entries_only(self):
        ex = FakeExchange(mark=101.0)
        self.run_cycle(ex, now=NOW - 3_600_000)  # sets day start at 07:05
        self.store.state["realized_usd"] = -30.0  # -6% of capital today
        ex.mark = 104.0
        status = self.run_cycle(ex)
        self.assertIn("daily_loss_stop", status["warnings"])
        self.assertEqual(ex.orders, [])
        self.assertIsNone(status.get("halted"))

    def test_stale_data_blocks_decisions(self):
        ex = FakeExchange(mark=104.0)
        self.run_cycle(ex)
        ex.ts = NOW - 10 * 60_000
        ex.mark = 100.0
        status = self.run_cycle(ex, now=NOW + DAY)
        self.assertIn("stale_data", status["warnings"])
        self.assertEqual(len(self.store.state["positions"]), 1)

    def test_expiry_settles_at_delivery_price(self):
        ex = FakeExchange(mark=104.0, days=31)
        self.run_cycle(ex)
        ex.pos.clear()  # exchange settled it
        status = self.run_cycle(ex, now=NOW + 32 * DAY)
        trade_log = (Path(self.tmp.name) / "trades.jsonl").read_text()
        self.assertIn('"reason": "expiry"', trade_log)
        self.assertEqual(status["positions"], [])

    def test_retry_drill_runs_only_if_no_drill_passed_today(self):
        ex = FakeExchange(mark=101.0)
        with mock.patch.object(R, "_now_ms", return_value=NOW):
            R.drill(ex, self.store)
            n = len(ex.orders)
            self.assertEqual(R.drill(ex, self.store, retry=True), {"skipped": "a drill already passed today"})
        self.assertEqual(len(ex.orders), n)
        self.assertEqual(self.store.state["drills_passed"], 1)
        with mock.patch.object(R, "_now_ms", return_value=NOW + DAY):
            self.assertTrue(R.drill(ex, self.store, retry=True)["flat"])
        self.assertEqual(self.store.state["drills_passed"], 2)

    def test_drill_opens_one_contract_and_flattens_without_halting(self):
        ex = FakeExchange(mark=101.0)
        with mock.patch.object(R, "_now_ms", return_value=NOW):
            res = R.drill(ex, self.store)
        self.assertTrue(res["opened_and_seen_on_exchange"])
        self.assertTrue(res["flat"])
        self.assertEqual([o[0] for o in ex.orders], ["spot_buy", "sell", "buy", "spot_sell"])
        self.assertEqual(ex.orders[1][2], 10.0)
        self.assertAlmostEqual(ex.coin, 0.0)
        self.assertEqual(self.store.state["drills_passed"], 1)
        self.assertIsNone(self.store.state["halted"])
        self.assertEqual((self.store.state["drills"], self.store.state["round_trips"]), (1, 0))


class StrategyMatchesBacktestTests(unittest.TestCase):
    def test_net_and_early_exit_match_research_module(self):
        import sys
        sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
        from research import basis_carry_v1 as research
        self.assertAlmostEqual(S.net_annualized(0.04, 100, S.COST_RT * S.STRESS),
                               research.net_annualized(0.04, 100, research.COST_RT * 2, 1.0))
        self.assertEqual((S.MIN_DAYS, S.EARLY_EXIT_MIN_DAYS, S.MAX_OPEN, S.SLOT_FRACTION),
                         (research.MIN_DAYS, research.EARLY_EXIT_MIN_DAYS, research.MAX_OPEN, research.SLOT))
        self.assertEqual(S.LISTING_SKIP_MS, research.LISTING_SKIP_MS)

    def test_inverse_pnl_matches_research(self):
        # locked: q*(f0 - s0) at convergence
        self.assertAlmostEqual(S.position_pnl_usd(1.0, 100, 104, 104, 120, 120), 4.0)
        # equals the backtest's form coin*spot*f0/fut - coin*spot0 when face = coin*f0
        self.assertAlmostEqual(S.position_pnl_usd(1.0, 100, 104, 104, 90, 95), 90 * 104 / 95 - 100)


class ClientSafetyTests(unittest.TestCase):
    def test_confirm_rereads_an_order_reported_unfilled(self):
        """Seen on testnet 2026-11-29: a spot IOC buy answered filled_amount 0 but had filled."""
        calls = []

        def private(method, **kw):
            calls.append(method)
            if method == "buy":
                return {"order": {"order_id": "BTC_USDC-1", "order_state": "open", "filled_amount": 0}, "trades": []}
            if method == "get_order_state":
                return {"order_id": "BTC_USDC-1", "order_state": "filled", "filled_amount": 0.00016854,
                        "average_price": 59190.54}
            if method == "get_user_trades_by_order":
                return [{"fee": 0.005, "fee_currency": "USDC"}]
            raise AssertionError(method)

        c = Client(client_id="x", client_secret="y")
        with mock.patch.object(c, "private", side_effect=private):
            res = c.spot_buy("BTC_USDC", 0.00016854, 59300.0, "t")
        filled, avg, fee = R._fill(res, 59500.0)
        self.assertEqual(calls, ["buy", "get_order_state", "get_user_trades_by_order"])
        self.assertEqual((filled, avg, fee), (0.00016854, 59190.54, 0.005))

    def test_mainnet_refused(self):
        with self.assertRaises(DeribitError):
            Client(base="https://www.deribit.com/api/v2")

    def test_private_without_credentials_raises(self):
        with mock.patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(DeribitError):
                Client().private("get_positions", currency="BTC")


class TbillFallbackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = R.Store(Path(self.tmp.name))

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_failure_uses_recent_cache_with_warning(self):
        self.store.state["tbill"] = {"day": "2026-11-30", "rate": 0.042}
        warnings = []
        with mock.patch("research.basis_scanner_v1.latest_tbill", side_effect=OSError("404")):
            self.assertEqual(R._tbill(self.store, "2026-12-02", warnings), 0.042)
        self.assertEqual(warnings[0]["using_cached_from"], "2026-11-30")

    def test_fetch_failure_with_old_or_no_cache_raises(self):
        with mock.patch("research.basis_scanner_v1.latest_tbill", side_effect=OSError("404")):
            with self.assertRaises(OSError):
                R._tbill(self.store, "2026-12-02", [])
            self.store.state["tbill"] = {"day": "2026-11-20", "rate": 0.042}
            with self.assertRaises(OSError):
                R._tbill(self.store, "2026-12-02", [])

    def test_fetch_success_refreshes_cache(self):
        with mock.patch("research.basis_scanner_v1.latest_tbill", return_value=(None, 0.043)):
            self.assertEqual(R._tbill(self.store, "2026-12-02"), 0.043)
        self.assertEqual(self.store.state["tbill"], {"day": "2026-12-02", "rate": 0.043})


if __name__ == "__main__":
    unittest.main()
