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

## Run it on your computer

```bash
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501 using the data in `data/raw/`. Click **Fetch latest data now** in
the sidebar to pull fresh data from every source (about 30–60 seconds), or run `python refresh.py`.

## Put it on GitHub and Streamlit Community Cloud

1. **Create a GitHub repository.** Create a new repo (public is simplest), e.g. `brazil-macro-dashboard`.
   Upload everything in this folder, *including the hidden `.github/` and `.streamlit/` folders*. On a Mac,
   press ⌘⇧. in Finder to show hidden folders, or push with git:
   ```bash
   cd brazil-dashboard
   git init && git add . && git commit -m "Brazil macro dashboard"
   git branch -M main
   git remote add origin https://github.com/<your-username>/brazil-macro-dashboard.git
   git push -u origin main
   ```
2. **Allow the scheduled job to save data.** In the repo, go to **Settings → Actions → General → Workflow
   permissions**, choose *Read and write permissions* and click Save.
3. **Run the first refresh.** Go to **Actions → Refresh dashboard → Run workflow**. After about 2 minutes it
   turns green and commits fresh data (`data/`, `logs/`). From now on it runs every day at 10:00 UTC.
4. **Deploy on Streamlit.** At [share.streamlit.io](https://share.streamlit.io), sign in with GitHub and
   click **Create app**. Pick the repo, branch `main` and main file `app.py`. Under *Advanced settings*,
   choose Python 3.12, then click Deploy.

Streamlit Cloud redeploys automatically whenever the daily job pushes new data, so the app is always
current.

## How the refresh works

```
GitHub Actions (daily 10:00 UTC, or "Run workflow")
  ├─ python -m pytest      parser tests against saved real API responses
  ├─ python refresh.py     fetch every source → data/raw/*.csv, data/state.json
  │                        cross-checks → logs/refresh_log.csv, logs/latest_run.md
  └─ git commit + push     → Streamlit Cloud redeploys app.py with the new data
```

- If a source is down, its last good copy is kept, its chart shows a red **stale** badge, and the run is
  marked failed in GitHub Actions so you notice.
- *Last successful refresh* only advances when **every** source succeeds.
- Every refresh runs two automatic cross-checks, shown at the bottom of the app:
  - GDP per capita for the latest full year vs. the World Bank's own figure (must agree within 2%).
  - IPCA 12-month inflation compounded from BCB monthly data vs. IBGE's published figure (within 0.05 pp).
- The **Fetch latest data now** button refreshes the running app only. Streamlit Cloud's disk is
  temporary, so the daily GitHub job is what saves data permanently.

The repository ships with a snapshot of every series taken on 28 Nov 2026, so the app works before the
first scheduled run.

## Files

```
app.py                         Streamlit app
refresh.py                     command-line refresh (used by the scheduler)
dashboard/sources.py           one fetcher + parser per source API
dashboard/registry.py          list of raw series, with links to check each by hand
dashboard/indicators.py        transformations, chart definitions, cross-checks
dashboard/pipeline.py          fetch → cache → state → logs
tests/test_parsers.py          parser tests using real API responses
.github/workflows/refresh.yml  daily schedule
.streamlit/config.toml         theme
data/raw/                      latest copy of every raw series
data/state.json                refresh status per series
logs/refresh_log.csv           one line per refresh run
logs/latest_run.md             latest observation of every series + check results
PROMPT.md                      the instructions used to build this
VERIFICATION.md                data checks against the original sources
```
