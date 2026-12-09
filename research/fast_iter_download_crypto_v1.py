"""Download free crypto history for the fast-iteration carry sprint (2026-11-22 plan).

Sources (all public, no account):
- data.binance.vision monthly archives, each verified against Binance's published .CHECKSUM
- Hyperliquid public info API fundingHistory
- U.S. Treasury daily bill rates (13-week coupon equivalent) as the cash hurdle

Files are hashed once into manifest.json. Re-running skips files already present and verified.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterable

BINANCE = "https://data.binance.vision/data"
HYPERLIQUID = "https://api.hyperliquid.xyz/info"
TREASURY_BILLS = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
                  "daily-treasury-rates.csv/{year}/all?type=daily_treasury_bill_rates&field_tdr_date_value={year}")
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "data/free-crypto-20261122"
USER_AGENT = "research-template-downloader/1.0"

PERPS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")
QUARTERLY_BASES = ("BTCUSDT", "ETHUSDT")  # Binance has no USDT-margined SOL quarterlies.
HL_COINS = ("BTC", "ETH", "SOL")
FIRST_MONTH = (2021, 1)
LAST_MONTH = (2026, 10)  # last complete month before the plan date


def months(first: tuple[int, int], last: tuple[int, int]) -> Iterable[tuple[int, int]]:
    year, month = first
    while (year, month) <= last:
        yield year, month
        month += 1
        if month == 13:
            year, month = year + 1, 1


def quarterly_expiries(first: tuple[int, int], last: tuple[int, int]) -> list[date]:
    """Last Friday of Mar/Jun/Sep/Dec: Binance quarterly delivery dates."""
    out = []
    for year in range(first[0], last[0] + 2):
        for month in (3, 6, 9, 12):
            day = date(year, month + 1, 1) if month < 12 else date(year + 1, 1, 1)
            day = date.fromordinal(day.toordinal() - 1)
            while day.weekday() != 4:
                day = date.fromordinal(day.toordinal() - 1)
            out.append(day)
    return out


def binance_jobs() -> list[tuple[str, str]]:
    """(relative path under BINANCE, local relative path) for every archive file."""
    jobs = []
    for year, month in months(FIRST_MONTH, LAST_MONTH):
        stamp = f"{year:04d}-{month:02d}"
        for sym in PERPS:
            jobs.append((f"futures/um/monthly/fundingRate/{sym}/{sym}-fundingRate-{stamp}.zip", f"binance/um/fundingRate/{sym}"))
            jobs.append((f"futures/um/monthly/klines/{sym}/1h/{sym}-1h-{stamp}.zip", f"binance/um/klines_1h/{sym}"))
            jobs.append((f"futures/um/monthly/markPriceKlines/{sym}/1h/{sym}-1h-{stamp}.zip", f"binance/um/markPriceKlines_1h/{sym}"))
            jobs.append((f"spot/monthly/klines/{sym}/1h/{sym}-1h-{stamp}.zip", f"binance/spot/klines_1h/{sym}"))
        for sym in QUARTERLY_BASES:
            jobs.append((f"futures/um/monthly/indexPriceKlines/{sym}/1h/{sym}-1h-{stamp}.zip", f"binance/um/indexPriceKlines_1h/{sym}"))
    for expiry in quarterly_expiries(FIRST_MONTH, LAST_MONTH):
        if (expiry.year, expiry.month) < FIRST_MONTH:
            continue
        for base in QUARTERLY_BASES:
            sym = f"{base}_{expiry:%y%m%d}"
            # Quarterlies list roughly six months before expiry; probe seven and skip missing months.
            start = (expiry.year - (1 if expiry.month <= 7 else 0), (expiry.month - 7) % 12 + 1)
            end = min((expiry.year, expiry.month), LAST_MONTH)
            for year, month in months(start, end):
                stamp = f"{year:04d}-{month:02d}"
                jobs.append((f"futures/um/monthly/klines/{sym}/1h/{sym}-1h-{stamp}.zip", f"binance/um/klines_1h/{sym}"))
    return jobs


def fetch(url: str, *, data: bytes | None = None, retries: int = 6) -> bytes | None:
    headers = {"User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code != 429 and exc.code < 500:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            pass
        time.sleep(min(60, 2 ** (attempt + 1)))  # rate limits (HTTP 429) need more than a second or two
    raise RuntimeError(f"failed after {retries} attempts: {url}")


def sha256(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()


def download_binance(out: Path, manifest: dict, jobs: list[tuple[str, str]]) -> dict[str, int]:
    counts = {"downloaded": 0, "cached": 0, "missing": 0}
    for remote, local_dir in jobs:
        target = out / local_dir / Path(remote).name
        key = str(target.relative_to(out))
        if target.exists() and manifest["files"].get(key, {}).get("sha256") == sha256(target.read_bytes()):
            counts["cached"] += 1
            continue
        blob = fetch(f"{BINANCE}/{remote}")
        if blob is None:
            counts["missing"] += 1
            continue
        checksum = fetch(f"{BINANCE}/{remote}.CHECKSUM")
        digest = sha256(blob)
        if checksum is not None and checksum.split()[0].decode() != digest:
            raise RuntimeError(f"checksum mismatch for {remote}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        manifest["files"][key] = {"source": f"{BINANCE}/{remote}", "sha256": digest, "bytes": len(blob),
                                  "publisher_checksum_verified": checksum is not None}
        counts["downloaded"] += 1
    return counts


def download_hyperliquid(out: Path, manifest: dict) -> dict[str, int]:
    rows_by_coin = {}
    for coin in HL_COINS:
        rows, start = [], 0
        while True:
            body = json.dumps({"type": "fundingHistory", "coin": coin, "startTime": start}).encode()
            page = json.loads(fetch(HYPERLIQUID, data=body) or b"[]")
            if not page:
                break
            rows.extend(page)
            next_start = page[-1]["time"] + 1
            if next_start <= start or len(page) < 2:
                break
            start = next_start
            time.sleep(1.0)  # stay well inside the public rate limit
        target = out / f"hyperliquid/fundingHistory/{coin}.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        blob = json.dumps(rows, separators=(",", ":")).encode()
        target.write_bytes(blob)
        manifest["files"][str(target.relative_to(out))] = {"source": f"{HYPERLIQUID} fundingHistory {coin}",
                                                          "sha256": sha256(blob), "bytes": len(blob), "rows": len(rows)}
        rows_by_coin[coin] = len(rows)
    return rows_by_coin


def download_tbill(out: Path, manifest: dict) -> int:
    """Treasury daily bill rates; FRED's CSV endpoint hangs for non-browser clients."""
    lines = 0
    for year in range(FIRST_MONTH[0], LAST_MONTH[0] + 1):
        url = TREASURY_BILLS.format(year=year)
        blob = fetch(url)
        if blob is None:
            raise RuntimeError(f"Treasury bill rates unavailable for {year}")
        target = out / f"treasury/daily_treasury_bill_rates_{year}.csv"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        manifest["files"][str(target.relative_to(out))] = {"source": url, "sha256": sha256(blob), "bytes": len(blob)}
        lines += blob.count(b"\n")
    return lines


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    out: Path = args.out
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"files": {}}
    summary = {"binance": download_binance(out, manifest, binance_jobs())}
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    summary["hyperliquid_rows"] = download_hyperliquid(out, manifest)
    summary["treasury_bill_lines"] = download_tbill(out, manifest)
    manifest["generated_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    manifest["summary"] = summary
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True))
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
