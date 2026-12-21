#!/usr/bin/env python3
"""TailWatch — Solana long-tail screener on CoinGecko API.

Fresh code for Long Tail (CoinGecko + Superteam), track Analytics/Data/Media
(also fits AI Agents: --brief emits an agent-ready JSON brief).
Stdlib only. Live mode needs COINGECKO_API_KEY (free Analyst claim for
registered builders); --demo runs offline on a labelled fixture.
Solana usage: optional mint verification via public Solana JSON-RPC
(getAccountInfo) for watchlist mints — no key, read-only.
Race Update #2 (Dec 2026): --onchain adds an RPC-first on-chain check
(mint/freeze authority + largest-account share via getTokenLargestAccounts),
keyless, plus an optional Solscan Pro API call behind SOLSCAN_API_KEY.
On Solscan's official endpoint overview only the Chain/Network Analytics
endpoints are marked Free for the free Level 1 key; token endpoints are
not, so the Solscan call is best-effort and its result (including a
401/403) is reported as-is. No paid plan is required or assumed.
"""
import argparse, json, os, sys, time, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CG_BASE = os.environ.get("COINGECKO_BASE", "https://api.coingecko.com/api/v3")
SOLANA_RPC = os.environ.get("SOLANA_RPC", "https://api.mainnet-beta.solana.com")
SOLSCAN_BASE = os.environ.get("SOLSCAN_BASE", "https://pro-api.solscan.io/v2.0")

def http_json(url, headers=None, payload=None, timeout=20):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={
        "Accept": "application/json", "User-Agent": "TailWatch/1.0",
        **({"Content-Type": "application/json"} if data else {}), **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())

def cg_headers(key):
    # Demo keys start with CG- and use x-cg-demo-api-key on api.coingecko.com;
    # Analyst/Pro keys use x-cg-pro-api-key. Send both-safe: pick by env flag.
    if os.environ.get("COINGECKO_PLAN", "demo") == "pro":
        return {"x-cg-pro-api-key": key}
    return {"x-cg-demo-api-key": key}

def fetch_markets(key=None, pages=2, per_page=100):
    # Key optional: /coins/markets also answers on the public endpoint
    # (lower rate limit). With a key we send it for the higher Demo/Analyst
    # limit; without one the live run still works instead of dying.
    rows = []
    for p in range(1, pages + 1):
        url = (f"{CG_BASE}/coins/markets?vs_currency=usd&category=solana-ecosystem"
               f"&order=market_cap_desc&per_page={per_page}&page={p}"
               f"&price_change_percentage=1h,24h,7d")
        rows += http_json(url, cg_headers(key) if key else None)
    return rows

def turnover(c):
    mc = c.get("market_cap") or 0
    return (c.get("total_volume") or 0) / mc if mc else 0.0

def momentum(c):
    g = lambda k: c.get(k) or 0.0
    return round(0.2 * g("price_change_percentage_1h_in_currency")
                 + 0.5 * g("price_change_percentage_24h_in_currency")
                 + 0.3 * g("price_change_percentage_7d_in_currency"), 2)

def screen(coins, min_mcap=100_000, max_rank=None):
    """Long tail = beyond the majors: drop top-10 by mcap in the set,
    keep liquid-enough names, rank by momentum x turnover quality."""
    ranked = sorted(coins, key=lambda c: -(c.get("market_cap") or 0))
    tail = [c for c in ranked[10:] if (c.get("market_cap") or 0) >= min_mcap]
    if max_rank:
        tail = [c for c in tail if (c.get("market_cap_rank") or 10**9) <= max_rank]
    for c in tail:
        c["_turnover"] = round(turnover(c), 4)
        c["_momentum"] = momentum(c)
        c["_score"] = round(c["_momentum"] * min(1.0, c["_turnover"] * 2), 2)
    return sorted(tail, key=lambda c: -c["_score"])

def rpc_call(method, params, rpc_url=None, retries=4):
    """One Solana JSON-RPC call with backoff on 429/5xx + endpoint fallback.

    The public RPC rate-limits hard — HTTP 429 is routine, and
    getTokenLargestAccounts (an expensive method) is throttled harder
    than getAccountInfo — so a bare single-shot call fails often.
    Retrying with backoff, then falling through to any endpoints in
    SOLANA_RPC_FALLBACKS (comma-separated), is what makes the keyless
    path usable. Raises the last error after all endpoints/retries.
    """
    payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    urls = [rpc_url or SOLANA_RPC] + [
        u.strip() for u in os.environ.get("SOLANA_RPC_FALLBACKS", "").split(",")
        if u.strip()]
    last = None
    for url in urls:
        for attempt in range(retries):
            try:
                return http_json(url, payload=payload)
            except urllib.error.HTTPError as e:
                last = e
                if e.code not in (429, 502, 503, 504):
                    break  # non-retryable on this endpoint: try next URL
            except Exception as e:  # timeouts / connection resets: retry too
                last = e
            if attempt < retries - 1:
                time.sleep(2 ** attempt * 2)  # 2s, 4s, 8s
    raise last

def parse_mint_info(value):
    """Extract mint facts from a jsonParsed getAccountInfo value.

    Returns authority status (null authority = revoked), supply and
    decimals. Works for spl-token and spl-token-2022 parsed mints,
    which share these field names. Missing/unparsed data yields
    Nones rather than raising.
    """
    info = (((value or {}).get("data") or {}).get("parsed") or {}).get("info") or {}
    mint_auth = info.get("mintAuthority")
    freeze_auth = info.get("freezeAuthority")
    supply_raw = None
    if info.get("supply") is not None:
        try:
            supply_raw = int(info["supply"])
        except (TypeError, ValueError):
            supply_raw = None
    decimals = info.get("decimals")
    supply_ui = (supply_raw / 10 ** decimals
                 if supply_raw is not None and isinstance(decimals, int) else None)
    return {"mint_authority": mint_auth,
            "mint_authority_revoked": mint_auth is None and "mintAuthority" in info,
            "freeze_authority": freeze_auth,
            "freeze_authority_revoked": freeze_auth is None and "freezeAuthority" in info,
            "supply_raw": supply_raw, "decimals": decimals,
            "supply_ui": supply_ui,
            "is_initialized": info.get("isInitialized")}

def largest_account_shares(largest, supply_raw):
    """Top-1/5/10 share of supply held by the largest token accounts.

    Honest label: these are token *accounts*, not unique holders —
    pool vaults and exchange wallets can sit in the top 10, so callers
    must say "largest-account share", never unqualified "holder
    concentration". Amounts are raw (smallest-unit) strings.
    """
    rows = []
    for a in largest or []:
        try:
            amt = int(a.get("amount"))
        except (TypeError, ValueError):
            continue
        rows.append({"address": a.get("address"), "amount_raw": amt,
                     "ui_amount": a.get("uiAmount")})
    rows.sort(key=lambda r: -r["amount_raw"])
    def share(n):
        if not supply_raw:
            return None
        return round(sum(r["amount_raw"] for r in rows[:n]) / supply_raw, 6)
    return {"largest_accounts": rows[:10],
            "largest_account_share_top1": share(1),
            "largest_account_share_top5": share(5),
            "largest_account_share_top10": share(10),
            "largest_account_share_label": (
                "largest-account share of supply (token accounts, "
                "incl. possible pool/exchange vaults — not unique holders)")}

def solscan_token_check(mint, key=None):
    """Optional Solscan Pro API v2.0 token/meta call (best-effort).

    Only attempted when a key is supplied. A 401/403 is a real,
    reportable result — it means the free tier does not open this
    endpoint — never a fatal error, and never a reason to buy a plan.
    """
    if not key:
        return {"attempted": False, "available": False,
                "note": "SOLSCAN_API_KEY not set — Solscan call skipped; "
                        "RPC-first check carries the result"}
    url = f"{SOLSCAN_BASE}/token/meta?address={mint}"
    try:
        r = http_json(url, headers={"token": key})
        return {"attempted": True, "available": True,
                "endpoint": "token/meta", "data": r.get("data", r)}
    except urllib.error.HTTPError as e:
        return {"attempted": True, "available": False, "status": e.code,
                "endpoint": "token/meta",
                "note": f"Solscan token/meta returned HTTP {e.code} — "
                        "free tier does not open this endpoint "
                        "(recorded as-is; no paid plan purchased)"}
    except Exception as e:
        return {"attempted": True, "available": False,
                "endpoint": "token/meta", "error": str(e)}

def onchain_check(mint, solscan_key=None, rpc_url=None):
    """RPC-first on-chain check for one mint (keyless, best-effort).

    getAccountInfo jsonParsed gives mint/freeze authority + supply;
    getTokenLargestAccounts gives the largest-account share signal.
    Network failure degrades to exists=None + recorded errors, never
    fatal — same contract as verify_mint. The optional Solscan call
    rides along behind SOLSCAN_API_KEY (or solscan_key) and reports
    its own availability separately.
    """
    out = {"mint": mint, "exists": None, "owner": None, "lamports": None,
           "slot": None, "errors": []}
    try:
        r = rpc_call("getAccountInfo", [mint, {"encoding": "jsonParsed"}],
                     rpc_url=rpc_url)
        if r.get("error"):
            out["errors"].append(f"getAccountInfo: {r['error']}")
            return out
        result = r.get("result") or {}
        out["slot"] = (result.get("context") or {}).get("slot")
        v = result.get("value")
        out["exists"] = v is not None
        if v is None:
            out["solscan"] = solscan_token_check(
                mint, solscan_key if solscan_key is not None
                else os.environ.get("SOLSCAN_API_KEY"))
            return out
        out["owner"] = v.get("owner")
        out["lamports"] = v.get("lamports")
        out.update(parse_mint_info(v))
    except Exception as e:
        out["errors"].append(f"getAccountInfo: {e}")
        out["solscan"] = solscan_token_check(
            mint, solscan_key if solscan_key is not None
            else os.environ.get("SOLSCAN_API_KEY"))
        return out
    try:
        r = rpc_call("getTokenLargestAccounts", [mint], rpc_url=rpc_url)
        if r.get("error"):
            out["errors"].append(f"getTokenLargestAccounts: {r['error']}")
        else:
            largest = (r.get("result") or {}).get("value") or []
            out.update(largest_account_shares(largest, out.get("supply_raw")))
    except Exception as e:
        out["errors"].append(f"getTokenLargestAccounts: {e}")
    out["solscan"] = solscan_token_check(
        mint, solscan_key if solscan_key is not None
        else os.environ.get("SOLSCAN_API_KEY"))
    return out

def verify_mint(mint):
    """Read-only Solana check: does this mint account exist on mainnet?"""
    try:
        r = http_json(SOLANA_RPC, payload={"jsonrpc": "2.0", "id": 1,
                      "method": "getAccountInfo",
                      "params": [mint, {"encoding": "base64"}]})
        v = (r.get("result") or {}).get("value")
        return {"mint": mint, "exists": v is not None,
                "owner": (v or {}).get("owner"), "lamports": (v or {}).get("lamports")}
    except Exception as e:  # network is best-effort, never fatal
        return {"mint": mint, "exists": None, "error": str(e)}

def brief(rows, source):
    top = rows[:10]
    return {"tool": "TailWatch", "source": source,
            "universe": "CoinGecko category=solana-ecosystem, long tail (ex top-10)",
            "top": [{"symbol": c["symbol"].upper(), "name": c["name"],
                     "price_usd": c.get("current_price"),
                     "change_24h_pct": c.get("price_change_percentage_24h_in_currency"),
                     "turnover": c["_turnover"], "momentum": c["_momentum"],
                     "score": c["_score"]} for c in top],
            "note": "Score = momentum discounted by thin turnover. Not financial advice."}

def render_html(b):
    trs = "".join(
        f"<tr><td>{i+1}</td><td><b>{t['symbol']}</b> {t['name']}</td>"
        f"<td>${t['price_usd']}</td><td>{t['change_24h_pct']}%</td>"
        f"<td>{t['turnover']}</td><td>{t['momentum']}</td><td>{t['score']}</td></tr>"
        for i, t in enumerate(b["top"]))
    return f"""<!doctype html><meta charset=utf-8><title>TailWatch</title>
<style>body{{font-family:system-ui;margin:2rem;background:#0b0f14;color:#e6edf3}}
table{{border-collapse:collapse}}td,th{{padding:.4rem .8rem;border-bottom:1px solid #26313d}}</style>
<h1>TailWatch — Solana long tail</h1><p>{b['universe']}<br>Source: {b['source']}</p>
<table><tr><th>#</th><th>Token</th><th>Price</th><th>24h</th><th>Turnover</th><th>Momentum</th><th>Score</th></tr>{trs}</table>
<p>{b['note']} Data by CoinGecko.</p>"""

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="offline fixture (labelled demo data)")
    ap.add_argument("--mint", action="append", default=[], help="Solana mint to verify (repeatable)")
    ap.add_argument("--onchain", action="append", default=[],
                    help="Solana mint for the RPC-first on-chain check "
                         "(authority + largest-account share; repeatable). "
                         "Optional Solscan call runs when SOLSCAN_API_KEY is set")
    ap.add_argument("--min-mcap", type=float, default=100_000)
    a = ap.parse_args(argv)
    if a.demo:
        coins = json.loads((ROOT / "examples/sample_markets.json").read_text())
        source = "DEMO fixture (not live data)"
    else:
        key = os.environ.get("COINGECKO_API_KEY")
        coins = fetch_markets(key)
        source = ("CoinGecko API live: /coins/markets?category=solana-ecosystem"
                  + ("" if key else " (public endpoint, no key)"))
    rows = screen(coins, min_mcap=a.min_mcap)
    b = brief(rows, source)
    if a.mint:
        b["mint_checks"] = [verify_mint(m) for m in a.mint]
    if a.onchain:
        b["onchain_checks"] = [onchain_check(m) for m in a.onchain]
    out = ROOT / "output"; out.mkdir(exist_ok=True)
    (out / "brief.json").write_text(json.dumps(b, indent=2))
    (out / "dashboard.html").write_text(render_html(b))
    print(json.dumps(b, indent=2))
    print(f"\nWrote {out/'brief.json'} and {out/'dashboard.html'}", file=sys.stderr)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
