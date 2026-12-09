"""Download the tutorial's data: BTC daily prices (Binance) and T-bill rates (U.S. Treasury). About 1 MB in total.

Every Binance file is checked against the SHA-256 checksum Binance publishes next to it, and a manifest records the
hash of everything saved, so you can prove later that the data didn't change.

    python3 -m tutorial.download_data
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import time
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "tutorial"
BINANCE = "https://data.binance.vision/data/spot/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-{y}-{m:02d}.zip"
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
            "daily-treasury-rate-archives/bill-rates-{y}.csv")
FIRST, LAST = (2017, 8), (2025, 12)
HEADERS = {"User-Agent": "research-template-tutorial/1.0"}


def fetch(url: str) -> bytes:
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as r:
                return r.read()
        except OSError:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def months():
    y, m = FIRST
    while (y, m) <= LAST:
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def to_ms(value: str) -> int:
    t = int(value)
    return t // 1000 if t > 10**14 else t  # Binance spot archives switched to microseconds in 2025


def download_prices(manifest: dict) -> int:
    rows = []
    for y, m in months():
        url = BINANCE.format(y=y, m=m)
        blob = fetch(url)
        published = fetch(url + ".CHECKSUM").decode().split()[0]
        if hashlib.sha256(blob).hexdigest() != published:
            raise ValueError(f"checksum mismatch for {url}")
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            text = z.read(z.namelist()[0]).decode()
        for r in csv.reader(io.StringIO(text)):
            if r and r[0][:1].isdigit():
                day = datetime.utcfromtimestamp(to_ms(r[0]) / 1000).date().isoformat()
                rows.append((day, r[1], r[2], r[3], r[4]))
    rows.sort()
    path = OUT / "btcusdt_1d.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "high", "low", "close"])
        w.writerows(rows)
    manifest["files"]["btcusdt_1d.csv"] = {"source": "data.binance.vision spot monthly 1d BTCUSDT, checksums verified",
                                           "rows": len(rows), "sha256": sha256_file(path)}
    return len(rows)


def download_tbill(manifest: dict) -> int:
    rates = {}
    for y in range(FIRST[0], LAST[0] + 1):
        for row in csv.DictReader(io.StringIO(fetch(TREASURY.format(y=y)).decode())):
            value = (row.get("13 WEEKS COUPON EQUIVALENT") or "").strip()
            if value:
                rates[datetime.strptime(row["Date"], "%m/%d/%Y").date().isoformat()] = float(value) / 100
    path = OUT / "tbill_13w.csv"
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "rate"])
        w.writerows(sorted(rates.items()))
    manifest["files"]["tbill_13w.csv"] = {"source": "home.treasury.gov daily bill rates, 13-week coupon equivalent",
                                          "rows": len(rates), "sha256": sha256_file(path)}
    return len(rates)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"downloaded_at": datetime.utcnow().isoformat(timespec="seconds") + "Z", "files": {}}
    print("price rows:", download_prices(manifest))
    print("T-bill rows:", download_tbill(manifest))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print("saved to", OUT)


if __name__ == "__main__":
    main()
