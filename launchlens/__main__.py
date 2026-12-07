"""LaunchLens command line.

  python -m launchlens cohort            re-measure all dataset tokens with CoinGecko (~181 calls)
  python -m launchlens check <mint> ...  print the risk context for one or more mints
  python -m launchlens build             discover live + trending tokens, score them, write docs/
      --mint <mint>   add a specific token (repeatable)    --new N / --active N / --trending N   sizes
      --offline       reuse cached API responses only for the watchlist saved in docs/data/watchlist.json
"""
import argparse
import json
import os
import sys
import time

from . import render
from .api import CoinGecko
from .baseline import (base_rate_at_age, conditional_from_1h, cohort_by_week, dataset_profile, headline,
                       horizon_table, join_cohort, predictors_now)
from .cohort import fetch_cohort, load_snapshot
from .dataset import HERE, load
from .live import check, discover, profile, trending
from .oos import validate
from .score import Evidence, fmt_age, score

DOCS = os.path.join(HERE, "docs")


def context(cg_needed=True):
    rows = load()
    snap = load_snapshot()
    cohort = join_cohort(rows, snap)
    ev = Evidence(rows, cohort)
    return rows, cohort, ev


def cmd_check(args):
    cg = CoinGecko(cache_path=os.path.join(HERE, "cache", "launchlens.db"))
    rows, cohort, ev = context()
    by_mint = {r["mint"]: r for r in rows}
    for m in args.mints:
        tok = check(cg, m, dataset_row=by_mint.get(m))
        if not tok:
            print(f"{m}: no Solana pool found on CoinGecko")
            continue
        sc = score(tok["facts"], ev)
        f = tok["facts"]
        print(f"\n{tok['symbol']}  {m}\n  score {sc['score']}/100 ({sc['band']})  age {fmt_age(f['age_h'])}  "
              f"vs first price {f['ret_since_first'] and round(f['ret_since_first'] * 100)}%  liq ${f['liq_usd'] or 0:,.0f}")
        for r in sc["rules"]:
            print(f"   [{r['points'] if r['known'] else '-':>2}/{r['max']}] {r['label']}")
        br = base_rate_at_age(rows, cohort, f["age_h"])
        if br:
            print(f"  base rate: {br[0]}% of graduations were above -50% {br[2]} (n={br[1]:,})")
    print("\nData provided by CoinGecko. Not financial advice.")


def cmd_build(args):
    cg = CoinGecko(cache_path=os.path.join(HERE, "cache", "launchlens.db"))
    rows, cohort, ev = context()
    by_mint = {r["mint"]: r for r in rows}
    wl_path = os.path.join(DOCS, "data", "watchlist.json")
    if args.offline and os.path.exists(wl_path):
        saved = json.load(open(wl_path, encoding="utf-8"))
        picks = [tuple(x) for x in saved["picks"]]
        trend_picks = [tuple(x) for x in saved.get("trending", [])]
        cg.offline = True
    else:
        picks = discover(cg, args.new, args.active)
        trend_picks = trending(cg, args.trending)
    picks += [(m, None, "requested") for m in (args.mint or [])]
    # also a few dataset tokens, to show how the cohort looks through the live lens
    for r in [r for r in rows if r.get("in_24h_sample") == 1][: args.dataset]:
        picks.append((r["mint"], r["pool"], "from the dataset"))
    horizon = horizon_table(rows, cohort)
    done = {}

    def run(mint, pool, label):
        if mint in done:  # already checked in this build (e.g. a new graduation that is also trending)
            return dict(done[mint], label=label)
        print(f"check {mint} ({label})")
        tok = check(cg, mint, pool_hint=pool, dataset_row=by_mint.get(mint))
        if not tok:
            return None
        sc = score(tok["facts"], ev)
        tok.update({"label": label, "score": sc["score"], "band": sc["band"],
                    "base_rate": base_rate_at_age(rows, cohort, tok["facts"]["age_h"])})
        render.write(os.path.join(DOCS, "tokens", mint + ".html"), render.token_page(tok, sc, horizon))
        done[mint] = tok
        return tok

    watch = [t for t in (run(*p) for p in picks) if t]
    trend = [t for t in (run(*p) for p in trend_picks) if t]
    order = {"newest graduation": 0, "requested": 1, "most traded (24 h)": 2, "from the dataset": 3}
    watch.sort(key=lambda w: (order.get(w["label"], 9), -(w["score"])))
    ctx = {"headline": headline(rows, cohort), "horizon": horizon, "weeks": cohort_by_week(cohort),
           "preds": predictors_now(cohort), "validation": validate(rows, cohort),
           "cond": conditional_from_1h(rows, {c["mint"]: c for c in cohort}), "watch": watch,
           "trending": trend, "trend_profile": {
               "trending": profile(trend), "newest": profile([w for w in watch if w["label"] == "newest graduation"]),
               "dataset": dataset_profile(rows)},
           "built_utc": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "calls": cg.calls, "mode": cg.mode + (", offline replay of the cached responses" if cg.offline else "")}
    render.write(os.path.join(DOCS, "index.html"), render.dashboard(ctx))
    summary = {k: v for k, v in ctx.items() if k not in ("watch", "trending")}
    keep = ("mint", "symbol", "pool", "dex", "label", "score", "band", "fetched_utc", "base_rate")
    summary["watch"] = [{k: w[k] for k in keep} for w in watch]
    summary["trending"] = [dict({k: w[k] for k in keep}, age_h=w["facts"]["age_h"], liq_usd=w["facts"]["liq_usd"])
                           for w in trend]
    summary["attribution"] = "Data provided by CoinGecko (https://www.coingecko.com/en/api)"
    render.dump_json(os.path.join(DOCS, "data", "summary.json"), summary)
    render.dump_json(wl_path, {"picks": [(w["mint"], w["pool"], w["label"]) for w in watch],
                               "trending": [(w["mint"], w["pool"], w["label"]) for w in trend]})
    print(f"wrote docs/index.html and {len(done)} token pages ({len(trend)} trending) · "
          f"{cg.calls} CoinGecko calls ({cg.mode})")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="launchlens")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cohort")
    c.add_argument("--ttl", type=float, default=24 * 3600)
    k = sub.add_parser("check")
    k.add_argument("mints", nargs="+")
    b = sub.add_parser("build")
    b.add_argument("--mint", action="append")
    b.add_argument("--new", type=int, default=8)
    b.add_argument("--active", type=int, default=6)
    b.add_argument("--dataset", type=int, default=2)
    b.add_argument("--trending", type=int, default=8)
    b.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "cohort":
        fetch_cohort(CoinGecko(cache_path=os.path.join(HERE, "cache", "launchlens.db")), ttl=args.ttl)
    elif args.cmd == "check":
        cmd_check(args)
    else:
        cmd_build(args)


if __name__ == "__main__":
    sys.exit(main())
