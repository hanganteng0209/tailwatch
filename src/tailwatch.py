#!/usr/bin/env python3
"""TailWatch — Solana long-tail screener on CoinGecko API.

Fresh code for Long Tail (CoinGecko + Superteam), track Analytics/Data/Media
(also fits AI Agents: --brief emits an agent-ready JSON brief).
Stdlib only. Live mode needs COINGECKO_API_KEY (free Analyst claim for
registered builders); --demo runs offline on a labelled fixture.
Solana usage: optional mint verification via public Solana JSON-RPC
(getAccountInfo) for watchlist mints — no key, read-only.
"""
import argparse, json, os, sys, urllib.request, urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CG_BASE = os.environ.get("COINGECKO_BASE", "https://api.coingecko.com/api/v3")
SOLANA_RPC = os.environ.get("SOLANA_RPC", "https://api.mainnet-beta.solana.com")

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
    out = ROOT / "output"; out.mkdir(exist_ok=True)
    (out / "brief.json").write_text(json.dumps(b, indent=2))
    (out / "dashboard.html").write_text(render_html(b))
    print(json.dumps(b, indent=2))
    print(f"\nWrote {out/'brief.json'} and {out/'dashboard.html'}", file=sys.stderr)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
