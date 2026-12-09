from __future__ import annotations

from datetime import date
import unittest

from research import basis_scanner_v1 as bs

NOW = 1_795_000_000_000
DAY = bs.DAY_MS


class CalculationTests(unittest.TestCase):
    def test_net_annualized_formula(self):
        # 2% basis, 100 days: (0.02 - 0.003) * 365 / 100 / 1.1
        self.assertAlmostEqual(bs.net_annualized(0.02, 100), 0.014 * 3.65)
        self.assertAlmostEqual(bs.net_annualized(0.02, 100, "bybit"), 0.014 * 3.65 / 1.5)

    def test_candidate_threshold_and_min_days(self):
        quotes = [
            bs.Quote("deribit", "rich", "BTC", NOW + 100 * DAY, 103.0, 100.0),  # net ~8.8% vs hurdle 7.4%
            bs.Quote("deribit", "thin", "BTC", NOW + 100 * DAY, 101.0, 100.0),  # net ~1.5%
            bs.Quote("deribit", "short", "BTC", NOW + 10 * DAY, 105.0, 100.0),  # under 30 days, ignored
        ]
        rows = bs.evaluate(quotes, NOW, tbill=0.044)
        self.assertEqual([r["contract"] for r in rows], ["rich", "thin"])
        self.assertTrue(rows[0]["candidate"])
        self.assertFalse(rows[1]["candidate"])
        self.assertAlmostEqual(rows[0]["hurdle"], 0.074)


class ParsingTests(unittest.TestCase):
    def test_binance_keeps_trading_quarterlies_only(self):
        info = {"symbols": [
            {"symbol": "BTCUSDT_270326", "contractType": "NEXT_QUARTER", "status": "TRADING", "deliveryDate": NOW + 120 * DAY},
            {"symbol": "BTCUSDT", "contractType": "PERPETUAL", "status": "TRADING", "deliveryDate": 0},
            {"symbol": "SOLUSDT_270326", "contractType": "NEXT_QUARTER", "status": "TRADING", "deliveryDate": NOW},
        ]}
        premium = {"BTCUSDT_270326": {"markPrice": "101", "indexPrice": "100"}, "SOLUSDT_270326": {"markPrice": "1", "indexPrice": "1"}}
        quotes = bs.parse_binance(info, premium)
        self.assertEqual([(q.contract, q.asset) for q in quotes], [("BTCUSDT_270326", "BTC")])

    def test_bybit_dated_only(self):
        tickers = {"result": {"list": [
            {"symbol": "BTCUSDT-26MAR27", "deliveryTime": str(NOW + 120 * DAY), "markPrice": "101", "indexPrice": "100"},
            {"symbol": "BTCUSDT", "deliveryTime": "0", "markPrice": "100", "indexPrice": "100"},
        ]}}
        self.assertEqual([q.contract for q in bs.parse_bybit(tickers)], ["BTCUSDT-26MAR27"])

    def test_deribit_skips_perpetual(self):
        instruments = {"result": [
            {"instrument_name": "BTC-26MAR27", "expiration_timestamp": NOW + 120 * DAY, "settlement_period": "month"},
            {"instrument_name": "BTC-PERPETUAL", "expiration_timestamp": 32503708800000, "settlement_period": "perpetual"},
        ]}
        summaries = {"result": [
            {"instrument_name": "BTC-26MAR27", "mark_price": 101.0, "estimated_delivery_price": 100.0},
            {"instrument_name": "BTC-PERPETUAL", "mark_price": 100.0, "estimated_delivery_price": 100.0},
        ]}
        self.assertEqual([q.contract for q in bs.parse_deribit("BTC", instruments, summaries)], ["BTC-26MAR27"])

    def test_tbill_csv(self):
        text = 'Date,"13 WEEKS BANK DISCOUNT","13 WEEKS COUPON EQUIVALENT"\n11/20/2026,4.20,4.31\n11/19/2026,4.21,\n'
        self.assertEqual(bs.parse_tbill_csv(text), {date(2026, 11, 20): 0.0431})


if __name__ == "__main__":
    unittest.main()
