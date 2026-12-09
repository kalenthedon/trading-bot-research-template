"""Minimal Deribit JSON-RPC client over HTTPS. Testnet only until the owner approves rung 2."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

TESTNET = "https://test.deribit.com/api/v2"
MAINNET = "https://www.deribit.com/api/v2"


RETRY_CODES = (10028, 11030)


class DeribitError(RuntimeError):
    pass


class Client:
    def __init__(self, base: str = TESTNET, client_id: str | None = None, client_secret: str | None = None,
                 timeout: float = 20.0):
        if base != TESTNET:
            # Rung 2 needs written owner approval (paper-to-live-ladder.md); this build refuses mainnet outright.
            raise DeribitError("mainnet is disabled in the rung-1 build")
        self.base, self.timeout = base, timeout
        self.client_id = client_id if client_id is not None else os.environ.get("DERIBIT_CLIENT_ID")
        self.client_secret = client_secret if client_secret is not None else os.environ.get("DERIBIT_CLIENT_SECRET")
        self._token: str | None = None
        self._token_expiry = 0.0

    @property
    def has_credentials(self) -> bool:
        return bool(self.client_id and self.client_secret)

    def _http(self, method: str, params: dict, token: str | None) -> dict:
        query = urllib.parse.urlencode({k: (str(v).lower() if isinstance(v, bool) else v) for k, v in params.items()})
        req = urllib.request.Request(f"{self.base}/{method}?{query}", headers={"User-Agent": "research-template-basis-carry/1.0"})
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    body = json.loads(r.read())
            except urllib.error.HTTPError as exc:  # Deribit returns JSON errors with 400/429
                body = json.loads(exc.read() or b"{}")
            # 10028 too_many_requests, 11030 connection_not_ready (testnet matching engine): back off and retry
            if body.get("error", {}).get("code") not in RETRY_CODES:
                break
            time.sleep(1.5 * (attempt + 1))
        if "error" in body:
            # Never include params: private calls may carry identifiers.
            err = body["error"]
            data = err.get("data") if isinstance(err.get("data"), dict) else {}
            detail = ", ".join(f"{k}={data[k]}" for k in ("param", "reason") if k in data)  # names only, no values
            raise DeribitError(f"{method}: {err.get('message')} ({err.get('code')}){' [' + detail + ']' if detail else ''}")
        return body["result"]

    def _auth(self) -> str:
        if self._token and time.time() < self._token_expiry - 60:
            return self._token
        if not self.has_credentials:
            raise DeribitError("no testnet API credentials configured")
        r = self._http("public/auth", {"grant_type": "client_credentials", "client_id": self.client_id,
                                       "client_secret": self.client_secret}, None)
        self._token, self._token_expiry = r["access_token"], time.time() + float(r.get("expires_in", 900))
        return self._token

    def public(self, method: str, **params) -> dict | list:
        return self._http(f"public/{method}", params, None)

    def private(self, method: str, **params) -> dict | list:
        return self._http(f"private/{method}", params, self._auth())

    # ---- convenience
    def futures(self, currency: str) -> list[dict]:
        return [i for i in self.public("get_instruments", currency=currency, kind="future")
                if i.get("settlement_period") != "perpetual"]

    def ticker(self, name: str) -> dict:
        return self.public("ticker", instrument_name=name)

    def tickers(self, currency: str) -> dict[str, dict]:
        """All dated futures for a currency in two calls, shaped like `ticker` (rate-limit friendly)."""
        index = self.public("get_index_price", index_name=f"{currency.lower()}_usd")["index_price"]
        return {r["instrument_name"]: {"mark_price": r["mark_price"], "index_price": index,
                                       "best_bid_price": r.get("bid_price"), "best_ask_price": r.get("ask_price"),
                                       "timestamp": r["creation_timestamp"]}
                for r in self.public("get_book_summary_by_currency", currency=currency, kind="future")}

    def positions(self, currency: str) -> list[dict]:
        return [p for p in self.private("get_positions", currency=currency, kind="future") if p.get("size")]

    def sell(self, name: str, amount: float, price: float, label: str) -> dict:
        return self.confirm(self.private("sell", instrument_name=name, amount=amount, type="limit", price=price,
                            time_in_force="immediate_or_cancel", label=label))

    def spot_buy(self, name: str, coin: float, limit: float, label: str) -> dict:
        return self.confirm(self.private("buy", instrument_name=name, amount=coin, type="limit", price=limit,
                            time_in_force="immediate_or_cancel", label=label))

    def spot_sell(self, name: str, coin: float, label: str) -> dict:
        return self.confirm(self.private("sell", instrument_name=name, amount=coin, type="market", label=label))

    def spot_ticker(self, currency: str) -> dict:
        return self.public("ticker", instrument_name=f"{currency}_USDC")

    def buy_to_close(self, name: str, amount: float, label: str) -> dict:
        return self.confirm(self.private("buy", instrument_name=name, amount=amount, type="market", reduce_only=True, label=label))

    def confirm(self, result: dict, timeout_s: float = 5.0) -> dict:
        """Re-read an order until it is final, with its trades. Deribit's immediate response can report 0 filled for
        an order that fills a moment later (seen on spot IOC orders)."""
        order_id = result.get("order", {}).get("order_id")
        if not order_id:
            return result
        deadline = time.time() + timeout_s
        while True:
            order = self.private("get_order_state", order_id=order_id)
            if order.get("order_state") in ("filled", "cancelled", "rejected") or time.time() > deadline:
                break
            time.sleep(0.5)
        trades = self.private("get_user_trades_by_order", order_id=order_id) if order.get("filled_amount") else []
        return {"order": order, "trades": trades}

    def cancel_all(self) -> None:
        self.private("cancel_all")
