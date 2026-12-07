# LaunchLens

**Survival & risk context for new Solana long-tail tokens, built on the CoinGecko on-chain API.**

## Check any Solana token today

```bash
git clone https://github.com/tekun/launchlens && cd launchlens
python -m launchlens check <SOLANA_MINT>     # Python 3.9+, standard library only, no API key needed
```

Real output for a token 16 minutes after it graduated from pump.fun (Dec 7, 2026, public API mode, no key). "Lower" means lower than other new launches: even so, only 29.7% of graduations stay above -50% after one hour.

```
$ python -m launchlens check 8EJftqKJpXpU7a1UKkf4ru9KovBDaEHqDsztpS2uwzYk

Next  8EJftqKJpXpU7a1UKkf4ru9KovBDaEHqDsztpS2uwzYk
  score 25/100 (Lower)  age 16 min  vs first price 156%  liq $22,055
   [25/25] Pool age 16 min
   [ 0/25] Price +156% vs first traded price
   [ 0/15] Liquidity $22,055
   [ 0/10] 219 unique traders in 5 min
   [ 0/15] Activity: last trade 4 min ago, 24 h volume $189,258
   [ 0/5] 1 h trades: 4139 buys / 1651 sells
   [ 0/10] Mint authority off, freeze authority off
  base rate: 29.7% of graduations were above -50% at 1 h (n=5,193)

Data provided by CoinGecko. Not financial advice.
```

Every line is a named rule with its points; the token page (`python -m launchlens build --mint <MINT>`) shows the evidence behind each rule. The live report at https://tekun.github.io/launchlens/ also scores the tokens **trending on Solana today**.

Hundreds of Solana tokens "graduate" from launchpads like pump.fun into AMM pools every day. At that moment a buyer sees a price, a liquidity number and a chart a few minutes long. They do not see the base rate: what usually happens to tokens in exactly this situation.

LaunchLens puts that base rate next to every new token. It joins a 5,417-token history of pump.fun-era graduations with live CoinGecko on-chain data and produces:

1. **A "where are they now" study.** Every token in the history is re-priced with CoinGecko weeks after graduating, so the outcome curve extends from 1 hour to 46 days.
2. **A transparent risk-context score (0–100)** for any Solana token. It is a sum of seven named rules, and each rule shows the evidence behind it, computed from the data. It is not a black-box model and not financial advice.
3. **An out-of-sample test of that score**: fitted on Oct 16 – Nov 15 graduations, tested unchanged on Nov 16 – 30, with only the information available at each decision point.
4. **A "Trending today" panel**: the tokens behind Solana's trending pools, scored live and set against the graduation base rate for their age.
5. **A static report**: one dashboard file plus one page per checked token, with SVG charts. It works offline and needs no backend, wallet or JS libraries.

> Data provided by [CoinGecko](https://www.coingecko.com/en/api). LaunchLens gives historical context, **not financial advice**.

**Live report:** https://tekun.github.io/launchlens/ (static build from Dec 7, 2026, served by GitHub Pages from `docs/`).

![Dashboard](docs/screenshots/dashboard.png)

![Out-of-sample validation](docs/screenshots/validation.png)

![Token page](docs/screenshots/token.png)

## What is new since Dec 1, 2026 (hackathon scope)

The graduation dataset (`data/memelaunch_v1.csv.gz`, CC BY 4.0) is **prior work**. It was recorded Oct 16 – Nov 30, 2026 and is reused here as an input. It is unchanged.

Everything else in this repository was built for the Long Tail hackathon, starting Dec 1, 2026 (first commit Dec 2). In particular the CoinGecko integration, the cohort re-measurement (`data/cohort_snapshot.csv.gz`), the score and the whole report are new:

| New component | File |
|---|---|
| CoinGecko on-chain API client (pro / demo / public modes, sqlite cache, polite rate limiting, offline replay) | `launchlens/api.py` |
| Cohort re-measurement via `/tokens/multi` (5,417 mints in ~181 calls) | `launchlens/cohort.py` |
| Live token check: pools, token info, OHLCV → facts | `launchlens/live.py` |
| Base rates, quintile lookups, AUC, conditional outcome tables | `launchlens/baseline.py` |
| Transparent risk-context score | `launchlens/score.py` |
| Chronological out-of-sample validation, no look-ahead, Wilson intervals | `launchlens/oos.py` |
| Trending today: `/trending_pools` → live scores, profile vs graduations, base rate by age | `launchlens/live.py`, `launchlens/baseline.py` |
| Static dashboard and per-token pages (inline SVG) | `launchlens/render.py`, `docs/` |
| CLI, tests, docs, video script | `launchlens/__main__.py`, `tests/`, `VIDEO_SCRIPT.md` |

## Quick start (Python 3.9+, standard library only)

```bash
git clone <this repo> && cd launchlens
cp .env.example .env            # optional: add COINGECKO_API_KEY (never commit it)
export COINGECKO_API_KEY=...    # optional; PowerShell: $env:COINGECKO_API_KEY="..."

python -m launchlens check <SOLANA_MINT>     # risk context in the terminal
python -m launchlens cohort                  # re-measure all 5,417 dataset tokens (~181 calls)
python -m launchlens build                   # live graduations + trending tokens, out-of-sample test, write docs/
python -m launchlens build --mint <MINT>     # also include a specific token
python -m launchlens build --offline         # rebuild from cached responses only (no network)
python -m unittest discover -s tests         # offline tests (incl. the no-look-ahead split)
```

Then open `docs/index.html`. The committed `docs/` folder is a real build, so you can open it straight away or serve it with GitHub Pages.

**API modes.**
- *No key*: the free public CoinGecko on-chain API (`api.geckoterminal.com/api/v2`), paced at one call per 2.4–4 s.
- `COINGECKO_API_KEY` with `COINGECKO_API_PLAN=pro` (Analyst, Lite or Pro): `pro-api.coingecko.com/api/v3/onchain` with the `x-cg-pro-api-key` header.
- `COINGECKO_API_PLAN=demo`: `api.coingecko.com/api/v3/onchain` with `x-cg-demo-api-key`.

All responses are cached in `cache/launchlens.db` (git-ignored).

## How CoinGecko API is used

The CoinGecko API is the product's source of live truth. Without it LaunchLens is only a historical dataset.

| Endpoint (network `solana`) | Used for |
|---|---|
| `GET /onchain/networks/solana/tokens/multi/{addresses}` | Re-pricing the full 5,417-token cohort (30 mints per call): price, FDV, reserve, 24 h volume, launchpad completion |
| `GET /onchain/networks/solana/tokens/{address}/pools` | Finding a token's main pool (highest reserve) |
| `GET /onchain/networks/solana/tokens/{address}/info` | Mint/freeze authority, holders and top-10 share, GT score, dev holding, launchpad details |
| `GET /onchain/networks/solana/pools/{pool}/ohlcv/{minute,hour}` | First traded price, drawdown, peak, last trade time, active hours |
| `GET /onchain/networks/solana/pools/{pool}` | Pool snapshot fallback |
| `GET /onchain/networks/solana/new_pools` (filtered to dex `pumpswap`) | Discovery: newest pump.fun graduations |
| `GET /onchain/networks/solana/dexes/pumpswap/pools` | Discovery: most-traded PumpSwap pools (24 h volume) |
| `GET /onchain/networks/solana/trending_pools` | "Trending today" panel: tokens behind Solana's trending pools, each then checked with the endpoints above |
| `GET /simple/price` | SOL/USD reference |

Each dashboard and token page shows "Data provided by CoinGecko" with a link, following the attribution guide.

## How Solana is used

- Every token, pool and price in LaunchLens is Solana on-chain data, read through CoinGecko's `solana` network.
- The history is Solana launchpad graduations: pump.fun to PumpSwap, plus Raydium LaunchLab, bags.fun and others.
- The risk rules use Solana-specific signals: SPL / Token-2022 **mint and freeze authority**, launchpad graduation status, PumpSwap pool age and liquidity.

## How the score works

The score is a sum of fixed points from seven rules, capped at 100. Bands: 0–29 *Lower*, 30–54 *Elevated*, 55–74 *High*, 75+ *Extreme*. "Lower" means lower than other new launches, not low.

| Rule | Points | Evidence shown |
|---|---|---|
| Lifecycle stage (pool age < 1 h / < 24 h / < 7 d) | 25 / 15 / 8 | Share of graduations above -50% at 1 h and at 24 h |
| Drawdown from first traded price (≤ -90% / ≤ -50%) | 25 / 15 | What tokens with the same 1 h outcome did at 24 h and weeks later |
| Liquidity in the dataset's bottom fifth | 15 | First-hour survival by liquidity quintile |
| Launch hype: top-fifth unique traders in 5 min (first 30 min only) | 10 | Survival by early-trader quintile (more traders → worse) |
| Inactive: no trade for 6 h+ or < $1k daily volume | 15 | Hygiene rule |
| Sell pressure: > 1.5 sells per buy in the last hour | 5 | Hygiene rule |
| Mint or freeze authority enabled | 10 | Safety rule |

A rule with missing data scores 0, and the page reports how many points had data. The score is validated out of sample (next section).

## Out-of-sample validation (chronological, no look-ahead)

`launchlens/oos.py` splits the graduations by time. The data-derived thresholds (liquidity bottom fifth, early-trader top fifth) and all evidence are fitted on **Oct 16 – Nov 15** (n = 4,323). The score is then applied unchanged to **Nov 16 – 30** (n = 1,094). Each token is scored only with what was known at the decision point:

- **at graduation**: liquidity at detection, unique traders in 5 min, mint/freeze authority (pool age 0);
- **at 1 hour**: return since the first price at 1 h, liquidity at 1 h, mint/freeze authority (pool age 1 h).

Survival = price above -50% of the first price after graduation. Brackets are 95% Wilson intervals.

| Scored at | Outcome | Band | Calibration (in-sample) | **Test (out-of-sample)** |
|---|---|---|---|---|
| graduation | above -50% at 1 h | Lower | 33.1% [31.3–34.9], n = 2,658 | **36.3% [32.0–40.8], n = 460** |
| graduation | above -50% at 1 h | Elevated | 22.9% [20.9–25.1], n = 1,492 | **26.6% [23.2–30.3], n = 583** |
| graduation | above -50% at snapshot | Lower | 1.7% [1.2–2.2], n = 2,724 | **12.1% [9.5–15.4], n = 478** |
| graduation | above -50% at snapshot | Elevated | 1.4% [0.9–2.2], n = 1,479 | **6.7% [4.9–9.0], n = 586** |
| 1 hour | above -50% at 24 h | Lower | 38.1% [25.0–53.2], n = 42 | **44.4% [18.9–73.3], n = 9** |
| 1 hour | above -50% at 24 h | Elevated | 10.2% [5.8–17.3], n = 108 | **19.2% [8.5–37.9], n = 26** |
| 1 hour | above -50% at 24 h | High | 0.0% [0.0–7.3], n = 49 | **0.0% [0.0–19.4], n = 16** |
| 1 hour | above -50% at snapshot | Lower | 5.2% [3.9–6.8], n = 912 | **21.0% [15.7–27.6], n = 176** |
| 1 hour | above -50% at snapshot | Elevated | 0.9% [0.6–1.4], n = 2,006 | **6.4% [4.6–9.0], n = 482** |
| 1 hour | above -50% at snapshot | High | 0.0% [0.0–0.3], n = 1,115 | **7.3% [5.0–10.5], n = 355** |

What holds and what does not:

- **Holds:** the *Lower* band separates from the rest in the test window at both checkpoints, with non-overlapping intervals for the 1 h outcome (36.3% vs 26.6%) and the snapshot outcome scored at 1 h (21.0% vs 6.4%).
- **Weakens:** scored at 1 h, *High* and *Elevated* are **not** separated at the snapshot in the test window (7.3% vs 6.4%); in-sample they were (0.0% vs 0.9%). AUC (score vs survival at the snapshot, scored at 1 h) drops from 0.80 in-sample to 0.62 out of sample. At graduation the score is weak in both windows (AUC about 0.56 for the 1 h outcome).
- **Small samples:** the 24 h outcome exists only for the random hourly-candle sample (51 test tokens scored at 1 h), so those intervals are wide.
- **Snapshot ages differ:** the CoinGecko snapshot (Dec 2) caught test tokens at 2–16 days and calibration tokens at 16–46 days, so base rates differ (9.3% vs 1.6%); compare bands within a window, not across.
- **Not fully blind:** point values, the -50% / -90% cut-offs and the band boundaries were set on Dec 2 while looking at the full dataset. Only the fitted thresholds are strictly out of sample.

## Findings (snapshot Dec 2, 2026)

Every figure is written to `docs/data/summary.json` by the build.

- **Cohort:** all 5,417 graduations (Oct 16 – Nov 30, 2026) were sent to `/tokens/multi`; CoinGecko returned 5,267 (97%). No sampling was needed. Snapshot taken Dec 2, 2026 00:22 UTC, median token age 27 days.
- One hour after graduating, **29.7%** of tokens are above -50% of their first price (n = 5,193).
- Today, only **3.1%** are above -50%, **0.6%** are at 2x or more, and **44.7%** have no quoted price at all (no recent trades). Median return: -97%.
- Older weeks fade further: about 1% of the mid-October graduations are above -50% today, versus 10% of the Nov 23–29 graduations (14% of the 76 from Nov 30).
- Out of sample (Nov 16 – 30 graduations, thresholds fitted on Oct 16 – Nov 15): scored at graduation, *Lower* tokens stayed above -50% at 1 h 36.3% of the time vs 26.6% for *Elevated*; scored at 1 h, 21.0% of *Lower* tokens were above -50% at the snapshot vs 6.4% *Elevated* and 7.3% *High*. Details and the parts that weaken are in the section above.

## Limitations

- **Survivorship and selection**: the history covers graduated tokens only, Oct 16 – Nov 30 2026, mostly pump.fun. Base rates may not transfer to other launchpads or market regimes.
- **"No quoted price" is treated as dead.** CoinGecko omits a price for tokens without recent trades. LaunchLens counts those as down 90%+, which could overstate losses for a few illiquid tokens.
- **USD vs SOL**: "today" returns are in USD from the first USD price after graduation. SOL's own move over the period is not removed.
- **Live features are approximations of the historical ones.** For example, current liquidity is compared with liquidity at graduation, and the hype rule only applies in the first 30 minutes.
- **First traded price** comes from the dataset when the token is in it. Otherwise it is the open of the first OHLCV candle, available only when the pool's history fits the OHLCV window.
- The validation test window is two weeks (1,094 tokens) and the 24 h outcome is known for only 262 tokens in total, so some band figures rest on small samples (see the intervals).
- **Trending today** compares tokens that are often weeks or months old with a dataset of fresh graduations; the base rate by age covers ages up to about 46 days, and it describes launchpad graduations, not every trending token.
- **Liquidity is the pool reserve as CoinGecko reports it.** Some very high-volume pools report a reserve of almost $0 (drained pools or wash-traded volume); LaunchLens shows the number as reported.
- **Public API mode is slow.** Without a key the free on-chain API allows only a few calls per minute and returns many HTTP 429s; LaunchLens backs off and caches. The committed Dec 7 build used public mode: 141 calls for 20 live token pages (12 watchlist + 8 trending), with 68 HTTP 429 back-offs along the way.
- Nothing here is a recommendation to buy or sell.

## Project layout

```
launchlens/      Python package (stdlib only)
data/            memelaunch_v1.csv.gz (prior dataset), DATA_DICTIONARY.md, cohort_snapshot.csv.gz (new, from CoinGecko)
docs/            built report: index.html, tokens/<mint>.html, data/summary.json
tests/           offline unit tests
VIDEO_SCRIPT.md  3-minute demo script
```

## License

Code: MIT (see `LICENSE`). Dataset: CC BY 4.0 (see `data/LICENSE-DATA.md`). Market data © CoinGecko, used under the CoinGecko API terms, with attribution.
