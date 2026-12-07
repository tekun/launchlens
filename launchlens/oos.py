"""Chronological out-of-sample validation of the risk-context score, free of look-ahead.

Split by graduation time:
  calibration  Oct 16 - Nov 15 2026  the data-derived rule thresholds (liquidity bottom fifth,
                                     early-trader top fifth) and every evidence figure are fitted here
  test         Nov 16 - Nov 30 2026  never seen while fitting; scored with the calibration thresholds

At each decision point a token is scored with only what was knowable at that moment:
  at graduation  pool age 0, liquidity at detection, unique traders (5 min), mint/freeze authority
  at 1 hour      pool age 1 h, return since the first price at 1 h, liquidity at 1 h, mint/freeze authority
The outcomes (1 h, 24 h, CoinGecko snapshot) all lie after the decision point.

Point values, the -50% / -90% drawdown cut-offs and the band boundaries were fixed on Dec 2 before
this split existed and are not re-tuned here. They were chosen while looking at the full dataset,
so the test window is not perfectly "unseen" for those design choices; only the fitted thresholds are.
"""
from .baseline import auc, pct, wilson
from .score import Evidence, band, score

SPLIT_UTC = "2026-11-16"
BAND_ORDER = ["Lower", "Elevated", "High", "Extreme"]


def _auth(v):
    return None if v is None else v == 0


def features_at_graduation(r):
    return {"age_h": 0.0, "liq_usd": r["liq"], "traders_m5": r["traders5m"],
            "mint_authority": _auth(r["mint_off"]), "freeze_authority": _auth(r["freeze_off"])}


def features_at_1h(r):
    return {"age_h": 1.0, "ret_since_first": r["ret_1h"], "liq_usd": r["liq_1h"],
            "mint_authority": _auth(r["mint_off"]), "freeze_authority": _auth(r["freeze_off"])}


def outcomes(r, c):
    """Outcome flags (1 = above -50%), None when unknown."""
    return {"1h": None if r["survived_1h"] is None else int(r["survived_1h"]),
            "24h": None if r["ret_24h"] is None else int(r["ret_24h"] > -0.5),
            "now": None if c is None else c["alive_now"]}


CHECKPOINTS = (("at_graduation", features_at_graduation, ("1h", "24h", "now")),
               ("at_1h", features_at_1h, ("24h", "now")))


def evaluate(rows, ev, cohort_by_mint):
    """Score `rows` with the thresholds in `ev`; survival per band, with Wilson 95% intervals."""
    res = {}
    for cp, feat, outs in CHECKPOINTS:
        if cp == "at_1h":
            pool = [r for r in rows if r["ret_1h"] is not None]
        else:
            pool = list(rows)
        cells = {}  # band -> outcome -> [n, k]
        pairs = {o: [] for o in outs}
        base = {o: [0, 0] for o in outs}
        for r in pool:
            s = score(feat(r), ev)["score"]
            b = band(s)
            y = outcomes(r, cohort_by_mint.get(r["mint"]))
            for o in outs:
                if y[o] is None:
                    continue
                cell = cells.setdefault(b, {}).setdefault(o, [0, 0])
                cell[0] += 1
                cell[1] += y[o]
                base[o][0] += 1
                base[o][1] += y[o]
                pairs[o].append((-s, y[o]))  # higher score should mean lower survival
        bands = []
        for name in BAND_ORDER:
            if name not in cells:
                continue
            d = {"band": name}
            for o in outs:
                n, k = cells[name].get(o, [0, 0])
                lo, hi = wilson(k, n)
                d[o] = {"n": n, "k": k, "pct": pct(k, n), "lo": lo, "hi": hi}
            bands.append(d)
        res[cp] = {"n": len(pool), "bands": bands,
                   "base": {o: {"n": base[o][0], "pct": pct(base[o][1], base[o][0]),
                                "lo": wilson(base[o][1], base[o][0])[0], "hi": wilson(base[o][1], base[o][0])[1]}
                            for o in outs},
                   "auc": {o: auc(pairs[o]) for o in outs}}
    return res


def validate(rows, cohort, split=SPLIT_UTC):
    # grad_time_utc (ISO, to the second) rather than grad_ts, which the CSV stores with 6 significant digits
    cal = [r for r in rows if r["grad_time_utc"] and r["grad_time_utc"][:10] < split]
    test = [r for r in rows if r["grad_time_utc"] and r["grad_time_utc"][:10] >= split]
    by_mint = {c["mint"]: c for c in cohort}
    cal_set = {r["mint"] for r in cal}
    ev = Evidence(cal, [c for c in cohort if c["mint"] in cal_set])
    full_ev = Evidence(rows, cohort)
    return {
        "split_utc": split,
        "calibration": {"from": min(r["grad_time_utc"] for r in cal)[:10], "to": max(r["grad_time_utc"] for r in cal)[:10],
                        "n": len(cal), **evaluate(cal, ev, by_mint)},
        "test": {"from": min(r["grad_time_utc"] for r in test)[:10], "to": max(r["grad_time_utc"] for r in test)[:10],
                 "n": len(test), **evaluate(test, ev, by_mint)},
        "thresholds": {"calibration": {"liq_p20": round(ev.liq_p20), "traders_p80": round(ev.traders_p80)},
                       "full_dataset": {"liq_p20": round(full_ev.liq_p20), "traders_p80": round(full_ev.traders_p80)}},
        "outcome_labels": {"1h": "above -50% at 1 h", "24h": "above -50% at 24 h (random hourly-candle sample)",
                           "now": "above -50% at the CoinGecko snapshot"},
    }
