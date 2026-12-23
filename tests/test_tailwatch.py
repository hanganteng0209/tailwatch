import sys, unittest, urllib.error
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import tailwatch as tw

def coin(sym, mc, vol, h1=0, h24=0, d7=0):
    return {"symbol": sym, "name": sym, "current_price": 1, "market_cap": mc,
            "market_cap_rank": 99, "total_volume": vol,
            "price_change_percentage_1h_in_currency": h1,
            "price_change_percentage_24h_in_currency": h24,
            "price_change_percentage_7d_in_currency": d7}

class T(unittest.TestCase):
    def test_momentum_weights(self):
        self.assertEqual(tw.momentum(coin("a", 1, 1, 10, 10, 10)), 10.0)
    def test_thin_turnover_discounted(self):
        coins = [coin(f"m{i}", 10**10 - i, 10**8) for i in range(10)]
        coins += [coin("liquid", 10**7, 5*10**6, 0, 20, 0),
                  coin("thin", 10**7, 10**4, 0, 20, 0)]
        rows = tw.screen(coins)
        self.assertEqual(rows[0]["symbol"], "liquid")
    def test_excludes_majors_and_dust(self):
        coins = [coin(f"m{i}", 10**10 - i, 10**8) for i in range(10)]
        coins += [coin("dust", 10, 10), coin("ok", 10**6, 10**5)]
        syms = [c["symbol"] for c in tw.screen(coins)]
        self.assertEqual(syms, ["ok"])

# --- Race Update #2: on-chain check fixtures (offline, recorded shapes) ---

def mint_value(mint_auth="MintAuth111", freeze_auth=None, supply="1000000", decimals=6):
    return {"owner": "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
            "lamports": 1461600,
            "data": {"program": "spl-token", "parsed": {"type": "mint", "info": {
                "mintAuthority": mint_auth, "freezeAuthority": freeze_auth,
                "supply": supply, "decimals": decimals, "isInitialized": True}}}}

class Onchain(unittest.TestCase):
    def test_parse_mint_info_authorities(self):
        p = tw.parse_mint_info(mint_value())
        self.assertEqual(p["mint_authority"], "MintAuth111")
        self.assertFalse(p["mint_authority_revoked"])
        self.assertTrue(p["freeze_authority_revoked"])  # null = revoked
        self.assertEqual(p["supply_raw"], 1000000)
        self.assertEqual(p["supply_ui"], 1.0)
        p2 = tw.parse_mint_info(mint_value(mint_auth=None, freeze_auth="Freeze111"))
        self.assertTrue(p2["mint_authority_revoked"])
        self.assertFalse(p2["freeze_authority_revoked"])

    def test_largest_account_shares_math(self):
        # supply 1000; accounts 500, 200, 100, 50, then six of 25 = 1000 total
        largest = [{"address": f"a{i}", "amount": str(a), "uiAmount": a / 1e6}
                   for i, a in enumerate([500, 200, 100, 50] + [25] * 6)]
        s = tw.largest_account_shares(largest, 1000)
        self.assertEqual(s["largest_account_share_top1"], 0.5)
        self.assertEqual(s["largest_account_share_top5"], 0.875)
        self.assertEqual(s["largest_account_share_top10"], 1.0)
        self.assertIn("not unique holders", s["largest_account_share_label"])
        # zero/missing supply must not divide by zero
        self.assertIsNone(tw.largest_account_shares(largest, 0)["largest_account_share_top1"])
        self.assertIsNone(tw.largest_account_shares(largest, None)["largest_account_share_top10"])

    def test_onchain_check_offline(self):
        def fake_http(url, headers=None, payload=None, timeout=20):
            if payload["method"] == "getAccountInfo":
                return {"result": {"context": {"slot": 42}, "value": mint_value()}}
            if payload["method"] == "getTokenLargestAccounts":
                return {"result": {"context": {"slot": 42}, "value": [
                    {"address": "big", "amount": "400000", "uiAmount": 0.4},
                    {"address": "small", "amount": "100000", "uiAmount": 0.1}]}}
            raise AssertionError(payload)
        with mock.patch.object(tw, "http_json", fake_http):
            out = tw.onchain_check("SomeMint", solscan_key=None)
        self.assertTrue(out["exists"])
        self.assertEqual(out["slot"], 42)
        self.assertTrue(out["freeze_authority_revoked"])
        self.assertEqual(out["largest_account_share_top1"], 0.4)
        self.assertEqual(out["largest_account_share_top10"], 0.5)
        self.assertEqual(out["errors"], [])
        self.assertFalse(out["solscan"]["attempted"])  # no key -> skipped

    def test_onchain_check_network_failure_not_fatal(self):
        with mock.patch.object(tw, "http_json", side_effect=RuntimeError("boom")), \
             mock.patch.object(tw.time, "sleep", lambda s: None):
            out = tw.onchain_check("SomeMint", solscan_key=None)
        self.assertIsNone(out["exists"])
        self.assertTrue(any("getAccountInfo" in e for e in out["errors"]))

    def test_solscan_403_degrades_honestly(self):
        err = urllib.error.HTTPError("https://pro-api.solscan.io/v2.0/token/meta",
                                     403, "Forbidden", None, None)
        with mock.patch.object(tw, "http_json", side_effect=err):
            out = tw.solscan_token_check("SomeMint", key="free-key")
        self.assertTrue(out["attempted"])
        self.assertFalse(out["available"])
        self.assertEqual(out["status"], 403)
        self.assertIn("no paid plan purchased", out["note"])

if __name__ == "__main__":
    unittest.main()

# --- Race Update #2: Birdeye cross-check fixtures (offline) ---

class Birdeye(unittest.TestCase):
    def test_parse_overview_fields(self):
        o = tw.parse_birdeye_overview({"success": True, "data": {
            "liquidity": 50000, "uniqueWallet24h": 42,
            "vBuy24hUSD": 1000, "vSell24hUSD": 500, "mc": 2000000,
            "holder": 1234, "price": 0.5}})
        self.assertEqual(o["liquidity_usd"], 50000)
        self.assertEqual(o["unique_wallet_24h"], 42)
        self.assertEqual(o["volume_24h_usd"], 1500)  # buy+sell fallback
        self.assertEqual(o["market_cap_usd"], 2000000)
        # missing fields stay None, never invented
        o2 = tw.parse_birdeye_overview({"data": {}})
        self.assertIsNone(o2["liquidity_usd"])
        self.assertIsNone(o2["unique_wallet_24h"])

    def test_verdicts(self):
        thin = {"liquidity_usd": 10000, "unique_wallet_24h": 30,
                "volume_24h_usd": 2000, "market_cap_usd": 1000000}
        self.assertEqual(tw.birdeye_verdict(0.01, thin)["verdict"],
                         "confirms_thin")
        liquid = {"liquidity_usd": 400000, "unique_wallet_24h": 5000,
                  "volume_24h_usd": 300000, "market_cap_usd": 1000000}
        v = tw.birdeye_verdict(0.30, liquid)
        self.assertEqual(v["verdict"], "confirms_liquid")
        self.assertEqual(v["liquidity_to_mcap"], 0.4)
        self.assertEqual(v["birdeye_volume_turnover"], 0.3)
        # CoinGecko says liquid, Birdeye says thin -> disagreement kept
        self.assertEqual(tw.birdeye_verdict(0.30, thin)["verdict"],
                         "disagrees")
        empty = {"liquidity_usd": None, "unique_wallet_24h": None,
                 "volume_24h_usd": None, "market_cap_usd": None}
        self.assertEqual(tw.birdeye_verdict(0.01, empty)["verdict"],
                         "insufficient_data")

    def test_no_key_skips_without_network(self):
        rows = [{"symbol": "abc", "name": "ABC", "_turnover": 0.01,
                 "_score": 1.0, "market_cap": 10**6, "id": "abc"}]
        with mock.patch.object(tw, "http_json",
                               side_effect=AssertionError("network!")):
            out = tw.birdeye_crosscheck(rows, key=None)
        self.assertEqual(out["summary"], {"not_checked_no_key": 1})
        self.assertFalse(out["tokens"][0]["birdeye"]["attempted"])

    def test_401_degrades_honestly(self):
        err = urllib.error.HTTPError(
            "https://public-api.birdeye.so/defi/token_overview",
            401, "Unauthorized", None, None)
        with mock.patch.object(tw, "http_json", side_effect=err):
            out = tw.birdeye_token_overview("SomeMint", key="free-key")
        self.assertTrue(out["attempted"])
        self.assertFalse(out["available"])
        self.assertEqual(out["status"], 401)
        self.assertIn("no paid plan purchased", out["note"])
