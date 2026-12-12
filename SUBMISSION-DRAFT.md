# Long Tail submission draft — TailWatch

- **Track:** Analytics, Data & Media (alt: AI Agents)
- **Project name:** TailWatch — Solana Long-Tail Screener
- **Pitch:** Everyone watches SOL and the top 10. TailWatch screens the rest
  of the Solana ecosystem on CoinGecko data and ranks it by momentum
  discounted by thin turnover, so fake pumps on no volume don't outrank real
  moves. One command → JSON brief for agents + static dashboard for humans.
- **CoinGecko API role:** `/coins/markets?category=solana-ecosystem` with
  1h/24h/7d change — the entire data universe.
- **Solana usage:** Solana-ecosystem token universe; optional read-only mint
  verification on Solana mainnet via public RPC `getAccountInfo`.
- **Repo:** https://github.com/hanganteng0209/tailwatch (public, pushed 7 Dec)
- **Demo video:** TODO ≤3 min (Han tap / record screen of --demo + live run)
- **Team X handles:** TODO (form asks names on X — Han pilih akunnya)

## Status 12 Dec pagi
- Superteam Earn: Han sudah daftar. Demo API key sudah dibuat Han 12 Dec
  (email CoinGecko: Demo API ready), tapi key yang tersimpan di Secure Vault
  ditolak 401 — jangan paste ulang.
- **Live run BERHASIL 12 Dec ~08:15 WIB tanpa key** lewat public endpoint:
  200 token solana-ecosystem, 190 masuk long tail, brief + dashboard live
  di `output/`. `src/tailwatch.py` sekarang fallback keyless; key tetap
  didukung buat rate limit lebih tinggi. Tests 3/3 pass.
- Repo publik: beres. Perubahan keyless belum di-push.

## Han taps needed (in order)
1. Demo video ≤3 min (rekam live run, bukan cuma --demo).
2. Isi team X handle di form.
3. Submit on Superteam Earn track listing before **16 Dec 06:59 WIB**.
