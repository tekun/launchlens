# LaunchLens

**Survival & risk context for new Solana long-tail tokens, built on the CoinGecko on-chain API.**

Hundreds of Solana tokens "graduate" from launchpads like pump.fun into AMM pools every day. At that moment a buyer sees a price, a liquidity number and a chart a few minutes long. They do not see the base rate: what usually happens to tokens in exactly this situation.

LaunchLens puts that base rate next to every new token. It joins a 5,417-token history of pump.fun-era graduations with live CoinGecko on-chain data and produces:

1. **A "where are they now" study.** Every token in the history is re-priced with CoinGecko weeks after graduating, so the outcome curve extends from 1 hour to 46 days.
2. **A transparent risk-context score (0–100)** for any Solana token. It is a sum of seven named rules, and each rule shows the evidence behind it, computed from the data. It is not a black-box model and not financial advice.
3. **A static report**: one dashboard file plus one page per checked token, with SVG charts. It works offline and needs no backend, wallet or JS libraries.

> Data provided by [CoinGecko](https://www.coingecko.com/en/api). LaunchLens gives historical context, **not financial advice**.

**Live report:** https://tekun.github.io/launchlens/ (static build from Dec 2, 2026, served by GitHub Pages from `docs/`).

![Dashboard](docs/screenshots/dashboard.png)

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
| Transparent risk-context score + back-test | `launchlens/score.py` |
| Static dashboard and per-token pages (inline SVG) | `launchlens/render.py`, `docs/` |
| CLI, tests, docs, video script | `launchlens/__main__.py`, `tests/`, `VIDEO_SCRIPT.md` |

## Quick start (Python 3.9+, standard library only)

```bash
git clone <this repo> && cd launchlens
cp .env.example .env            # optional: add COINGECKO_API_KEY (never commit it)
export COINGECKO_API_KEY=...    # optional; PowerShell: $env:COINGECKO_API_KEY="..."

python -m launchlens check <SOLANA_MINT>     # risk context in the terminal
python -m launchlens cohort                  # re-measure all 5,417 dataset tokens (~181 calls)
python -m launchlens build                   # discover live graduations, score them, write docs/
python -m launchlens build --mint <MINT>     # also include a specific token
python -m launchlens build --offline         # rebuild from cached responses only (no network)
python -m unittest discover -s tests         # offline tests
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

A rule with missing data scores 0, and the page reports how many points had data. The dashboard back-tests the rules on the dataset at two checkpoints (at graduation and at 1 h). Each band is compared with survival at 1 h, at 24 h and today. The back-test is in-sample, so treat it as a sanity check.

## Findings (snapshot Dec 2, 2026)

Every figure is written to `docs/data/summary.json` by the build.

- **Cohort:** all 5,417 graduations (Oct 16 – Nov 30, 2026) were sent to `/tokens/multi`; CoinGecko returned 5,267 (97%). No sampling was needed. Snapshot taken Dec 2, 2026 00:22 UTC, median token age 27 days.
- One hour after graduating, **29.7%** of tokens are above -50% of their first price (n = 5,193).
- Today, only **3.1%** are above -50%, **0.6%** are at 2x or more, and **44.7%** have no quoted price at all (no recent trades). Median return: -97%.
- Older weeks fade further: 1% of the mid-October graduations are above -50% today, versus 14% of the last week of November.
- Score back-test at 1 h (in-sample): tokens in the *Lower* band were above -50% a day later 38.9% of the time (n = 54), *Elevated* 11.5% (n = 131), *High* 0% (n = 65). At graduation, *Lower* vs *Elevated*: 33.2% vs 23.4% survive the first hour.

## Limitations

- **Survivorship and selection**: the history covers graduated tokens only, Oct 16 – Nov 30 2026, mostly pump.fun. Base rates may not transfer to other launchpads or market regimes.
- **"No quoted price" is treated as dead.** CoinGecko omits a price for tokens without recent trades. LaunchLens counts those as down 90%+, which could overstate losses for a few illiquid tokens.
- **USD vs SOL**: "today" returns are in USD from the first USD price after graduation. SOL's own move over the period is not removed.
- **Live features are approximations of the historical ones.** For example, current liquidity is compared with liquidity at graduation, and the hype rule only applies in the first 30 minutes.
- **First traded price** comes from the dataset when the token is in it. Otherwise it is the open of the first OHLCV candle, available only when the pool's history fits the OHLCV window.
- The back-test uses thresholds fitted on the same data (in-sample), and the 24 h outcome is known for only 262 tokens, so the 24 h band figures rest on small samples.
- **Liquidity is the pool reserve as CoinGecko reports it.** Some very high-volume pools report a reserve of almost $0 (drained pools or wash-traded volume); LaunchLens shows the number as reported.
- **Public API mode is slow.** Without a key the free on-chain API allows only a few calls per minute and returns many HTTP 429s; LaunchLens backs off and caches. The committed build used public mode (27 calls for 11 live token pages after caching).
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
