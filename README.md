# TailWatch — Solana Long-Tail Screener (CoinGecko API)

Built fresh Dec 2026 for **Long Tail: a CoinGecko API Hackathon on Solana**
(Superteam Earn), track **Analytics, Data & Media** (the JSON brief also fits
AI Agents). Build window 1–15 Dec 2026; submissions close **15 Dec 2026
23:59 UTC = 16 Dec 06:59 WIB**; results 22 Dec.

## What it does
The majors are priced in. TailWatch screens the *rest* of the Solana
ecosystem: it pulls CoinGecko's `solana-ecosystem` category, drops the
top-10 by market cap, filters dust (<$100k mcap), and ranks the long tail by
**momentum discounted by thin turnover** — a pump on no volume scores lower
than a sustained move with real trading behind it. Output: an agent-ready
JSON brief + a static dashboard. Optional `--mint` verifies a Solana mint
exists on mainnet via public JSON-RPC (read-only, no key).

## Run
```bash
python3 src/tailwatch.py --demo                 # offline, labelled fixture
python3 src/tailwatch.py                        # live, public endpoint (no key)
COINGECKO_API_KEY=... python3 src/tailwatch.py  # live with key, higher limit (Analyst: COINGECKO_PLAN=pro)
python3 src/tailwatch.py --demo --mint <SOLANA_MINT>
python3 src/tailwatch.py --onchain <SOLANA_MINT>   # RPC-first on-chain check
SOLSCAN_API_KEY=... python3 src/tailwatch.py --onchain <SOLANA_MINT>
python3 -m unittest discover -s tests -v
```
Stdlib only, Python 3.10+. Registered builders claim free Analyst access via
the form linked on the hackathon page (form runs through ~12 Dec 23:59 UTC).

## CoinGecko API role
`GET /coins/markets?vs_currency=usd&category=solana-ecosystem&price_change_percentage=1h,24h,7d`
— price, mcap, volume, 1h/24h/7d change for the whole Solana universe in
2 calls. Data credited to CoinGecko in the dashboard.

## Solana usage
Universe is Solana-ecosystem tokens; `--mint` checks mint accounts on Solana
mainnet via `getAccountInfo`. No transactions, no custody, read-only.

## On-chain check (Race Update #2, Dec 2026)
`--onchain <MINT>` runs an RPC-first, keyless check per mint:

- `getAccountInfo` with `jsonParsed` → mint/freeze authority (null =
  revoked), supply, decimals.
- `getTokenLargestAccounts` → top-1/5/10 **largest-account share** of
  supply. These are token accounts, not unique holders — pool vaults
  and exchange wallets can sit in the top 10, so the output labels it
  "largest-account share", never unqualified "holder concentration".
- Public-RPC calls retry with backoff on HTTP 429/5xx; any failure is
  recorded in `errors` and never fatal (same best-effort contract as
  `--mint`).

Optional Solscan: with `SOLSCAN_API_KEY` set, the check also calls
Solscan Pro API v2.0 `token/meta` and reports the outcome as-is. On
Solscan's official endpoint overview only the Chain/Network Analytics
endpoints are marked Free for the free Level 1 key — token endpoints
are not — so a 401/403 there is a real, reported result, not an error
to hide. Without a key the Solscan call is skipped and the RPC check
carries the result. `SOLANA_RPC` and `SOLSCAN_BASE` env vars override
the endpoints.

MIT. Not financial advice.
