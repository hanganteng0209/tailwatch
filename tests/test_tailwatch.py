import sys, unittest
from pathlib import Path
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

if __name__ == "__main__":
    unittest.main()
