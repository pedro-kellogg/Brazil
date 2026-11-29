# Brazil Macro Monitor (Streamlit)

A self-updating Streamlit dashboard that tracks Brazil's economy with nine charts built from primary sources:
Banco Central do Brasil (BCB), IBGE, Tesouro Nacional, the BIS and the World Bank.

**Question it answers:** *Is Brazil's tight monetary policy bringing inflation back to target without
derailing growth, the public finances or the currency?*

| # | Chart | Source | Frequency |
|---|---|---|---|
| 1 | Real effective exchange rate vs. long-run average | BIS (broad, 64 economies) | Monthly |
| 2 | Real GDP growth (y/y) with IBC-Br (y/y) | IBGE SIDRA 5932 · BCB SGS 24364 | Quarterly · Monthly |
| 3 | GDP per capita in US$ | BCB SGS 4385 ÷ World Bank population; World Bank annual as cross-check | Monthly (12m rolling) |
| 4 | Unemployment rate | IBGE PNAD Contínua (SIDRA 6381) | Monthly (rolling quarter) |
| 5 | IPCA headline and core (12m) vs. target band | IBGE SIDRA 1737 · BCB SGS 4466, 11427 · CMN | Monthly |
| 6 | Selic, ≈10-year yield, real ex-ante policy rate | BCB SGS 432 · Tesouro Direto NTN-F · BCB Focus | Daily → month-end |
| 7 | General government gross debt, % GDP | BCB SGS 13762 | Monthly |
| 8 | Primary balance, % GDP (12m) | BCB SGS 5793 (sign flipped) | Monthly |
| 9 | Current account, % GDP (12m) | BCB SGS 23079 | Monthly |

Every chart card shows its units, frequency, source (linked), latest observation date, transformation
and quotation convention. The header and sidebar show the **last successful refresh** separately from
each series' latest observation.

## Deploy (same as any Streamlit app)

1. Unzip, then upload the **contents** of the `brazil-dashboard` folder to a new GitHub repo, so that
   `app.py` sits at the top level. Include the hidden `.streamlit/` folder if you want the theme (on a Mac,
   press ⌘⇧. in Finder to show it). It is optional.
2. At [share.streamlit.io](https://share.streamlit.io): **Create app** → pick the repo, branch `main`,
   main file `app.py` → Deploy.

That's it. To run on your own computer: `pip install -r requirements.txt` then `streamlit run app.py`.

## How the refresh works

- **Automatic:** the app pulls every series from its source at most every **6 hours** (`REFRESH_HOURS` in
  `app.py`). The first visit after that triggers the fetch, which takes up to a minute; everyone else sees
  the cached result instantly.
- **Manual:** the sidebar button **Fetch latest data now** refreshes on demand.
- The header shows **Last successful refresh** (only advances when *every* source succeeds), separately
  from each chart's **Latest obs.** The sidebar shows the **refresh log** (one line per run), which is the
  evidence of a successful refresh.
- If a source is down, its last good copy is used and its chart shows a red **stale** badge. The repo ships
  with a snapshot of every series taken on 28 Nov 2026, so the app always has something to show.
- Two automatic cross-checks run on every refresh, shown at the bottom of the app:
  - GDP per capita vs. the World Bank's own figure (within 2%).
  - IPCA 12-month inflation compounded from BCB monthly data vs. IBGE's published figure (within 0.05 pp).
- Optional: `python refresh.py` does the same refresh from the command line, e.g. from a cron job.

## Files

```
app.py                         Streamlit app
refresh.py                     optional command-line refresh
dashboard/sources.py           one fetcher + parser per source API
dashboard/registry.py          list of raw series, with links to check each by hand
dashboard/indicators.py        transformations, chart definitions, cross-checks
dashboard/pipeline.py          fetch → cache → state → logs
tests/test_parsers.py          parser tests using real API responses
.streamlit/config.toml         theme
data/raw/                      latest copy of every raw series (bundled snapshot to start)
data/state.json                refresh status per series
logs/refresh_log.csv           one line per refresh run
logs/latest_run.md             latest observation of every series + check results
PROMPT.md                      the instructions used to build this
VERIFICATION.md                data checks against the original sources
```
