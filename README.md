# After the Launch
 
**Seven of 29 pools that started at $1000 or more read below it at the one-hour check.** We followed forty Solana pools; none lacked a one-hour reading. Check the denominator as well as the headline.
 
[Open the live app](https://codeforcode111.github.io/after-the-launch/) · [Public source](https://github.com/codeforcode111/after-the-launch) · [Watch the 1:56 demo](https://www.youtube.com/watch?v=0KXQzSowzR4)
 
CoinGecko’s keyless Solana new-pools feed fixed the roster. GeckoTerminal supplied the keyless follow-up observations.

## Verify in 30 seconds
 
1. Open the **live app**. Select **hour-20261203T00Z → +1h → $1000 → all pools**. Look for **15 met · 5 below · 0 unknown**. Do not select the baseline-qualified subgroup for this check.
2. Click **Audit ZIP** for that card. Keep the file zipped. No login or wallet required.
3. From a clone or extracted copy of this public repo open a terminal in the directory containing `collector/`. Run `python3 -m collector.verify_audit ~/Downloads/audit.zip` (use your actual download path). **Python 3.9+; standard library only.** No pip install or API request for this command. Expect the card revision followed by `verified`. To count manually join `cohort_t0.csv` to `cohort_t1h.csv` by address. The verifier checks archive integrity; it cannot attest that the provider’s estimates were exact.
 
**Latest daily check:** Pilot +24h: 2026-12-03T08:46:21.619466+00:00 · 9 met / 11 below / 0 unknown. Supported share 45%–45%. Verdict: **Supported**. First closed audit: [`pilot-20261202T08Z-24-1000-all-r1-be7a788b80b0b778`](data/v1/releases/pilot-20261202T08Z-24-1000-all-r1-be7a788b80b0b778/audit.zip). Current revision `pilot-20261202T08Z-24-1000-all-r1-dc612cd757c82e4f`: 9 met / 11 below / 0 unknown. The [publication manifest](data/v1/manifest.json) points to the current revision. Hash-suffixed cohort files preserve immutable revisions; older copies are not additional cohorts.
 
[Powered by CoinGecko API](https://www.coingecko.com/en/api) · [GeckoTerminal](https://www.geckoterminal.com/). These are estimated USD reserves at specific addresses and times. A missing pool is not a $0 pool. A migration field alone is not proof of the movement of funds. This app is for reporting; it does not assess fraud or advise trades.
 
**What did you find?** Twenty pools were frozen in each of two batches. Twenty-nine of the forty met our reporting threshold at discovery. For seven of those 29 the reserve reading fell below $1000 by the first scheduled hourly revisit. Two other pools crossed upward. That is why the combined total goes from 29 to 24 rather than 22. The snapshots tell us the readings but not the minute a threshold was crossed.
 
| Cohort | Baseline | +1h | +6h | +24h |
|---|---:|---:|---:|---|
| Hour · 3 Dec 00Z | 17/20 (85%) | 15/20 (75%) | 15/20 (75%) | Pending — no closed observation |
| Pilot · 2 Dec 08Z | 12/20 (60%) | 9/20 (45%) | 9/20 (45%) | 9/20 (45%) |
 
Each cell is confirmed met / all original addresses (`A/N`) at $1000. The first-hour revisits were 1h01m after the hour freeze and 1h00m17s after the pilot freeze. Fresh +6h observations produced the same counts: no address changed sides between the two readings. This does not establish what happened between checks.
 
**How many starters held the threshold?** Restrict the denominator to addresses that met $1000 at discovery (`baseline_above`). At +1h that is **14/17 (82%)** for hour and **8/12 (67%)** for pilot. The other three and four are the seven crossings. Each cohort gained one qualifier from below. At a lower $500 threshold the +1h whole-roster count is **16/20** for hour and **9/20** for pilot. Neither cutoff is a safety rating.
 
**Two readings worth opening:** `Dn3fpCor…` went from about $17.3k to $0.002517; `EHN21SoD…` from about $20.5k to $0.0000603. Both follow-ups were numeric readings at the original address. Neither was missing or exactly zero. The two snapshots cannot show who moved funds or why.
 
**A separate migration example:** At pilot +1h the provider reported `QdhcroJdiCvLvEw4NANggcRJrg1LBPAx5UjRYUVwvh4` (meteora-dbc) → `7BgqGagRaTrscLiACcsS7vbmzfuBbNAQfVoPwpBGRt6M` (meteora-damm-v2) in the migration-destination field. Both were already on the roster. The origin read $0 at baseline and +1h. The destination was a different row. We neither replace nor merge them. This label does not explain either of the two near-zero readings above.
 
**What about missing data?** A missing pool is not a $0 pool. Both cohorts had zero unknowns at +1h and +6h: the missing-data guard did not change those results. A separate Phase 0 check on 2 Dec shows why we keep it: `5DvNpFSdw44RsJd81GidyFdM1fUAFFC5MmVwboWRcmVP` read `null` at 08:13:43 UTC and $18740.84 at 08:17:09 UTC — 3m26s later. The second reading does not backfill the first. A numeric zero counts below threshold. A missing or invalid reading remains unknown in the original denominator. The supported share runs from A/N to (A+U)/N; this is not a statistical confidence interval. See `tests/test_collector.py` and `tests/test_phase2.py` for the guard tests.
 
## Setup and tests
 
To browse locally from the public repo root run `python3 -m http.server 8000` then open `http://localhost:8000/`. To rebuild the frontend run `npm ci && npm run build` from `source/`. Neither step is needed to verify the downloaded card.
 
**Full collector unit tests:** Use Python 3.12 in the folder containing `requirements.txt` alongside `collector/` and `tests/`. Run `python3 -m venv .venv` then `.venv/bin/python -m pip install -r requirements.txt` and `.venv/bin/python -m unittest discover -s tests -p 'test_*.py' -v`. Confirm tests actually ran; zero tests is not a pass. `tests/test_collector.py` checks fixed membership and missing/late readings. `tests/test_phase2.py` checks all-unknown vs all-known reports and detects a one-byte change to an audit archive. The Python 3.9+ promise applies to the standalone verifier only.
 
## How CoinGecko API is used
 
CoinGecko onchain Solana `new_pools` fixes the addresses. GeckoTerminal provides the keyless follow-up readings. For future Demo/Analyst collection set `COINGECKO_API_KEY_FILE` to a private file and `COINGECKO_ACCESS_MODE` to `demo` or `analyst`. Leave legacy `COINGECKO_ACCESS` empty in that configuration. Never put keys in the public repo or the browser build.
 
## How Solana is used
 
Solana mainnet pool addresses join discovery and revisit. DEX identifiers and token mints supply context; the Solscan links support independent address checks. A successor is a separate address and its balance is never added to the origin.
 
## Screenshots from the published snapshot
 
![First-hour card with its denominator](figures/hero.png)
![Frozen pool ledger and timestamps](figures/ledger.png)
![Closed and not-yet-due windows](figures/matrix.png)
 
Data in these views: [Powered by CoinGecko API](https://www.coingecko.com/en/api) · [GeckoTerminal](https://www.geckoterminal.com/).
 

## License

[MIT License](LICENSE) for original project code. CoinGecko and GeckoTerminal data and third-party marks retain their own terms.

## Original pre-registration

**Registered: 2026-12-03T08:01:32.823441Z.** This was an internal timestamped pre-registration before reading any +24h outcome; it was not timestamped by a public third party. At registration the release available was 06:17:11 UTC. Both +24h windows were `not_due`.
 
**Prediction:** At the pilot’s +24h revisit no more than nine of the original twenty pool addresses will meet the $1000 reserve threshold. Nine met it at +6h. This prediction applies to this cohort and this reading only.
 
- Frozen cohort: `pilot-20261202T08Z`. Roster SHA-256: `13f81f63ab4a25dc38c17717f01a5dfe1af319007d68c025e21b61b6e30fba4e`. Universe `all`. Threshold inclusive. No replacement addresses or destination balances. Do not switch to $500 or `baseline_above` to score the prediction.
- Target: `2026-12-03T08:46:04.199473Z`. Window closes `2026-12-03T08:56:04.199473Z`. Use the first closed published revision with in-window observations. A later live price is not a valid substitute. Reaching 08:46 on the clock is not evidence.
- A = confirmed met; U = unknown. **Refuted** if A ≥ 10. **Supported** if A + U ≤ 9. **Inconclusive** if A ≤ 9 < A + U. A missing or unpublished qualifying release is **not scored**: label pending or missed as the manifest warrants. Report a refutation under exactly the same rule and retain this original text.

Publication SHA-256 `29b6acf4c056ca1f0ba982ed4467875d294e84591fb015c6347ad0bbdd6c9c79`  
Featured audit ZIP SHA-256 `f4da30e6be288e3b9d00967bd21231650e4607d16be1dea77bbd8419cac97a7f`
