# LaunchLens: 3-minute demo video script

Target length 2:50–3:00, about 380 spoken words. Record the screen at 1080p with a voice-over.
Keep the "Data provided by CoinGecko" footer visible at least once, and never show an API key or `.env`.

Numbers come from the Dec 7, 2026 build: `docs/data/summary.json` (`headline`, `validation`) and the cohort snapshot of Dec 2.
If you rebuild the cohort, update them so the screen and the voice-over match.

| Time | Screen | Voice-over |
|---|---|---|
| 0:00–0:25 | Dashboard hero tiles (`docs/index.html`): 29.7%, 3.1%, 44.7% | "Every day hundreds of Solana tokens graduate from pump.fun. We followed 5,417 of them with the CoinGecko on-chain API. One hour after graduating, 29.7% are still above minus 50%. A month later, 3.1%. The median token is down 97%, and almost half have no quoted price at all." |
| 0:25–1:05 | Stacked outcome bars (5 min → today), then "Still alive, by graduation week", then the "first hour" table | "This is the fate curve, from five minutes to six weeks. The dataset covers the first day; CoinGecko's tokens-multi endpoint re-priced every token weeks later, thirty mints per call. Older weeks fade further: about one percent of mid-October graduations are still above minus 50%, versus ten percent of the week of November 23. Two contrasts stand out. Tokens down 90% at one hour almost never come back. And the hype people chase, lots of traders in the first five minutes, predicts a worse first hour, not a better one." |
| 1:05–1:50 | A survivor token page vs a dead token page (rules table), then terminal: `python -m launchlens check <MINT>` | "So LaunchLens turns those base rates into a risk-context score from zero to a hundred. It is seven named rules, and each one shows its points and the evidence behind it. Here is a survivor, and here is a token that died. And you can check any Solana token today: one command, no API key. It pulls the pools, the token info with mint and freeze authority, and the price candles, then prints the score and the base rate for a token of that age." |
| 1:50–2:30 | "Trending today" panel, then "Does the risk score hold up out of sample?" charts | "The same check runs on what is trending on Solana right now, from the trending-pools endpoint. And we tested the score honestly. We fitted it on graduations up to November 15 and applied it unchanged to the last two weeks, using only what was known at that moment. At graduation, the Lower band kept its edge: 36% versus 27% survived the first hour. Scored at one hour, Lower tokens were above minus 50% at the snapshot 21% of the time, versus 6% for Elevated. But High and Elevated were no longer separated, and we say so on the page." |
| 2:30–2:50 | Terminal: `git clone`, `python -m launchlens build --offline`, `python -m unittest` | "Everything runs from the README. Clone it, run it with Python's standard library, with or without a CoinGecko key. It caches every response and rebuilds offline. The output is static HTML on GitHub Pages." |
| 2:50–3:00 | Dashboard footer with attribution and disclaimer | "LaunchLens: the base rate every Solana launch is missing, built for the long tail. Context, not advice. Data provided by CoinGecko." |

Checklist:
- On recording day run `python -m launchlens build` (public mode is fine) so the watchlist and Trending today show fresh tokens; if CoinGecko returns repeated HTTP 429, record the committed build instead.
- For the "survivor vs dead" shot, pick one token page with a Lower band and one with High/Extreme from the same build.
- Upload to YouTube (unlisted or public) and paste the link in the Superteam submission.
