"""Base rates from the graduation dataset, plus the CoinGecko 'where are they now' cohort.

Everything here is plain statistics on the standard library: shares, medians, quintile
lookups and a rank-based AUC. No model is trained; every number can be traced to rows.
"""
import calendar
import math
import time

OUTCOMES = ["dead (<=-90%)", "heavy loss (-90..-50%)", "loss (-50..0%)", "gain (0..+100%)", "2x+ (>=+100%)"]
OUTCOME_SHORT = ["Down 90%+", "Down 50–90%", "Down 0–50%", "Up 0–100%", "Up 2x+"]


def bucket(ret):
    if ret is None:
        return None
    if ret <= -0.9:
        return 0
    if ret <= -0.5:
        return 1
    if ret < 0:
        return 2
    if ret < 1:
        return 3
    return 4


def median(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def quantile(sorted_xs, q):
    if not sorted_xs:
        return None
    pos = (len(sorted_xs) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def pct(n, d):
    return None if not d else round(100.0 * n / d, 1)


def wilson(k, n, z=1.96):
    """Wilson score interval for a proportion, in percent (lo, hi). (None, None) when n = 0."""
    if not n:
        return None, None
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return round(100 * max(0.0, mid - half), 1), round(100 * min(1.0, mid + half), 1)


def auc(pairs):
    """Rank AUC of score vs binary label: P(score of a positive > score of a negative)."""
    pairs = [(s, y) for s, y in pairs if s is not None and y is not None]
    pos = sum(1 for _, y in pairs if y)
    neg = len(pairs) - pos
    if not pos or not neg:
        return None
    pairs.sort(key=lambda p: p[0])
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        rank_sum += avg_rank * sum(1 for k in range(i, j) if pairs[k][1])
        i = j
    return round((rank_sum - pos * (pos + 1) / 2.0) / (pos * neg), 3)


def iso_to_ts(s):
    if not s:
        return None
    s = s.replace("Z", "").split(".")[0]
    return calendar.timegm(time.strptime(s, "%Y-%m-%dT%H:%M:%S"))


# ---------------------------------------------------------------- horizons
def horizon_table(rows, cohort=None):
    """Outcome mix at 5m / 15m / 1h / 24h (dataset) and 'now' (CoinGecko cohort)."""
    out = []
    for key, label in (("ret_5m", "5 min"), ("ret_15m", "15 min"), ("ret_1h", "1 hour"), ("ret_24h", "24 hours")):
        rets = [r[key] for r in rows if r[key] is not None]
        counts = [0] * 5
        for x in rets:
            counts[bucket(x)] += 1
        out.append({"label": label, "n": len(rets), "counts": counts, "median": median(rets),
                    "source": "dataset (Jupiter/GeckoTerminal)"})
    if cohort:
        rets = [c["ret_now"] for c in cohort if c["ret_now"] is not None]
        counts = [0] * 5
        for x in rets:
            counts[bucket(x)] += 1
        unpriced = sum(1 for c in cohort if c["found"] and c["ret_now"] is None)
        # A token with no quoted price on CoinGecko has had no trades for a long time: count it as dead.
        counts[0] += unpriced
        ages = [c["age_days"] for c in cohort]
        out.append({"label": f"Today ({min(ages):.0f}–{max(ages):.0f} days)", "n": len(rets) + unpriced,
                    "counts": counts, "median": median(rets + [-1.0] * unpriced),
                    "source": "CoinGecko on-chain API, " + cohort[0]["fetched_utc"][:10]})
    return out


# ---------------------------------------------------------------- quintiles
FEATURES = [
    ("liq", "Liquidity at graduation (USD)"),
    ("mcap", "Market cap at graduation (USD)"),
    ("holders", "Holder count"),
    ("traders5m", "Unique traders, first 5 min"),
    ("top_holders", "Top-holder share (%)"),
    ("time_to_grad_s", "Minutes from mint to graduation"),
    ("chg5m", "Price change, first 5 min (%)"),
    ("organic", "Jupiter organic score"),
]


def quintiles(rows, feature, outcome="survived_1h"):
    vals = sorted(r[feature] for r in rows if r[feature] is not None and r.get(outcome) is not None)
    if len(vals) < 50:
        return None
    edges = [quantile(vals, q) for q in (0.2, 0.4, 0.6, 0.8)]
    bins = [[0, 0] for _ in range(5)]
    for r in rows:
        x, y = r[feature], r.get(outcome)
        if x is None or y is None:
            continue
        b = sum(1 for e in edges if x > e)
        bins[b][0] += 1
        bins[b][1] += 1 if y else 0
    return {"feature": feature, "edges": edges,
            "bins": [{"n": n, "rate": pct(k, n)} for n, k in bins]}


def lookup(qt, x):
    if qt is None or x is None:
        return None
    b = sum(1 for e in qt["edges"] if x > e)
    return {"bin": b, **qt["bins"][b]}


# ---------------------------------------------------------------- cohort join
def join_cohort(rows, snapshot):
    """Attach today's CoinGecko snapshot to each dataset row."""
    if not snapshot:
        return []
    out = []
    for r in rows:
        s = snapshot.get(r["mint"])
        if not s or not s["found"]:  # not fetched (API error) or unknown to CoinGecko
            continue
        ft = iso_to_ts(s["fetched_utc"])
        p0 = r["usd_price_at_seen"]
        ret_now = (s["price_usd"] / p0 - 1) if (s["price_usd"] and p0) else None
        vol = s["vol24h_usd"] or 0.0
        if ret_now is None:
            status = "no quoted price"
        elif ret_now <= -0.9:
            status = "down 90%+"
        elif ret_now <= -0.5:
            status = "down 50–90%"
        else:
            status = "above -50%"
        out.append({**r, "found": s["found"], "fetched_utc": s["fetched_utc"],
                    "age_days": (ft - r["grad_ts"]) / 86400.0 if (ft and r["grad_ts"]) else None,
                    "price_now": s["price_usd"], "coingecko_coin_id": s.get("coingecko_coin_id", ""), "reserve_now": s["reserve_usd"], "vol24h_now": vol,
                    "ret_now": ret_now, "status_now": status,
                    "alive_now": 1 if (ret_now is not None and ret_now > -0.5) else 0,
                    "traded_now": 1 if vol >= 100 else 0})
    return out


def cohort_by_week(cohort):
    weeks = {}
    for c in cohort:
        wk = time.strftime("%Y-%m-%d", time.gmtime(c["grad_ts"] - ((c["grad_ts"] // 86400 + 3) % 7) * 86400))
        w = weeks.setdefault(wk, {"week": wk, "n": 0, "alive": 0, "traded": 0, "x2": 0, "ages": []})
        w["n"] += 1
        w["alive"] += c["alive_now"]
        w["traded"] += c["traded_now"]
        w["x2"] += 1 if (c["ret_now"] is not None and c["ret_now"] >= 1) else 0
        w["ages"].append(c["age_days"])
    res = []
    for wk in sorted(weeks):
        w = weeks[wk]
        res.append({"week": wk, "n": w["n"], "alive_pct": pct(w["alive"], w["n"]),
                    "traded_pct": pct(w["traded"], w["n"]), "x2_pct": pct(w["x2"], w["n"]),
                    "age_days": round(median(w["ages"]), 1)})
    return res


def predictors_now(cohort):
    """Which graduation-time signals still matter weeks later? AUC vs alive_now."""
    res = []
    for f, label in FEATURES:
        a = auc([(c[f], c["alive_now"]) for c in cohort])
        a1 = auc([(c[f], c["survived_1h"]) for c in cohort])
        qt = quintiles(cohort, f, "alive_now")
        res.append({"feature": f, "label": label, "auc_now": a, "auc_1h": a1,
                    "q_rates": [b["rate"] for b in qt["bins"]] if qt else None,
                    "strength": abs((a or 0.5) - 0.5)})
    res.sort(key=lambda d: -d["strength"])
    return res


def conditional_from_1h(rows, cohort_by_mint):
    """Given the 1-hour outcome bucket, where did tokens stand at 24 h and today?"""
    res = []
    for b in range(5):
        sub = [r for r in rows if bucket(r["ret_1h"]) == b]
        s24 = [r for r in sub if r["ret_24h"] is not None]
        now = [cohort_by_mint[r["mint"]] for r in sub if r["mint"] in cohort_by_mint]
        res.append({"bucket": OUTCOME_SHORT[b], "n": len(sub),
                    "n24": len(s24), "alive24_pct": pct(sum(1 for r in s24 if r["ret_24h"] > -0.5), len(s24)),
                    "n_now": len(now), "alive_now_pct": pct(sum(c["alive_now"] for c in now), len(now)),
                    "x2_now_pct": pct(sum(1 for c in now if (c["ret_now"] or -1) >= 1), len(now))})
    return res


def headline(rows, cohort):
    s1 = [r["survived_1h"] for r in rows if r["survived_1h"] is not None]
    h = {"n_tokens": len(rows), "first_utc": min(r["grad_time_utc"] for r in rows),
         "last_utc": max(r["grad_time_utc"] for r in rows),
         "survived_1h_pct": pct(sum(s1), len(s1)), "n_1h": len(s1),
         "peak2x_1h_pct": pct(sum(1 for r in rows if (r["max_ret_1h"] or -1) >= 1),
                              sum(1 for r in rows if r["max_ret_1h"] is not None))}
    if cohort:
        n = len(cohort)
        h.update({"n_cohort": n, "alive_now_pct": pct(sum(c["alive_now"] for c in cohort), n),
                  "traded_now_pct": pct(sum(c["traded_now"] for c in cohort), n),
                  "unpriced_pct": pct(sum(1 for c in cohort if c["ret_now"] is None), n),
                  "x2_now_pct": pct(sum(1 for c in cohort if (c["ret_now"] or -1) >= 1), n),
                  "median_ret_now": median([c["ret_now"] if c["ret_now"] is not None else -1.0 for c in cohort]),
                  "snapshot_utc": max(c["fetched_utc"] for c in cohort),
                  "median_age_days": median([c["age_days"] for c in cohort]),
                  "graduated_with_cg_id": sum(1 for c in cohort if c.get("coingecko_coin_id"))})
    return h


def dataset_profile(rows):
    """Profile of the graduation dataset at detection, to compare with tokens trending today."""
    auth = [r for r in rows if r["mint_off"] is not None or r["freeze_off"] is not None]
    return {"n": len(rows), "median_liq": median([r["liq"] for r in rows]),
            "pumpfun_pct": pct(sum(1 for r in rows if r["launchpad"] == "pump.fun"), len(rows)),
            "auth_on_pct": pct(sum(1 for r in auth if r["mint_off"] == 0 or r["freeze_off"] == 0), len(auth))}


def base_rate_at_age(rows, cohort, age_h):
    """Share of graduations above -50% at roughly this age: (pct, n, how) or None.
    < 1 h -> 1 h outcome; < 24 h -> 24 h outcome (sample); otherwise CoinGecko snapshot of
    cohort tokens whose age was within 0.67x-1.5x of this one."""
    if age_h is None:
        return None
    if age_h < 1:
        s = [r["survived_1h"] for r in rows if r["survived_1h"] is not None]
        return pct(sum(s), len(s)), len(s), "at 1 h"
    if age_h < 24:
        s = [r["ret_24h"] > -0.5 for r in rows if r["ret_24h"] is not None]
        return pct(sum(s), len(s)), len(s), "at 24 h"
    d = age_h / 24
    sub = [c for c in cohort if c["age_days"] is not None and d / 1.5 <= c["age_days"] <= d * 1.5]
    if len(sub) < 30:
        return None
    return pct(sum(c["alive_now"] for c in sub), len(sub)), len(sub), f"at {d / 1.5:.0f}–{d * 1.5:.0f} days"
