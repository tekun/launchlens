"""Static HTML rendering: one dashboard file + one page per checked token. Inline SVG, no JS libraries."""
import html
import json
import os
import time

from .baseline import OUTCOME_SHORT
from .score import fmt_age

ATTR = ('Data provided by <a href="https://www.coingecko.com/en/api" rel="noopener">CoinGecko</a> '
        '(CoinGecko on-chain DEX API / GeckoTerminal).')
SEG = ["var(--o0)", "var(--o1)", "var(--o2)", "var(--o3)", "var(--o4)"]
BAND_CLASS = {"Lower": "b-low", "Elevated": "b-elev", "High": "b-high", "Extreme": "b-ext"}
BAND_ICON = {"Lower": "&#9679;", "Elevated": "&#9650;", "High": "&#9670;", "Extreme": "&#10006;"}

CSS = """
:root{--bg:#f9f9f9;--surface:#ffffff;--ink:#191919;--ink2:#666666;--grid:#e7e7e7;--line:#257de0;
--o0:#c8383a;--o1:#f2a0a0;--o2:#cfcfcf;--o3:#84b9f3;--o4:#1b64be;--good:#0aac23;--warn:#fbb315;--serious:#f18a59;--crit:#dc3c3d;
--accent:#257de0;--chip:#f0f0f0;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--line:#338ced;
--o0:#e05556;--o1:#8f3d3d;--o2:#4a4a4a;--o3:#2f6fb8;--o4:#6aabf1;--accent:#338ced;--chip:#262626;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0b0b0b;--surface:#191919;--ink:#efefef;--ink2:#9c9c9c;--grid:#303030;--line:#338ced;
--o0:#e05556;--o1:#8f3d3d;--o2:#4a4a4a;--o3:#2f6fb8;--o4:#6aabf1;--accent:#338ced;--chip:#262626;color-scheme:dark}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
main{max-width:1040px;margin:0 auto;padding:24px 16px 48px}a{color:var(--accent)}
h1{font-size:28px;margin:0 0 4px}h2{font-size:19px;margin:36px 0 6px}h3{font-size:15px;margin:18px 0 6px}
.sub{color:var(--ink2);margin:0 0 12px}.card{background:var(--surface);border:1px solid var(--grid);border-radius:10px;padding:16px;margin:12px 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}
.tile{background:var(--surface);border:1px solid var(--grid);border-radius:10px;padding:14px}
.tile .v{font-size:30px;font-weight:650;line-height:1.1}.tile .k{color:var(--ink2);font-size:13px}
table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--ink2);font-weight:600}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}.mono{font-family:ui-monospace,Consolas,monospace;font-size:12px;word-break:break-all}
.badge{display:inline-block;padding:2px 8px;border-radius:999px;font-weight:600;font-size:13px;color:#0b0b0b;white-space:nowrap}
.b-low{background:var(--good);color:#fff}.b-elev{background:var(--warn)}.b-high{background:var(--serious)}.b-ext{background:var(--crit);color:#fff}
.legend{display:flex;flex-wrap:wrap;gap:12px;font-size:13px;color:var(--ink2);margin:6px 0}
.legend i{display:inline-block;width:12px;height:12px;border-radius:3px;margin-right:5px;vertical-align:-1px}
svg text{fill:var(--ink2);font-size:12px}svg .lbl{fill:var(--ink)}svg rect.hit:hover{opacity:.8}
details{margin-top:8px}summary{cursor:pointer;color:var(--ink2);font-size:13px}
.note{font-size:13px;color:var(--ink2)}.attr{margin-top:40px;padding-top:12px;border-top:1px solid var(--grid);font-size:13px;color:var(--ink2)}
.rule-hit td:first-child{font-weight:600}.pts{font-weight:650}.chip{background:var(--chip);border-radius:6px;padding:1px 6px;font-size:12px}
.disclaimer{border-left:4px solid var(--warn);padding:8px 12px;background:var(--surface);font-size:13px}
"""


def e(x):
    return html.escape("" if x is None else str(x))


def money(x):
    if x is None:
        return "–"
    if abs(x) >= 1e6:
        return f"${x / 1e6:,.2f}M"
    if abs(x) >= 1e3:
        return f"${x / 1e3:,.1f}k"
    return f"${x:,.0f}"


def pctf(x, signed=False):
    if x is None:
        return "–"
    return f"{x * 100:+.0f}%" if signed else f"{x:.1f}%"


def page(title, body, desc=""):
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{e(title)}</title><meta name="description" content="{e(desc)}"><style>{CSS}</style></head>'
            f'<body><main>{body}<div class="attr">{ATTR} Historical graduation data: memelaunch open dataset '
            f'(CC BY 4.0). Risk context only: <b>not financial advice</b>. LaunchLens is open source (MIT).</div>'
            f'</main></body></html>')


# ------------------------------------------------------------------ charts
def stacked_bars(rows):
    """100% stacked horizontal bars: outcome mix by horizon."""
    W, rowh, left, right = 720, 34, 150, 10
    H = len(rows) * rowh + 10
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Outcome mix by horizon">']
    pw = W - left - right
    for i, r in enumerate(rows):
        y = 5 + i * rowh
        out.append(f'<text class="lbl" x="0" y="{y + 15}">{e(r["label"])}</text>'
                   f'<text x="0" y="{y + 28}" style="font-size:11px">n = {r["n"]:,}</text>')
        x = left
        tot = sum(r["counts"]) or 1
        for k, c in enumerate(r["counts"]):
            w = pw * c / tot
            if w <= 0:
                continue
            share = 100 * c / tot
            out.append(f'<rect class="hit" x="{x:.1f}" y="{y}" width="{max(w - 2, 0.5):.1f}" height="24" rx="3" '
                       f'fill="{SEG[k]}"><title>{e(r["label"])}: {OUTCOME_SHORT[k]} {share:.1f}% ({c:,} tokens)</title></rect>')
            if w > 34:
                fill = "#fff" if k in (0, 4) else "#0b0b0b"
                out.append(f'<text x="{x + w / 2 - 1:.1f}" y="{y + 16}" text-anchor="middle" '
                           f'style="fill:{fill};font-size:11px;font-weight:600">{share:.0f}%</text>')
            x += w
    out.append("</svg>")
    legend = '<div class="legend">' + "".join(
        f'<span><i style="background:{SEG[k]}"></i>{OUTCOME_SHORT[k]}</span>' for k in range(5)) + "</div>"
    return legend + "".join(out)


def vbars(items, key, label_key, fmt=lambda v: f"{v:.0f}%", ymax=None, aria="bar chart", sub_key=None):
    W, H, left, bottom, top = 720, 220, 36, 40, 16
    vals = [it[key] or 0 for it in items]
    ymax = ymax or max(vals + [1]) * 1.15
    pw, ph = W - left - 8, H - bottom - top
    bw = pw / max(len(items), 1)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{e(aria)}">']
    for t in range(0, 5):
        v = ymax * t / 4
        y = top + ph - ph * t / 4
        out.append(f'<line x1="{left}" x2="{W}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--grid)"/>'
                   f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{v:.0f}</text>')
    for i, it in enumerate(items):
        v = it[key] or 0
        h = ph * v / ymax
        x = left + i * bw + bw * 0.18
        w = bw * 0.64
        y = top + ph - h
        out.append(f'<path d="M{x:.1f},{top + ph:.1f} V{y + 4:.1f} q0,-4 4,-4 h{w - 8:.1f} q4,0 4,4 V{top + ph:.1f} Z" '
                   f'fill="var(--line)" class="hit"><title>{e(it[label_key])}: {fmt(v)}'
                   f'{(" · " + e(it[sub_key])) if sub_key else ""}</title></path>')
        out.append(f'<text class="lbl" x="{x + w / 2:.1f}" y="{y - 5:.1f}" text-anchor="middle">{fmt(v)}</text>')
        out.append(f'<text x="{x + w / 2:.1f}" y="{H - bottom + 16}" text-anchor="middle">{e(it[label_key])}</text>')
        if sub_key:
            out.append(f'<text x="{x + w / 2:.1f}" y="{H - bottom + 31}" text-anchor="middle" style="font-size:11px">{e(it[sub_key])}</text>')
    out.append("</svg>")
    return "".join(out)


def grouped_bars(items, series, label_key, aria, ymax=100):
    """series: [(key, name, color)]; values in %. Optional item[key + "_lo"/"_hi"] draws a 95% interval."""
    W, H, left, bottom, top = 720, 220, 36, 30, 16
    pw, ph = W - left - 8, H - bottom - top
    gw = pw / max(len(items), 1)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{e(aria)}">']
    for t in range(0, 5):
        y = top + ph - ph * t / 4
        out.append(f'<line x1="{left}" x2="{W}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--grid)"/>'
                   f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{ymax * t / 4:.0f}</text>')
    for i, it in enumerate(items):
        bw = gw * 0.7 / len(series)
        for j, (k, name, col) in enumerate(series):
            v = it.get(k)
            if v is None:
                continue
            h = ph * min(v, ymax) / ymax
            x = left + i * gw + gw * 0.15 + j * bw
            y = top + ph - h
            lo, hi = it.get(k + "_lo"), it.get(k + "_hi")
            ci = f" (95% CI {lo:.1f}–{hi:.1f}%, n={it.get(k + '_n')})" if lo is not None else ""
            out.append(f'<rect class="hit" x="{x + 1:.1f}" y="{y:.1f}" width="{bw - 2:.1f}" height="{h:.1f}" rx="3" fill="{col}">'
                       f'<title>{e(it[label_key])} · {e(name)}: {v:.1f}%{e(ci)}</title></rect>')
            ty = y - 4
            if lo is not None:
                y_lo = top + ph - ph * min(lo, ymax) / ymax
                y_hi = top + ph - ph * min(hi, ymax) / ymax
                cx = x + bw / 2
                out.append(f'<path d="M{cx:.1f},{y_lo:.1f} V{y_hi:.1f} M{cx - 4:.1f},{y_lo:.1f} h8 M{cx - 4:.1f},{y_hi:.1f} h8" '
                           f'stroke="var(--ink)" stroke-width="1.2" fill="none"/>')
                ty = min(ty, y_hi - 4)
            out.append(f'<text class="lbl" x="{x + bw / 2:.1f}" y="{ty:.1f}" text-anchor="middle" '
                       f'style="font-size:11px">{v:.0f}%</text>')
        out.append(f'<text x="{left + i * gw + gw / 2:.1f}" y="{H - 8}" text-anchor="middle">{e(it[label_key])}</text>')
    out.append("</svg>")
    legend = '<div class="legend">' + "".join(f'<span><i style="background:{c}"></i>{e(n)}</span>' for _, n, c in series) + "</div>"
    return legend + "".join(out)


def spark_q(rates):
    if not rates:
        return ""
    W, H = 110, 28
    mx = max(r or 0 for r in rates) or 1
    out = [f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" aria-label="rate by quintile">']
    for i, r in enumerate(rates):
        h = (H - 2) * (r or 0) / mx
        out.append(f'<rect x="{i * 22 + 1}" y="{H - h:.1f}" width="18" height="{h:.1f}" rx="2" fill="var(--line)">'
                   f'<title>Quintile {i + 1}: {r}%</title></rect>')
    out.append("</svg>")
    return "".join(out)


def price_chart(tok):
    c = tok["candles"]
    if len(c) < 2:
        return '<p class="note">Not enough OHLCV candles to draw a chart.</p>'
    W, H, left, right, top, bottom = 720, 260, 58, 10, 12, 28
    ts = [x[0] for x in c]
    ps = [x[1] for x in c if x[1]]
    first = tok["first_price"]
    lo_v = min(ps + ([first * 0.1] if first else []))
    hi_v = max(ps + ([first] if first else []))
    import math
    lo, hi = math.log10(max(lo_v, 1e-18)), math.log10(max(hi_v, 1e-18))
    if hi - lo < 1e-9:
        hi += 0.5
        lo -= 0.5
    pw, ph = W - left - right, H - top - bottom

    def X(t):
        return left + pw * (t - ts[0]) / max(ts[-1] - ts[0], 1)

    def Y(p):
        return top + ph - ph * (math.log10(max(p, 1e-18)) - lo) / (hi - lo)
    out = [f'<svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="Price history, log scale">']
    for k in range(5):
        v = 10 ** (lo + (hi - lo) * k / 4)
        y = Y(v)
        out.append(f'<line x1="{left}" x2="{W - right}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--grid)"/>'
                   f'<text x="{left - 6}" y="{y + 4:.1f}" text-anchor="end">{v:.2g}</text>')
    if first:
        for mult, name in ((1, "first price"), (0.5, "-50%"), (0.1, "-90%")):
            y = Y(first * mult)
            out.append(f'<line x1="{left}" x2="{W - right}" y1="{y:.1f}" y2="{y:.1f}" stroke="var(--ink2)" '
                       f'stroke-dasharray="4 4"/><text x="{W - right - 4}" y="{y - 4:.1f}" text-anchor="end">{name}</text>')
    d = "M" + " L".join(f"{X(t):.1f},{Y(p):.1f}" for t, p in c if p)
    out.append(f'<path d="{d}" fill="none" stroke="var(--line)" stroke-width="2"/>')
    for i in range(0, len(c), max(1, len(c) // 120)):
        t, p = c[i]
        if p:
            out.append(f'<circle cx="{X(t):.1f}" cy="{Y(p):.1f}" r="5" fill="transparent">'
                       f'<title>{time.strftime("%Y-%m-%d %H:%M", time.gmtime(t))} UTC · ${p:.3g}</title></circle>')
    for t in (ts[0], ts[-1]):
        out.append(f'<text x="{X(t):.1f}" y="{H - 8}" text-anchor="{"start" if t == ts[0] else "end"}">'
                   f'{time.strftime("%b %d %H:%M", time.gmtime(t))} UTC</text>')
    out.append("</svg>")
    return "".join(out)


def badge(b, score=None):
    s = f" {score}" if score is not None else ""
    return f'<span class="badge {BAND_CLASS[b]}">{BAND_ICON[b]} {e(b)}{s}</span>'


def ci_cell(c):
    if not c or not c["n"]:
        return '<td class="n">–</td>'
    return (f'<td class="n">{c["pct"]:.1f}% <span class="note">[{c["lo"]:.0f}–{c["hi"]:.0f}] n={c["n"]:,}</span></td>')


OUT_NAMES = {"1h": "Above -50% at 1 h", "24h": "Above -50% at 24 h", "now": "Above -50% at snapshot"}


def validation_section(v):
    cal, test = v["calibration"], v["test"]
    parts = []
    for cp, title, main in (("at_graduation", "Scored at graduation", "1h"), ("at_1h", "Scored one hour after graduation", "now")):
        outs = list(cal[cp]["base"].keys())
        names = [b["band"] for b in cal[cp]["bands"]] + [b["band"] for b in test[cp]["bands"] if b["band"] not in
                                                          [x["band"] for x in cal[cp]["bands"]]]
        items = []
        for name in names:
            it = {"band": name}
            for period, key in (("calibration", "cal"), ("test", "test")):
                b = next((x for x in v[period][cp]["bands"] if x["band"] == name), None)
                if b and b[main]["n"]:
                    it.update({key: b[main]["pct"], key + "_lo": b[main]["lo"], key + "_hi": b[main]["hi"],
                               key + "_n": b[main]["n"]})
            items.append(it)
        top = max([x.get(k + "_hi") or 0 for x in items for k in ("cal", "test")] + [10])
        ymax = 100 if top > 60 else (60 if top > 40 else 40)
        chart = grouped_bars(items, [("cal", f"Calibration {cal['from'][5:]} – {cal['to'][5:]} (in-sample)", "var(--o3)"),
                                     ("test", f"Test {test['from'][5:]} – {test['to'][5:]} (out-of-sample)", "var(--o4)")],
                             "band", f"{title}: {OUT_NAMES[main]} by band", ymax=ymax)
        rows = ""
        for period, lab in (("calibration", "Calibration"), ("test", "<b>Test (OOS)</b>")):
            for b in v[period][cp]["bands"]:
                rows += f'<tr><td>{lab}</td><td>{badge(b["band"])}</td>' + "".join(ci_cell(b.get(o)) for o in outs) + "</tr>"
            base = v[period][cp]["base"]
            rows += (f'<tr><td>{lab}</td><td class="note">all tokens</td>' + "".join(ci_cell(base[o]) for o in outs) + "</tr>")
            rows += (f'<tr><td>{lab}</td><td class="note">AUC (score vs survival)</td>'
                     + "".join(f'<td class="n">{v[period][cp]["auc"][o] if v[period][cp]["auc"][o] is not None else "–"}</td>' for o in outs) + "</tr>")
        parts.append(f'<h3>{title}</h3><p class="note">Bars: {OUT_NAMES[main].lower()}, with 95% Wilson intervals.</p>{chart}'
                     f'<details open><summary>All outcomes, n and 95% intervals</summary><div class="scroll"><table><tr><th>Window</th><th>Band</th>'
                     + "".join(f'<th class="n">{OUT_NAMES[o]}</th>' for o in outs) + f'</tr>{rows}</table></div></details>')
    th = v["thresholds"]
    return "".join(parts) + (
        f'<p class="note">Thresholds fitted on the calibration window only: liquidity bottom fifth &lt; ${th["calibration"]["liq_p20"]:,}, '
        f'early-trader top fifth &ge; {th["calibration"]["traders_p80"]} (full-dataset values: ${th["full_dataset"]["liq_p20"]:,} / '
        f'{th["full_dataset"]["traders_p80"]}). The 24 h outcome exists only for the random hourly-candle sample, so its intervals are wide. '
        f'The snapshot is one CoinGecko re-pricing, so test tokens were 2–16 days old at the snapshot and calibration tokens 16–46 days: '
        f'compare bands within a window, not across windows. AUC 0.5 = no separation.</p>')


def profile_table(tp):
    t, nw, d = tp.get("trending"), tp.get("newest"), tp.get("dataset")
    if not t:
        return ""

    def g(x, k, fmt):
        return "–" if not x or x.get(k) is None else fmt(x[k])
    rows = [("Tokens", g(t, "n", str), g(nw, "n", str), g(d, "n", lambda x: f"{x:,}")),
            ("Median pool age", g(t, "median_age_h", fmt_age), g(nw, "median_age_h", fmt_age), "at graduation"),
            ("Pool younger than 7 days", g(t, "young_7d_pct", pctf), g(nw, "young_7d_pct", pctf), "100%"),
            ("PumpSwap pool / pump.fun launch", g(t, "pumpswap_pct", pctf), g(nw, "pumpswap_pct", pctf), g(d, "pumpfun_pct", pctf)),
            ("Median liquidity", g(t, "median_liq", money), g(nw, "median_liq", money), g(d, "median_liq", money)),
            ("Median 24 h volume", g(t, "median_vol24", money), g(nw, "median_vol24", money), "–"),
            ("Mint or freeze authority enabled", g(t, "auth_on_pct", pctf), g(nw, "auth_on_pct", pctf), g(d, "auth_on_pct", pctf)),
            ("Median risk-context score", g(t, "median_score", lambda x: f"{x:.0f}"), g(nw, "median_score", lambda x: f"{x:.0f}"), "–")]
    return ('<div class="scroll"><table><tr><th>Profile</th><th class="n">Trending today</th><th class="n">Newest graduations (live)</th>'
            '<th class="n">Graduation dataset (at detection)</th></tr>'
            + "".join(f'<tr><td>{e(a)}</td><td class="n">{b}</td><td class="n">{c}</td><td class="n">{x}</td></tr>' for a, b, c, x in rows)
            + "</table></div>")


def base_rate_txt(br):
    if not br:
        return '<span class="note">outside dataset ages</span>'
    return f'{br[0]:.1f}% <span class="note">{e(br[2])}, n={br[1]:,}</span>'


# ------------------------------------------------------------------ pages
def token_page(tok, sc, stage_rows):
    f = tok["facts"]
    rules_html = "".join(
        f'<tr class="{"rule-hit" if r["hit"] else ""}"><td>{e(r["label"])} <span class="chip">{e(r["kind"])}</span></td>'
        f'<td class="n pts">{r["points"] if r["known"] else "n/a"} / {r["max"]}</td><td>{e(r["evidence"])}</td></tr>'
        for r in sc["rules"])
    facts = [
        ("Price (USD)", f'${tok["price_usd"]:.4g}' if tok["price_usd"] else "–"),
        ("First traded price", (f'${tok["first_price"]:.4g}' if tok["first_price"] else "–") + f' <span class="note">({e(tok["first_price_source"])})</span>'),
        ("Change since first price", pctf(f["ret_since_first"], True)),
        ("Peak since first price", pctf(f["max_ret"], True)),
        ("Pool age", fmt_age(f["age_h"])),
        ("Liquidity (reserve)", money(f["liq_usd"])), ("FDV", money(f["fdv_usd"])),
        ("Volume 1 h / 24 h", f'{money(f["vol_h1"])} / {money(f["vol_h24"])}'),
        ("Price change 1 h / 24 h", f'{f["chg_h1"] if f["chg_h1"] is not None else "–"}% / {f["chg_h24"] if f["chg_h24"] is not None else "–"}%'),
        ("Unique traders 5 min / 24 h", f'{f["traders_m5"] if f["traders_m5"] is not None else "–"} / {f["traders_h24"] if f["traders_h24"] is not None else "–"}'),
        ("Hours with trades (last 24 h)", f["active_hours_24h"]),
        ("Last trade", (fmt_age(f["last_trade_age_h"]) + " ago") if f["last_trade_age_h"] is not None else "–"),
        ("Holders / top-10 share", f'{f["holders"] if f["holders"] is not None else "–"} / {pctf(f["top10_pct"])}'),
        ("GeckoTerminal score", f'{f["gt_score"]:.0f}' if f["gt_score"] is not None else "–"),
        ("Dev holding", pctf(f["dev_holding_pct"])),
    ]
    facts_html = "".join(f"<tr><th>{e(k)}</th><td>{v if isinstance(v, str) else e(v)}</td></tr>" for k, v in facts)
    lp = tok["launchpad"] or {}
    body = f"""
<p class="note"><a href="../index.html">&larr; LaunchLens dashboard</a></p>
<h1>{e(tok["symbol"])} <span class="note" style="font-size:16px">{e(tok["name"])}</span></h1>
<p class="sub">Solana · {e(tok["dex"])} pool <span class="mono">{e(tok["pool"])}</span><br>
Mint <span class="mono">{e(tok["mint"])}</span> · checked {e(tok["fetched_utc"])}
{" · in the graduation dataset" if tok["in_dataset"] else ""}
{(" · graduated " + e(lp.get("completed_at"))) if lp.get("completed_at") else ""}</p>
<div class="tiles">
 <div class="tile"><div class="k">Risk context score</div><div class="v">{sc["score"]}<span style="font-size:15px">/100</span></div>{badge(sc["band"])}</div>
 <div class="tile"><div class="k">Change since first traded price</div><div class="v">{pctf(f["ret_since_first"], True)}</div><div class="k">peak {pctf(f["max_ret"], True)}</div></div>
 <div class="tile"><div class="k">Pool age</div><div class="v">{fmt_age(f["age_h"])}</div><div class="k">created {e(tok["pool_created_at"])}</div></div>
 <div class="tile"><div class="k">Liquidity · 24 h volume</div><div class="v">{money(f["liq_usd"])}</div><div class="k">{money(f["vol_h24"])} traded</div></div>
</div>
<p class="disclaimer">The score is <b>context, not a prediction or advice</b>: it says how tokens in a similar situation
fared in our dataset of graduated Solana tokens. Data provided by CoinGecko.</p>
<h2>Price since the pool opened</h2>
<p class="sub">{e(tok["candle_tf"])} candles (close, USD, log scale) from the CoinGecko on-chain OHLCV endpoint. Dashed lines: first price, -50%, -90%.</p>
<div class="card">{price_chart(tok)}</div>
<h2>Why this score</h2>
<p class="sub">Each rule adds fixed points. Evidence is computed from the dataset at build time. Rules marked <span class="chip">rule</span> or <span class="chip">safety</span> are hygiene checks, not fitted to the data.</p>
<div class="card scroll"><table><tr><th>Rule</th><th class="n">Points</th><th>Evidence</th></tr>{rules_html}</table>
<p class="note">Rules with data cover {sc["coverage"]} of {sum(r["max"] for r in sc["rules"])} possible points.</p></div>
<h2>Where tokens at this stage ended up</h2>
<p class="sub">Outcome mix of the 5,417-token graduation dataset, measured from the first price after graduation.</p>
<div class="card">{stacked_bars(stage_rows)}</div>
<h2>CoinGecko snapshot</h2>
<div class="card scroll"><table>{facts_html}</table></div>
"""
    return page(f"{tok['symbol']} · LaunchLens", body, f"Risk context for {tok['symbol']} on Solana")


def dashboard(ctx):
    h, horizon, weeks, preds, val, cond, watch = (ctx[k] for k in ("headline", "horizon", "weeks", "preds", "validation", "cond", "watch"))
    trend = ctx.get("trending") or []
    trend_rows = "".join(
        f'<tr><td><a href="tokens/{e(w["mint"])}.html">{e(w["symbol"])}</a><br><span class="note">{e(w["dex"])}</span></td>'
        f'<td>{badge(w["band"], w["score"])}</td><td class="n">{fmt_age(w["facts"]["age_h"])}</td>'
        f'<td class="n">{money(w["facts"]["liq_usd"])}</td><td class="n">{money(w["facts"]["vol_h24"])}</td>'
        f'<td class="n">{base_rate_txt(w.get("base_rate"))}</td></tr>' for w in trend)
    tp = ctx.get("trend_profile") or {}
    tprof = tp.get("trending") or {}
    nb = tprof.get("bands", {})
    trend_txt = (f'{tprof["n"]} trending tokens: {tprof.get("young_7d_pct") or 0:.0f}% have a pool younger than 7 days and '
                 f'{tprof.get("pumpswap_pct") or 0:.0f}% trade on PumpSwap (pump.fun graduations). Risk-context bands: '
                 + ", ".join(f"{nb[b]} {b}" for b in ("Lower", "Elevated", "High", "Extreme") if b in nb) + "."
                 if tprof else "No trending data in this build.")
    vt, vc = val["test"], val["calibration"]
    watch_rows = "".join(
        f'<tr><td><a href="tokens/{e(w["mint"])}.html">{e(w["symbol"])}</a><br><span class="note">{e(w["label"])}</span></td>'
        f'<td>{badge(w["band"], w["score"])}</td><td class="n">{fmt_age(w["facts"]["age_h"])}</td>'
        f'<td class="n">{pctf(w["facts"]["ret_since_first"], True)}</td><td class="n">{money(w["facts"]["liq_usd"])}</td>'
        f'<td class="n">{money(w["facts"]["vol_h24"])}</td></tr>' for w in watch)
    pred_rows = "".join(
        f'<tr><td>{e(p["label"])}</td><td class="n">{p["auc_1h"]}</td><td class="n">{p["auc_now"]}</td>'
        f'<td>{spark_q(p["q_rates"])}</td><td class="note">{" / ".join("–" if x is None else str(round(x)) for x in (p["q_rates"] or []))}</td></tr>'
        for p in preds)
    cond_rows = "".join(
        f'<tr><td>{e(c["bucket"])}</td><td class="n">{c["n"]:,}</td><td class="n">{c["alive24_pct"] if c["alive24_pct"] is not None else "–"}% <span class="note">(n={c["n24"]})</span></td>'
        f'<td class="n">{c["alive_now_pct"]}%</td><td class="n">{c["x2_now_pct"]}%</td></tr>' for c in cond)
    hz_table = "".join(f'<tr><td>{e(r["label"])}</td><td class="n">{r["n"]:,}</td>' + "".join(
        f'<td class="n">{100 * c / max(sum(r["counts"]), 1):.1f}%</td>' for c in r["counts"]) +
        f'<td class="note">{e(r["source"])}</td></tr>' for r in horizon)
    body = f"""
<h1>LaunchLens</h1>
<p class="sub">Survival &amp; risk context for new Solana long-tail tokens. {h["n_tokens"]:,} pump.fun-era graduations
({e(h["first_utc"][:10])} – {e(h["last_utc"][:10])}) re-measured with the CoinGecko on-chain API on {e(h.get("snapshot_utc", "")[:10])},
plus live checks of tokens graduating now. Built {e(ctx["built_utc"])}.</p>
<div class="tiles">
 <div class="tile"><div class="k">Above -50% one hour after graduating</div><div class="v">{h["survived_1h_pct"]}%</div><div class="k">n = {h["n_1h"]:,}</div></div>
 <div class="tile"><div class="k">Above -50% today ({h.get("median_age_days", 0):.0f} days median age)</div><div class="v">{h.get("alive_now_pct", "–")}%</div><div class="k">n = {h.get("n_cohort", 0):,} · CoinGecko</div></div>
 <div class="tile"><div class="k">No quoted price on CoinGecko today</div><div class="v">{h.get("unpriced_pct", "–")}%</div><div class="k">no recent trades</div></div>
 <div class="tile"><div class="k">At 2x+ of graduation price today</div><div class="v">{h.get("x2_now_pct", "–")}%</div><div class="k">{h.get("peak2x_1h_pct")}% touched 2x in hour one</div></div>
</div>
<p class="disclaimer">LaunchLens gives <b>historical context, not financial advice</b>. Base rates describe groups of tokens, not any single token.</p>

<div class="card"><h3 style="margin-top:0">Check any Solana token today</h3>
<p>Run <code>python -m launchlens check &lt;MINT&gt;</code> (Python 3.9+, standard library only, no API key needed). LaunchLens pulls the token's pools,
token info and OHLCV from the CoinGecko on-chain API and prints its risk-context score with every rule's points.
<code>python -m launchlens build --mint &lt;MINT&gt;</code> also writes a token page like the ones below. See the README quick start.</p></div>

<h2>Live watchlist</h2>
<p class="sub">Graduated pump.fun tokens (PumpSwap pools) picked from the CoinGecko on-chain API at build time: the newest graduations and the most traded today. Click a token for its page.</p>
<div class="card scroll"><table><tr><th>Token</th><th>Risk context</th><th class="n">Pool age</th><th class="n">vs first price</th><th class="n">Liquidity</th><th class="n">24 h volume</th></tr>{watch_rows}</table></div>

<h2>Trending today</h2>
<p class="sub">Tokens behind the pools trending on Solana right now (CoinGecko <code>/onchain/networks/solana/trending_pools</code>), each scored live
and set against the graduation base rate for a token of the same age. {e(trend_txt)}</p>
<div class="card scroll"><table><tr><th>Token</th><th>Risk context</th><th class="n">Pool age</th><th class="n">Liquidity</th><th class="n">24 h volume</th>
<th class="n">Graduations above -50% at this age</th></tr>{trend_rows}</table>
<p class="note">The base-rate column applies to launchpad graduations; for older or non-launchpad tokens read it as a reference point only.</p>
<h3>Trending vs a typical graduation</h3>{profile_table(tp)}</div>

<h2>What happens after graduation</h2>
<p class="sub">Outcome mix by horizon, measured from the first price after graduation. The last row is new: every token re-priced with CoinGecko <code>/tokens/multi</code>; a token with no quoted price is counted as down 90%+.</p>
<div class="card">{stacked_bars(horizon)}
<details><summary>Table view</summary><div class="scroll"><table><tr><th>Horizon</th><th class="n">n</th>{"".join(f'<th class="n">{e(s)}</th>' for s in OUTCOME_SHORT)}<th>Source</th></tr>{hz_table}</table></div></details></div>

<h2>Still alive, by graduation week</h2>
<p class="sub">Share of each week's graduations trading above -50% of their graduation price today (CoinGecko). Older cohorts have had more time to fade.</p>
<div class="card">{vbars([dict(w, lab=w["week"][5:], sub=f'n={w["n"]} · {w["age_days"]:.0f}d') for w in weeks], "alive_pct", "lab", sub_key="sub", aria="Alive share by graduation week")}
<details><summary>Table view</summary><table><tr><th>Week of</th><th class="n">n</th><th class="n">Above -50% today</th><th class="n">24 h volume ≥ $100</th><th class="n">2x+ today</th><th class="n">Median age (days)</th></tr>
{"".join(f'<tr><td>{w["week"]}</td><td class="n">{w["n"]}</td><td class="n">{w["alive_pct"]}%</td><td class="n">{w["traded_pct"]}%</td><td class="n">{w["x2_pct"]}%</td><td class="n">{w["age_days"]}</td></tr>' for w in weeks)}</table></details></div>

<h2>Does the first hour decide the next weeks?</h2>
<p class="sub">Tokens grouped by their 1-hour outcome, then followed to 24 h (dataset sample) and to today (CoinGecko).</p>
<div class="card scroll"><table><tr><th>Outcome at 1 h</th><th class="n">Tokens</th><th class="n">Above -50% at 24 h</th><th class="n">Above -50% today</th><th class="n">2x+ today</th></tr>{cond_rows}</table></div>

<h2>Which launch signals still matter weeks later?</h2>
<p class="sub">AUC of each graduation-time signal against staying above -50% (0.5 = no signal; below 0.5 = higher values do worse). Bars: share alive today by quintile, low to high.</p>
<div class="card scroll"><table><tr><th>Signal at graduation</th><th class="n">AUC 1 h</th><th class="n">AUC today</th><th>Alive today by quintile</th><th>%</th></tr>{pred_rows}</table></div>

<h2>Does the risk score hold up out of sample?</h2>
<p class="sub">Chronological test without look-ahead. Thresholds and evidence are fitted on graduations from {e(vc["from"])} to {e(vc["to"])}
(n={vc["n"]:,}), then the score is applied unchanged to the later {e(vt["from"])} – {e(vt["to"])} graduations (n={vt["n"]:,}),
using only what was known at each decision point: at graduation (liquidity, early traders, mint/freeze authority) and at 1 hour
(return and liquidity at 1 h, authorities). Survival = price above -50% of the first price after graduation.</p>
<div class="card">{validation_section(val)}</div>

<h2>How it works</h2>
<div class="card"><ol>
<li><b>History</b>: {h["n_tokens"]:,} graduations recorded Oct 16 – Nov 30 2026 (prior work, CC BY 4.0).</li>
<li><b>Re-measure</b>: LaunchLens re-prices the whole cohort with CoinGecko <code>/onchain/networks/solana/tokens/multi</code> (30 mints per call) and caches responses in sqlite.</li>
<li><b>Validate</b>: the score is fitted on the early weeks and tested on the last two weeks of graduations (out of sample).</li>
<li><b>Live check</b>: for any mint, or the tokens trending today, it pulls pools, token info (authorities, holders, GT score) and OHLCV, then scores seven transparent rules whose evidence comes from the dataset.</li>
<li><b>Publish</b>: one static HTML dashboard plus a page per token. No backend, no wallet, no keys in the output.</li>
</ol><p class="note">CoinGecko calls this build: {ctx["calls"]} ({e(ctx["mode"])} mode). Source: <a href="https://github.com/tekun/launchlens">github.com/tekun/launchlens</a>.</p></div>
"""
    return page("LaunchLens", body, "Survival and risk context for new Solana long-tail tokens, built on the CoinGecko on-chain API")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def dump_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, default=str)
