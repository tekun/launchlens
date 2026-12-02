"""'Where are they now?' - re-measure every graduated token in the dataset with CoinGecko.

One /tokens/multi call covers 30 mints, so the full 5,417-token cohort costs ~181 calls.
Output: data/cohort_snapshot.csv.gz (one row per mint, CoinGecko fields + fetch time).
"""
import csv
import gzip
import os
import time

from .api import CoinGecko, fnum
from .dataset import HERE, load

SNAPSHOT = os.path.join(HERE, "data", "cohort_snapshot.csv.gz")
FIELDS = ["mint", "fetched_utc", "found", "price_usd", "fdv_usd", "market_cap_usd",
          "reserve_usd", "vol24h_usd", "n_top_pools", "coingecko_coin_id",
          "launchpad_completed_at", "migrated_pool"]


def fetch_cohort(cg: CoinGecko, ttl=24 * 3600, limit=0, batch=30):
    rows = load()
    mints = [r["mint"] for r in rows if r["mint"]]
    if limit:
        mints = mints[:limit]
    out = []
    t0 = time.time()
    for i in range(0, len(mints), batch):
        chunk = mints[i:i + batch]
        body = cg.tokens_multi(chunk, ttl=ttl)
        if body is None:  # rate-limited or network failure: one slow retry, then leave unfetched
            time.sleep(60)
            body = cg.tokens_multi(chunk, ttl=ttl)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        got = {}
        for d in (body or {}).get("data", []):
            a = d.get("attributes", {})
            lp = a.get("launchpad_details") or {}
            got[a.get("address")] = {
                "found": 1,
                "price_usd": fnum(a.get("price_usd")),
                "fdv_usd": fnum(a.get("fdv_usd")),
                "market_cap_usd": fnum(a.get("market_cap_usd")),
                "reserve_usd": fnum(a.get("total_reserve_in_usd")),
                "vol24h_usd": fnum((a.get("volume_usd") or {}).get("h24")),
                "n_top_pools": len(((d.get("relationships") or {}).get("top_pools") or {}).get("data") or []),
                "coingecko_coin_id": a.get("coingecko_coin_id") or "",
                "launchpad_completed_at": lp.get("completed_at") or "",
                "migrated_pool": lp.get("migrated_destination_pool_address") or "",
            }
        for m in chunk:
            rec = {"mint": m, "fetched_utc": stamp, "found": 0}
            rec.update(got.get(m, {}))
            out.append(rec)
        if (i // batch) % 10 == 0 or body is None:
            print(f"  cohort {i + len(chunk)}/{len(mints)}  ({time.time() - t0:.0f}s, {cg.calls} calls)")
    with gzip.open(SNAPSHOT, "wt", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in out:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in FIELDS})
    print(f"wrote {SNAPSHOT} ({len(out)} rows, {sum(r['found'] for r in out)} found)")
    return out


def load_snapshot(path=SNAPSHOT):
    if not os.path.exists(path):
        return None
    res = {}
    with gzip.open(path, "rt", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            for k in ("price_usd", "fdv_usd", "market_cap_usd", "reserve_usd", "vol24h_usd"):
                r[k] = fnum(r[k])
            r["found"] = int(r["found"] or 0)
            r["n_top_pools"] = int(r["n_top_pools"] or 0)
            res[r["mint"]] = r
    return res
