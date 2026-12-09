"""Download Deribit expired BTC/ETH monthly and quarterly futures (hourly) for basis carry v1.

    python3 -m research.basis_carry_v1_download

Free public history API; no credentials. Writes one gzip JSON per instrument plus manifest.json (SHA-256 hashes).
"""
from __future__ import annotations

import gzip
import hashlib
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "data/basis-carry-v1/deribit"
BASE = "https://history.deribit.com/api/v2/public"
START = datetime(2021, 1, 1, tzinfo=timezone.utc)
END = datetime(2026, 11, 1, tzinfo=timezone.utc)
CHUNK_MS = 150 * 86_400_000
UA = "research-template/1.0"


def get(path: str) -> dict:
    for attempt in range(5):
        try:
            req = urllib.request.Request(f"{BASE}/{path}", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read())["result"]
        except Exception:
            time.sleep(2 ** attempt)
    raise RuntimeError(path)


def instruments(currency: str) -> list[dict]:
    """Monthly/quarterly futures expiring inside the study window."""
    start, end = START.timestamp() * 1000, END.timestamp() * 1000
    rows = get(f"get_instruments?currency={currency}&kind=future&expired=true")
    return [i for i in rows if i.get("settlement_period") in ("month", "quarter")
            and start < i["expiration_timestamp"] <= end + 31 * 86_400_000]


def bars(name: str, t0: int, t1: int) -> dict[int, list[float]]:
    out: dict[int, list[float]] = {}
    t = t0
    while t < t1:
        r = get(f"get_tradingview_chart_data?instrument_name={name}&start_timestamp={t}"
                f"&end_timestamp={min(t + CHUNK_MS, t1)}&resolution=60")
        if r.get("status") == "ok":
            for k, ts in enumerate(r["ticks"]):
                out[ts] = [r["open"][k], r["high"][k], r["low"][k], r["close"][k], r["volume"][k]]
        t += CHUNK_MS
    return out


def main() -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    manifest = {"source": BASE, "downloaded_at": datetime.now(timezone.utc).isoformat(), "files": {}}
    for cur in ("BTC", "ETH"):
        for inst in instruments(cur):
            name = inst["instrument_name"]
            path = ROOT / f"{name}.json.gz"
            if not path.exists():
                data = bars(name, inst["creation_timestamp"], inst["expiration_timestamp"] + 3_600_000)
                blob = {"instrument": name, "currency": cur, "settlement_period": inst["settlement_period"],
                        "expiration_ms": inst["expiration_timestamp"], "creation_ms": inst["creation_timestamp"],
                        "bars": {str(k): v for k, v in sorted(data.items())}}
                with gzip.open(path, "wt") as fh:
                    json.dump(blob, fh)
                print(name, len(data), "bars", flush=True)
            manifest["files"][path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(len(manifest["files"]), "instruments")


if __name__ == "__main__":
    main()
