# Brazil Macro Monitor

A self-updating dashboard of Brazil's economy, built from primary sources (Banco Central do Brasil,
IBGE, Tesouro Nacional, BIS, BLS via FRED, World Bank) and published with GitHub Pages.

**Live page:** https://pedro-kellogg.github.io/Brazil/

**Question it answers:** *Is Brazil's tight monetary policy bringing inflation back to target without
derailing growth, the public finances or the currency?*

| # | Chart | Source | Frequency |
|---|---|---|---|
| 1 | Real exchange rate BRL/USD (E × US CPI / IPCA) vs. its average since Jul 1994 = 100, with BIS real effective rate | BCB SGS 1 & 433 · BLS CPI-U via FRED · BIS | Monthly |
| 2 | Real GDP growth (y/y) | IBGE SIDRA 5932 | Quarterly |
| 3 | GDP per capita in US$ | BCB SGS 4385 ÷ World Bank population; World Bank annual as cross-check | Monthly (12m rolling) |
| 3b | GDP per capita in reais at constant prices (IPCA-deflated) | BCB SGS 4380 · IPCA (SGS 433) · World Bank population | Monthly (12m rolling) |
| 4 | Unemployment rate | IBGE PNAD Contínua (SIDRA 6381) | Monthly (rolling quarter) |
| 5 | IPCA headline and core ex-food & regulated (12m) vs. target band | IBGE SIDRA 1737 · BCB SGS 11427 · CMN | Monthly |
| 6 | Selic, ≈10-year yield, real ex-ante policy rate | BCB SGS 432 · Tesouro Direto NTN-F · BCB Focus | Daily → month-end |
| 7 | General government gross debt, % GDP | BCB SGS 13762 | Monthly |
| 8 | Primary balance, % GDP (12m) | BCB SGS 5793 (sign flipped) | Monthly |
| 9 | Current account, % GDP (12m) | BCB SGS 23079 | Monthly |

Every chart shows its units under the title, its source and latest value · date under the chart, and an ⓘ
panel with frequency, latest observation, full source links, transformation and quotation convention. The
page opens on the last 10 years; the time-range control also offers 5 years, *Since beginning of Plano
Real* (July 1994) and *Custom* years. The *Data & refresh* tab holds the refresh status, the automatic cross-checks, the
refresh log and the latest observation of every raw series.

**10-year yield source:** the full Tesouro Direto history file is tried first. If GitHub's servers can't
download it, the run keeps the saved history and adds the latest rates from Tesouro Direto's official
price feed (the rates shown on tesourodireto.com.br).

## How the automatic refresh works

```
GitHub Actions (.github/workflows/refresh.yml)
  runs twice a day (10:17 and 22:17 UTC), on "Run workflow", and when the code changes
  ├─ python -m pytest       parser tests against real API responses
  ├─ python refresh.py      fetch every source → data/raw/*.csv, data/state.json
  │                         cross-checks → logs/refresh_log.csv, logs/latest_run.md
  │                         rebuild the page → docs/index.html, docs/data.json
  ├─ git commit + push      saves the data, log and page in this repository
  └─ deploy to Pages        publishes docs/ at the live URL
```

- A line under the question shows **Last successful refresh** (only advances when *every* source
  succeeds), separately from each chart's latest observation. The *Data & refresh* tab has the full status
  and the log of recent runs.
- If a source is down, its last good copy is used, its chart shows a red **stale** badge, and the run is
  marked failed in the Actions tab, but the page is still published.
- Two cross-checks run every time: GDP per capita vs. the World Bank's own figure (within 2%) and IPCA
  12-month inflation compounded from BCB monthly data vs. IBGE's published figure (within 0.05 pp).
- `data/snapshot.csv` holds every series as of 28 Nov 2026; it fills in history if a download starts later.

## One-time setup (already done for this repo)

1. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
2. **Actions → Refresh dashboard → Run workflow** for the first refresh.

## Run locally

```bash
pip install -r requirements.txt
python -m pytest -q
python refresh.py            # fetch + rebuild docs/index.html
python refresh.py --offline  # rebuild from cached data only
open docs/index.html
```

## Files

```
refresh.py                     entry point: fetch → cache → checks → build page
dashboard/sources.py           one fetcher + parser per source API
dashboard/registry.py          the raw series, with links to check each one by hand
dashboard/indicators.py        transformations, chart definitions, cross-checks
dashboard/pipeline.py          cache, state and logs
dashboard/site.py              writes docs/index.html and docs/data.json
dashboard/template.html        page layout and charts (Plotly.js)
tests/test_parsers.py          parser tests using real API responses
.github/workflows/refresh.yml  schedule, commit and publish
data/                          snapshot, latest raw data, refresh state
logs/                          refresh log (one line per run) and latest-run report
docs/                          the published page
PROMPT.md · VERIFICATION.md    assignment submission material
```
