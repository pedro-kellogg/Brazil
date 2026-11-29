# Brazil Macro Monitor (Streamlit)

A self-updating Streamlit dashboard that tracks Brazil's economy with nine charts built from primary sources:
Banco Central do Brasil (BCB), IBGE, Tesouro Nacional, the BIS and the World Bank.

**Question it answers:** *Is Brazil's tight monetary policy bringing inflation back to target without
derailing growth, the public finances or the currency?*

| # | Chart | Source | Frequency |
|---|---|---|---|
| 1 | Real exchange rate BRL/USD (E × US CPI / IPCA) vs. its average since Jul 1994 = 100, with BIS real effective rate | BCB SGS 1 & 433 · BLS CPI-U via FRED · BIS | Monthly |
| 2 | Real GDP growth (y/y) with IBC-Br (y/y) | IBGE SIDRA 5932 · BCB SGS 24364 | Quarterly · Monthly |
| 3 | GDP per capita in US$ | BCB SGS 4385 ÷ World Bank population; World Bank annual as cross-check | Monthly (12m rolling) |
| 4 | Unemployment rate | IBGE PNAD Contínua (SIDRA 6381) | Monthly (rolling quarter) |
| 5 | IPCA headline and core (12m) vs. target band | IBGE SIDRA 1737 · BCB SGS 4466, 11427 · CMN | Monthly |
| 6 | Selic, ≈10-year yield, real ex-ante policy rate | BCB SGS 432 · Tesouro Direto NTN-F · BCB Focus | Daily → month-end |
| 7 | General government gross debt, % GDP | BCB SGS 13762 | Monthly |
| 8 | Primary balance, % GDP (12m) | BCB SGS 5793 (sign flipped) | Monthly |
| 9 | Current account, % GDP (12m) | BCB SGS 23079 | Monthly |

The app opens on the last 10 years. The time-range control (top right) also offers 5 years, *Since
beginning of Plano Real* (July 1994, each line from its first available observation) and *Custom* (pick
any span of years with a slider). Each chart's ⓘ button shows its units, frequency, source (linked), latest observation date,
transformation and quotation convention, and every line ends with its latest value. The sidebar shows the
**last successful refresh** separately from each series' latest observation; the *Data checks* tab holds
the automatic cross-checks and the latest observation of every raw series.

## Deploy (same as any Streamlit app)

Upload these files to the top level of a GitHub repo (plain drag and drop works, since there are no folders):

| File | Needed? |
|---|---|
| `app.py` | yes: the whole app |
| `requirements.txt` | yes: Python packages |
| `snapshot.csv` | recommended: data shown until the first successful fetch |
| `README.md`, `PROMPT.md`, `VERIFICATION.md` | for the assignment submission |

Then at [share.streamlit.io](https://share.streamlit.io): **Create app** → your repo → main file `app.py` → Deploy.

To run on your own computer: `pip install -r requirements.txt` then `streamlit run app.py`.

## How the refresh works

- **Automatic:** the app pulls every series from its source at most every **6 hours** (`REFRESH_HOURS` in
  `app.py`). The first visit after that triggers the fetch, which takes up to a minute; everyone else sees
  the cached result instantly.
- **Manual:** the sidebar button **Fetch latest data now** refreshes on demand.
- The sidebar shows **Last successful refresh** (only advances when *every* source succeeds), separately
  from each chart's **Latest obs.** The sidebar shows the **refresh log** (one line per run), which is the
  evidence of a successful refresh.
- If a source is down, its last good copy is used and its chart shows a red **stale** badge. `snapshot.csv`
  holds every series as of 28 Nov 2026, so the app always has something to show.
- Two automatic cross-checks run on every refresh, shown in the *Data checks* tab:
  - GDP per capita vs. the World Bank's own figure (within 2%).
  - IPCA 12-month inflation compounded from BCB monthly data vs. IBGE's published figure (within 0.05 pp).
