"""Transparent risk-context score (0-100). NOT financial advice.

The score is a sum of named rules. Each rule has fixed points, a plain-language trigger,
and the evidence the graduation dataset gives for it (computed, not typed in). A higher
score means "tokens in this situation have usually lost most of their value".
The same rules are back-tested on the dataset (see `backtest`) so their usefulness is
measured, not asserted.
"""
from .baseline import lookup, pct, quintiles

BANDS = [(75, "Extreme"), (55, "High"), (30, "Elevated"), (0, "Lower")]


def band(score):
    for lo, name in BANDS:
        if score >= lo:
            return name
    return "Lower"


class Evidence:
    """Pre-computed dataset statistics that rules quote."""

    def __init__(self, rows, cohort=None):
        self.rows = rows
        s1 = [r["survived_1h"] for r in rows if r["survived_1h"] is not None]
        self.surv1h = pct(sum(s1), len(s1))
        self.n1h = len(s1)
        s24 = [r for r in rows if r["ret_24h"] is not None]
        self.n24 = len(s24)
        self.surv24 = pct(sum(1 for r in s24 if r["ret_24h"] > -0.5), len(s24))
        self.q_liq = quintiles(rows, "liq")
        self.q_traders = quintiles(rows, "traders5m")
        self.liq_p20 = self.q_liq["edges"][0]
        self.traders_p80 = self.q_traders["edges"][3]

        def cond(pred, horizon="ret_24h"):
            sub = [r for r in rows if r["ret_1h"] is not None and r[horizon] is not None and pred(r["ret_1h"])]
            return len(sub), pct(sum(1 for r in sub if r[horizon] <= -0.9), len(sub)), \
                pct(sum(1 for r in sub if r[horizon] > -0.5), len(sub))
        self.after_dead1h = cond(lambda x: x <= -0.9)
        self.after_heavy1h = cond(lambda x: -0.9 < x <= -0.5)
        self.cohort = cohort or []
        if self.cohort:
            def now_given(pred):
                sub = [c for c in self.cohort if c["ret_1h"] is not None and pred(c["ret_1h"])]
                return len(sub), pct(sum(c["alive_now"] for c in sub), len(sub))
            self.now_after_dead1h = now_given(lambda x: x <= -0.9)
            self.now_after_heavy1h = now_given(lambda x: -0.9 < x <= -0.5)
            self.alive_now = pct(sum(c["alive_now"] for c in self.cohort), len(self.cohort))
            self.mint_auth = self._auth_rate()

    def _auth_rate(self):
        on = [c for c in self.cohort if c["mint_off"] == 0 or c["freeze_off"] == 0]
        return len(on), pct(sum(c["alive_now"] for c in on), len(on))


def rules(f, ev: Evidence):
    """f: facts dict (any value may be None = unknown). Returns list of rule results."""
    out = []

    def add(rid, label, pts, hit, evidence, kind="dataset"):
        out.append({"id": rid, "label": label, "max": pts, "points": pts if hit else 0,
                    "hit": bool(hit), "known": hit is not None, "evidence": evidence, "kind": kind})

    age = f.get("age_h")
    # R1 lifecycle stage
    if age is None:
        add("stage", "Lifecycle stage unknown", 0, None, "Pool creation time not available.")
    else:
        pts = 25 if age < 1 else (15 if age < 24 else (8 if age < 24 * 7 else 0))
        add("stage", f"Pool age {fmt_age(age)}", pts, pts > 0,
            f"Only {ev.surv1h}% of {ev.n1h:,} graduated tokens stayed above -50% after 1 h, and "
            f"{ev.surv24}% after 24 h (n={ev.n24}). Risk is concentrated in the first hours; "
            f"points decay with age (25 / 15 / 8 / 0).")
        out[-1]["points"] = pts
        out[-1]["max"] = 25

    # R2 drawdown from the first traded price
    r = f.get("ret_since_first")
    if r is None:
        add("drawdown", "Drawdown from first traded price", 25, None, "No OHLCV history for this pool.")
    else:
        n, dead, alive = ev.after_dead1h if r <= -0.9 else ev.after_heavy1h
        extra = ""
        if ev.cohort:
            nn, an = ev.now_after_dead1h if r <= -0.9 else ev.now_after_heavy1h
            extra = f" Re-measured with CoinGecko weeks later: {an}% of {nn:,} were above -50%."
        pts = 25 if r <= -0.9 else (15 if r <= -0.5 else 0)
        add("drawdown", f"Price {r * 100:+.0f}% vs first traded price", 25, pts > 0,
            f"Tokens that were {'down 90%+' if r <= -0.9 else 'down 50–90%'} at 1 h: {dead}% were down 90%+ "
            f"at 24 h, {alive}% above -50% (n={n}).{extra}")
        out[-1]["points"] = pts

    # R3 thin liquidity
    liq = f.get("liq_usd")
    if liq is None:
        add("liquidity", "Pool liquidity", 15, None, "Liquidity not reported.")
    else:
        lk = lookup(ev.q_liq, liq)
        add("liquidity", f"Liquidity ${liq:,.0f}", 15, liq < ev.liq_p20,
            f"Bottom fifth of graduations (< ${ev.liq_p20:,.0f}) survived the first hour {ev.q_liq['bins'][0]['rate']}% "
            f"of the time vs {ev.surv1h}% overall. This token's bucket: {lk['rate']}% (n={lk['n']}).")

    # R4 launch hype (only meaningful in the first ~30 minutes)
    tr = f.get("traders_m5")
    if age is None or age > 0.5 or tr is None:
        add("hype", "Launch hype (unique traders, 5 min)", 10, None,
            "Only scored in the first 30 minutes after graduation.")
    else:
        lk = lookup(ev.q_traders, tr)
        add("hype", f"{tr:.0f} unique traders in 5 min", 10, tr >= ev.traders_p80,
            f"More early traders predicted a worse first hour: top fifth (>= {ev.traders_p80:.0f} traders) "
            f"survived {ev.q_traders['bins'][4]['rate']}% vs bottom fifth {ev.q_traders['bins'][0]['rate']}%. "
            f"This token's bucket: {lk['rate']}% (n={lk['n']}).")

    # R5 inactivity
    last = f.get("last_trade_age_h")
    vol = f.get("vol_h24")
    if last is None and vol is None:
        add("inactive", "Trading activity", 15, None, "No trade history.")
    else:
        hit = (last is not None and last >= 6) or (vol is not None and vol < 1000)
        desc = []
        if last is not None:
            desc.append(f"last trade {fmt_age(last)} ago")
        if vol is not None:
            desc.append(f"24 h volume ${vol:,.0f}")
        add("inactive", "Activity: " + ", ".join(desc), 15, hit,
            "A token with no trade for 6 h+ or under $1k daily volume is effectively illiquid. "
            + (f"Across {len(ev.cohort):,} re-measured graduations, only {ev.alive_now}% are above -50% today."
               if ev.cohort else ""), kind="rule")

    # R6 sell pressure
    b, s = f.get("buys_h1"), f.get("sells_h1")
    if not b and not s:
        add("sells", "Buy/sell balance (1 h)", 5, None, "No trades in the last hour.")
    else:
        add("sells", f"1 h trades: {b or 0} buys / {s or 0} sells", 5, (s or 0) > 1.5 * (b or 0),
            "More than 1.5 sells per buy in the last hour.", kind="rule")

    # R7 token authorities
    ma, fa = f.get("mint_authority"), f.get("freeze_authority")
    if ma is None and fa is None:
        add("authority", "Mint / freeze authority", 10, None, "Not reported.", kind="safety")
    else:
        hit = (ma is True) or (fa is True)
        ev_txt = "An enabled mint or freeze authority lets one wallet inflate supply or freeze holders."
        if ev.cohort:
            n, a = ev.mint_auth
            ev_txt += f" In the dataset {n} tokens had one enabled at graduation; {a}% are above -50% today."
        add("authority", f"Mint authority {yesno(ma)}, freeze authority {yesno(fa)}", 10, hit, ev_txt, kind="safety")
    return out


def score(f, ev):
    rs = rules(f, ev)
    total = min(100, sum(r["points"] for r in rs))
    known = sum(r["max"] for r in rs if r["known"])
    return {"score": total, "band": band(total), "rules": rs, "coverage": known}


def backtest(ev: Evidence):
    """Apply the computable rules to dataset tokens at two checkpoints and report realised outcomes."""
    res = {"at_graduation": {}, "at_1h": {}}
    by_mint = {c["mint"]: c for c in ev.cohort}
    for r in ev.rows:
        if r["survived_1h"] is None:
            continue
        f = {"age_h": 0.0, "liq_usd": r["liq"], "traders_m5": r["traders5m"],
             "mint_authority": r["mint_off"] == 0 if r["mint_off"] is not None else None,
             "freeze_authority": r["freeze_off"] == 0 if r["freeze_off"] is not None else None}
        b = band(score(f, ev)["score"])
        d = res["at_graduation"].setdefault(b, [0, 0, 0, 0])
        d[0] += 1
        d[1] += r["survived_1h"]
        c = by_mint.get(r["mint"])
        if c:
            d[2] += 1
            d[3] += c["alive_now"]
        if r["ret_1h"] is None:
            continue
        f1 = {"age_h": 1.0, "ret_since_first": r["ret_1h"], "liq_usd": r["liq_1h"]}
        b1 = band(score(f1, ev)["score"])
        d = res["at_1h"].setdefault(b1, [0, 0, 0, 0, 0, 0])
        if r["ret_24h"] is not None:
            d[0] += 1
            d[1] += 1 if r["ret_24h"] > -0.5 else 0
        if c:
            d[2] += 1
            d[3] += c["alive_now"]
    out = {}
    for k, v in res.items():
        out[k] = []
        for name in ["Lower", "Elevated", "High", "Extreme"]:
            if name not in v:
                continue
            d = v[name]
            if k == "at_graduation":
                out[k].append({"band": name, "n": d[0], "surv1h_pct": pct(d[1], d[0]),
                               "n_now": d[2], "alive_now_pct": pct(d[3], d[2])})
            else:
                out[k].append({"band": name, "n24": d[0], "surv24_pct": pct(d[1], d[0]),
                               "n_now": d[2], "alive_now_pct": pct(d[3], d[2])})
    return out


def fmt_age(h):
    if h is None:
        return "?"
    if h < 1:
        return f"{h * 60:.0f} min"
    if h < 48:
        return f"{h:.1f} h"
    return f"{h / 24:.1f} days"


def yesno(v):
    return "unknown" if v is None else ("ENABLED" if v else "off")
