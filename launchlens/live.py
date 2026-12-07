"""Live token check: pull pool, token info and OHLCV from CoinGecko and build the facts the score uses."""
import time

from .api import CoinGecko, fnum
from .baseline import iso_to_ts, median, pct

QUOTES = {"So11111111111111111111111111111111111111112",  # wSOL
          "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",  # USDC
          "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB"}  # USDT


def _bool_auth(v):
    if v is None:
        return None
    v = str(v).lower()
    if v in ("no", "false", "0", "none", "disabled"):
        return False
    if v in ("yes", "true", "1", "enabled"):
        return True
    return None


def pick_pool(pools_body, mint):
    best = None
    for d in (pools_body or {}).get("data", []):
        a = d["attributes"]
        base = ((d.get("relationships") or {}).get("base_token") or {}).get("data", {}).get("id", "")
        liq = fnum(a.get("reserve_in_usd")) or 0
        dex = ((d.get("relationships") or {}).get("dex") or {}).get("data", {}).get("id", "")
        cand = (liq, d, base.endswith(mint), dex)
        if best is None or cand[0] > best[0]:
            best = cand
    return best


def check(cg: CoinGecko, mint, pool_hint=None, dataset_row=None):
    now = time.time()
    pools = cg.token_pools(mint)
    picked = pick_pool(pools, mint)
    if picked is None and pool_hint:
        body = cg.pool(pool_hint)
        if body and body.get("data"):
            d = body["data"]
            picked = (fnum(d["attributes"].get("reserve_in_usd")) or 0, d, True,
                      ((d.get("relationships") or {}).get("dex") or {}).get("data", {}).get("id", ""))
    if picked is None:
        return None
    _, pd, is_base, dex = picked
    pa = pd["attributes"]
    pool_addr = pa["address"]
    created = iso_to_ts(pa.get("pool_created_at"))
    age_h = (now - created) / 3600 if created else None

    info = cg.token_info(mint)
    ia = (info or {}).get("data", {}).get("attributes", {}) if info else {}
    holders = ia.get("holders") or {}
    dist = holders.get("distribution_percentage") or {}

    # OHLCV: hourly for the long view, minute for young pools. Only periods with trades are returned.
    hourly = cg.ohlcv(pool_addr, "hour", 1, 1000)
    hl = sorted(((hourly or {}).get("data", {}).get("attributes", {}).get("ohlcv_list") or []), key=lambda c: c[0])
    minute = []
    if age_h is not None and age_h < 16:
        mb = cg.ohlcv(pool_addr, "minute", 1, 1000)
        minute = sorted(((mb or {}).get("data", {}).get("attributes", {}).get("ohlcv_list") or []), key=lambda c: c[0])
    candles = minute if minute else hl
    price_now = fnum(pa.get("base_token_price_usd") if is_base else pa.get("quote_token_price_usd"))
    first = None
    if dataset_row and dataset_row.get("usd_price_at_seen"):
        first = dataset_row["usd_price_at_seen"]
        first_src = "dataset: first price after graduation"
    elif candles and created and candles[0][0] - created < 2 * 3600:
        first = candles[0][1]
        first_src = "CoinGecko OHLCV: first candle open"
    else:
        first_src = "unavailable (history longer than the OHLCV window)"
    peak = max((c[2] for c in candles), default=None)
    last_trade = candles[-1][0] if candles else None
    tx = pa.get("transactions") or {}
    vol = pa.get("volume_usd") or {}
    pc = pa.get("price_change_percentage") or {}

    facts = {
        "age_h": age_h,
        "ret_since_first": (price_now / first - 1) if (price_now and first) else None,
        "max_ret": (peak / first - 1) if (peak and first) else None,
        "liq_usd": fnum(pa.get("reserve_in_usd")),
        "fdv_usd": fnum(pa.get("fdv_usd")),
        "mcap_usd": fnum(pa.get("market_cap_usd")),
        "traders_m5": fnum((tx.get("m5") or {}).get("unique_traders")),
        "buys_h1": (tx.get("h1") or {}).get("buys"),
        "sells_h1": (tx.get("h1") or {}).get("sells"),
        "traders_h24": (tx.get("h24") or {}).get("unique_traders"),
        "vol_h1": fnum(vol.get("h1")),
        "vol_h24": fnum(vol.get("h24")),
        "chg_h1": fnum(pc.get("h1")),
        "chg_h24": fnum(pc.get("h24")),
        "last_trade_age_h": (now - last_trade) / 3600 if last_trade else None,
        "active_hours_24h": sum(1 for c in hl if c[0] >= now - 86400 and c[5] > 0),
        "mint_authority": _bool_auth(ia.get("mint_authority")),
        "freeze_authority": _bool_auth(ia.get("freeze_authority")),
        "holders": holders.get("count"),
        "top10_pct": fnum(dist.get("top_10")),
        "gt_score": fnum(ia.get("gt_score")),
        "dev_holding_pct": fnum(ia.get("developer_holding_percentage")),
        "is_honeypot": ia.get("is_honeypot"),
    }
    return {
        "mint": mint, "symbol": ia.get("symbol") or pa.get("name", "?").split(" / ")[0],
        "name": ia.get("name") or "", "pool": pool_addr, "pool_name": pa.get("name"), "dex": dex,
        "pool_created_at": pa.get("pool_created_at"), "categories": ia.get("categories") or [],
        "launchpad": ia.get("launchpad_details") or {}, "price_usd": price_now,
        "first_price": first, "first_price_source": first_src, "facts": facts,
        "candles": [[c[0], c[4]] for c in candles][-600:], "candle_tf": "minute" if minute else "hour",
        "fetched_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)),
        "in_dataset": bool(dataset_row),
    }


def discover(cg: CoinGecko, n_new=8, n_active=6):
    """Pick graduated pump.fun tokens (PumpSwap pools): the newest plus the most traded today."""
    picks, seen = [], set()

    def take(body, k, label):
        got = 0
        for d in (body or {}).get("data", []):
            if got >= k:
                break
            base = d["relationships"]["base_token"]["data"]["id"].split("_", 1)[1]
            if base in seen or base in QUOTES:
                continue
            seen.add(base)
            picks.append((base, d["attributes"]["address"], label))
            got += 1

    # The public API rejects sort=pool_created_at_desc on dex pools, so take the newest Solana
    # pools and keep the PumpSwap ones (pump.fun graduations).
    for page in (1, 2, 3):
        body = cg.new_pools(page) or {}
        body = {"data": [d for d in body.get("data", [])
                         if d.get("relationships", {}).get("dex", {}).get("data", {}).get("id") == "pumpswap"]}
        take(body, n_new - sum(1 for p in picks if p[2] == "newest graduation"), "newest graduation")
        if sum(1 for p in picks if p[2] == "newest graduation") >= n_new:
            break
    take(cg.dex_pools("pumpswap", "h24_volume_usd_desc"), n_active, "most traded (24 h)")
    return picks


def trending(cg: CoinGecko, n=8):
    """Tokens behind the pools trending on Solana right now (GET /networks/solana/trending_pools).
    Quote assets (SOL, USDC, USDT) are skipped; each token appears once."""
    picks, seen = [], set()
    for d in (cg.trending_pools() or {}).get("data", []):
        if len(picks) >= n:
            break
        rel = d.get("relationships") or {}
        base = ((rel.get("base_token") or {}).get("data") or {}).get("id", "").split("_", 1)[-1]
        if not base or base in seen or base in QUOTES:
            continue
        seen.add(base)
        picks.append((base, d["attributes"]["address"], "trending today"))
    return picks


def profile(toks):
    """Summary of a group of live-checked tokens (dicts from `check` with score/band added)."""
    if not toks:
        return None
    f = [t["facts"] for t in toks]
    ages = [x["age_h"] for x in f if x["age_h"] is not None]
    auth = [x for x in f if x["mint_authority"] is not None or x["freeze_authority"] is not None]
    bands = {}
    for t in toks:
        bands[t["band"]] = bands.get(t["band"], 0) + 1
    return {"n": len(toks),
            "median_age_h": median(ages),
            "young_24h_pct": pct(sum(1 for a in ages if a < 24), len(ages)),
            "young_7d_pct": pct(sum(1 for a in ages if a < 24 * 7), len(ages)),
            "pumpswap_pct": pct(sum(1 for t in toks if t["dex"] == "pumpswap"), len(toks)),
            "median_liq": median([x["liq_usd"] for x in f]),
            "median_vol24": median([x["vol_h24"] for x in f]),
            "auth_on_pct": pct(sum(1 for x in auth if x["mint_authority"] or x["freeze_authority"]), len(auth)),
            "median_score": median([t["score"] for t in toks]),
            "bands": bands}
