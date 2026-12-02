# LaunchLens: 3-minute demo video script

Target length is 2:45. Record the screen at 1080p with a voice-over. Show the "Data provided by CoinGecko" footer at least once on screen.

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:15 | pump.fun / PumpSwap new pools list scrolling | "Every day hundreds of Solana tokens graduate from pump.fun. At that moment you see a price and a five-minute chart. You don't see the base rate: what usually happens next." |
| 0:15–0:35 | `docs/index.html` hero tiles | "LaunchLens adds that base rate. We recorded 5,417 graduations, then re-priced every one of them with the CoinGecko on-chain API. One hour after graduating, only about 30% are above minus 50%. Weeks later (27 days median), it's 3.1%. 44.7% no longer have a quoted price at all." |
| 0:35–1:00 | Stacked bar chart and alive-by-week chart | "This is the first outcome curve we know of that runs from five minutes to six weeks: the dataset covers the first day, and CoinGecko's tokens/multi endpoint fills in the rest, 30 mints per call." |
| 1:00–1:20 | "Does the first hour decide…" table and predictor table | "The first hour mostly decides the next month. Tokens down 90% at one hour almost never come back. And the hype signals people chase, like lots of traders in the first five minutes, predict *worse* outcomes." |
| 1:20–1:55 | Terminal: `python -m launchlens check <mint>`, then the token page | "For any live token, LaunchLens pulls the pool, the token info (mint and freeze authority, holders, GT score) and OHLCV from CoinGecko. It then scores seven transparent rules. Every rule shows its points and the evidence from the data. No black box." |
| 1:55–2:15 | Back-test chart | "Does the score mean anything? We back-tested it on the dataset. At one hour, tokens in the Lower band were above minus 50% a day later 38.9% of the time; in the High band, 0%. Those 24-hour samples are small, 54 and 65 tokens, and the test is in-sample, so it's a sanity check, not proof." |
| 2:15–2:35 | README: How CoinGecko is used, `.env.example`, `--offline` | "It's pure Python standard library: a sqlite cache, works with an Analyst, Demo or no key, and rebuilds offline. The output is static HTML, so it can be hosted anywhere." |
| 2:35–2:45 | Footer with attribution + disclaimer | "LaunchLens: context, not advice. Data provided by CoinGecko. Built on Solana." |

Numbers above come from the Dec 2, 2026 build (`docs/data/summary.json`: headline.alive_now_pct, headline.unpriced_pct, backtest.at_1h). If you rebuild the cohort, update them. Keep the numbers on screen identical to the voice-over.

Checklist:
- Run a fresh `python -m launchlens build` on recording day, so the watchlist shows tokens that graduated minutes earlier.
- Do not show any API key or the `.env` file.
- Upload to YouTube as unlisted or public, and paste the link in the Superteam submission.
