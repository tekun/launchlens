"""Thin client for the CoinGecko on-chain DEX API (GeckoTerminal), with a sqlite cache.

Key handling (never hard-code or commit a key):
  COINGECKO_API_KEY   your key. If unset, the free public on-chain API is used.
  COINGECKO_API_PLAN  "pro" (default when a key is set; Analyst/Lite/Pro plans) or "demo".

Endpoints used (all under the `solana` network):
  /networks/solana/tokens/multi/{addresses}      batch token snapshot (<=30 per call)
  /networks/solana/tokens/{address}/info         holders, authorities, GT score, launchpad info
  /networks/solana/tokens/{address}/pools        pools for a token
  /networks/solana/pools/{pool}                  pool snapshot (liquidity, volume, txns)
  /networks/solana/pools/{pool}/ohlcv/{tf}       OHLCV candles
  /networks/solana/new_pools                      newest pools, filtered to PumpSwap (discovery)
  /networks/solana/dexes/pumpswap/pools          most-traded graduated pump.fun pools (discovery)
  /networks/solana/trending_pools                 pools trending on CoinGecko / GeckoTerminal today
Plus the CoinGecko core API /simple/price for the SOL/USD reference.

Data provided by CoinGecko (https://www.coingecko.com).
"""
import json
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request

PUBLIC_ONCHAIN = "https://api.geckoterminal.com/api/v2"
PRO_ROOT = "https://pro-api.coingecko.com/api/v3"
DEMO_ROOT = "https://api.coingecko.com/api/v3"
USER_AGENT = "launchlens/0.1 (+open-source analytics)"


class CoinGecko:
    def __init__(self, cache_path="cache/launchlens.db", min_interval=None, verbose=True):
        self.key = os.environ.get("COINGECKO_API_KEY", "").strip()
        plan = os.environ.get("COINGECKO_API_PLAN", "pro").strip().lower()
        if self.key:
            root = PRO_ROOT if plan != "demo" else DEMO_ROOT
            self.onchain_root = root + "/onchain"
            self.core_root = root
            self.headers = {("x-cg-demo-api-key" if plan == "demo" else "x-cg-pro-api-key"): self.key}
            self.mode = "coingecko-" + ("demo" if plan == "demo" else "pro")
            default_gap = 2.1 if plan == "demo" else 0.25
        else:
            self.onchain_root = PUBLIC_ONCHAIN
            self.core_root = DEMO_ROOT
            self.headers = {}
            self.mode = "public"
            default_gap = 2.4  # public on-chain API allows ~30 calls/min; stay under it
        self.min_interval = default_gap if min_interval is None else min_interval
        self.verbose = verbose
        self._last = 0.0
        self.calls = 0
        self.offline = False  # True: answer only from the sqlite cache, never call the API
        os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
        self.db = sqlite3.connect(cache_path)
        self.db.execute("create table if not exists http_cache(path text primary key, "
                        "fetched_ts real, status int, body text)")

    # -- low level -------------------------------------------------------
    def _get(self, url, headers, tries=6):
        delay = 8
        for _ in range(tries):
            wait = self.min_interval - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            self.calls += 1
            req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                       "User-Agent": USER_AGENT, **headers})
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return 200, json.load(r)
            except urllib.error.HTTPError as e:
                if e.code == 429 or e.code >= 500:
                    if self.verbose:
                        print(f"  HTTP {e.code}, backing off {delay}s")
                    time.sleep(delay)
                    delay = min(delay * 2, 120)
                    continue
                return e.code, None
            except Exception as e:  # network hiccup
                if self.verbose:
                    print(f"  network error {e!r}, retry in {delay}s")
                time.sleep(delay)
                delay = min(delay * 2, 120)
        return -1, None

    def get(self, path, params=None, ttl=600, core=False):
        """GET `path` (relative to the on-chain root, or core root if core=True).
        Responses are cached in sqlite for `ttl` seconds (ttl=None: forever)."""
        qs = ("?" + urllib.parse.urlencode(params)) if params else ""
        key = ("core:" if core else "onchain:") + path + qs
        row = self.db.execute("select fetched_ts, status, body from http_cache where path=?",
                              (key,)).fetchone()
        if row and row[1] == 200 and (ttl is None or time.time() - row[0] < ttl):
            return json.loads(row[2])
        if self.offline:
            return json.loads(row[2]) if row and row[1] == 200 else None
        root = self.core_root if core else self.onchain_root
        status, body = self._get(root + path + qs, self.headers)
        if status == 200:
            self.db.execute("insert or replace into http_cache values (?,?,?,?)",
                            (key, time.time(), status, json.dumps(body, separators=(",", ":"))))
            self.db.commit()
            return body
        if row and row[1] == 200:  # stale but better than nothing
            return json.loads(row[2])
        if self.verbose:
            print(f"  GET {path} -> {status}")
        return None

    # -- endpoints -------------------------------------------------------
    def tokens_multi(self, addresses, ttl=None):
        return self.get("/networks/solana/tokens/multi/" + ",".join(addresses), ttl=ttl)

    def token_info(self, address, ttl=3600):
        return self.get(f"/networks/solana/tokens/{address}/info", ttl=ttl)

    def token_pools(self, address, ttl=600):
        return self.get(f"/networks/solana/tokens/{address}/pools", ttl=ttl)

    def pool(self, pool, ttl=300):
        return self.get(f"/networks/solana/pools/{pool}", ttl=ttl)

    def ohlcv(self, pool, timeframe="minute", aggregate=1, limit=1000, before=None, ttl=300):
        p = {"aggregate": aggregate, "limit": limit, "currency": "usd"}
        if before:
            p["before_timestamp"] = int(before)
        return self.get(f"/networks/solana/pools/{pool}/ohlcv/{timeframe}", p, ttl=ttl)

    def dex_pools(self, dex="pumpswap", sort="h24_volume_usd_desc", page=1, ttl=600):
        return self.get(f"/networks/solana/dexes/{dex}/pools", {"sort": sort, "page": page}, ttl=ttl)

    def new_pools(self, page=1, ttl=300):
        return self.get("/networks/solana/new_pools", {"page": page}, ttl=ttl)

    def trending_pools(self, page=1, ttl=900):
        return self.get("/networks/solana/trending_pools", {"page": page}, ttl=ttl)

    def sol_price(self, ttl=600):
        body = self.get("/simple/price", {"ids": "solana", "vs_currencies": "usd"}, ttl=ttl, core=True)
        try:
            return float(body["solana"]["usd"])
        except (TypeError, KeyError, ValueError):
            return None


def fnum(x):
    """Parse a numeric API field (strings, None) to float or None."""
    if x is None or x == "":
        return None
    try:
        return float(x)
    except (TypeError, ValueError):
        return None
