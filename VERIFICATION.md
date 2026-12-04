# Evidence of verification

## 1. One observation per series checked against the original source

Checked on **28 Nov 2026** by querying each source's own official API directly in a browser and
comparing with the value the dashboard pipeline produced from the same data.

| Series | Original source (as queried) | Observation | Source value | Dashboard value | Match |
|---|---|---|---|---|---|
| Real effective exchange rate | BIS `WS_EER` M.R.B.BR | Oct 2026 | 118.41 | 118.4 | ✅ |
| BRL per USD, PTAX sell (daily) | BCB SGS 1 | 27 Nov 2026 | 5.5430 | 5.5430 (Nov average so far 5.6708) | ✅ |
| BRL per USD, first Plano Real quote | BCB SGS 1 | 1 Jul 1994 | 1.0000 | 1.0000 | ✅ |
| US CPI-U, NSA | FRED CPIAUCNS (BLS) | Oct 2026 | 337.511 | 337.511 | ✅ |
| US CPI-U, NSA (gap) | FRED CPIAUCNS (BLS) | Oct 2025 | missing (shutdown) | interpolated, flagged in ⓘ | ✅ |
| IPCA, monthly (deflator base) | BCB SGS 433 | Jul 1994 | 6.84% | 6.84% | ✅ |
| Real GDP growth, y/y | IBGE SIDRA 5932, v6561, PIB a preços de mercado | Q2 2026 | 2.0% | +2.0% | ✅ |
| Monthly GDP, US$ million | BCB SGS 4385 | Oct 2026 | 228,520 | 228,520 | ✅ |
| Monthly GDP, R$ million | BCB SGS 4380 | Oct 2026 | 1,173,076.4 | 1,173,076.4 (per capita: R$ 64,092) | ✅ |
| Population | World Bank SP.POP.TOTL | 2025 | 212,812,405 | 212,812,405 | ✅ |
| GDP per capita, US$ | World Bank NY.GDP.PCAP.CD | 2025 | $10,713 | $10,701 (our calculation, −0.12%) | ✅ |
| Unemployment rate | IBGE SIDRA 6381 (PNAD Contínua), Aug–Oct 2026 | Oct 2026 | 5.1% | 5.1% | ✅ |
| IPCA, 12 months | IBGE SIDRA 1737, v2265 | Oct 2026 | 4.63% | 4.63% | ✅ |
| IPCA, monthly (cross-check input) | BCB SGS 433 | Oct 2026 | 0.14% | 0.14% | ✅ |
| Core IPCA-EX0, monthly | BCB SGS 11427 | Oct 2026 | 0.10% | 0.10% | ✅ |
| Selic target | BCB SGS 432 | 28 Nov 2026 | 13.75% | 13.75% | ✅ |
| Expected IPCA, next 12m (median, smoothed) | BCB Focus / Olinda API | 19 Nov 2026 | 5.4092% | 5.41% | ✅ |
| NTN-F Jan-2037 buy rate | Tesouro Transparente, Tesouro Direto CSV | 27 Nov 2026 | 14.02% | 14.02% (≈10y yield) | ✅ |
| NTN-F Jan-2037 buy rate, official price feed | Tesouro Direto (tesourodireto.com.br, "Rendimento dos Títulos") | 27 Nov 2026 close | 14.28% | 14.28% (fallback when the history file is unavailable) | ✅ |
| Gross government debt | BCB SGS 13762 | Sep 2026 | 82.95% of GDP | 83.0% | ✅ |
| Primary balance (NFSP, +=deficit) | BCB SGS 5793 | Sep 2026 | 0.52 | −0.52% (sign flipped) | ✅ |
| Current account, 12m | BCB SGS 23079 | Oct 2026 | −2.34% of GDP | −2.34% | ✅ |
| IPCA 12m, first full post-Real window | IBGE SIDRA 1737 | Jun 1995 | 33.03% | 33.03% (first point of the line) | ✅ |
| Real GDP y/y, first observation | IBGE SIDRA 5932 | Q1 1996 | −0.6% | −0.6% | ✅ |
| Selic target, early history | BCB SGS 432 | 31 Mar 1999 | 42.00% | 42.00% | ✅ |
| NTN-F Jan-2017 buy rate (≈10y then) | Tesouro Transparente CSV | 31 Jan 2007 | 12.71% | 12.71% | ✅ |
| Current account, first 12-month value | BCB SGS 23079 | Dec 1995 | −2.43% of GDP | −2.43% (earlier zero placeholders dropped) | ✅ |

Independent mirrors also agree: BCB SGS 13522 (IPCA 12m) = 4.63 and BCB SGS 24369 (unemployment) = 5.1,
matching the IBGE figures above.

> **To add for your submission:** open two or three of the human-facing pages (e.g. the IBGE IPCA release,
> the BCB Selic history page, the Tesouro Direto rates page) and screenshot the same observation next to
> the dashboard card.

## 2. Automatic checks run on every refresh

| Check | Ours | Reference | Difference | Result |
|---|---|---|---|---|
| GDP per capita 2025 vs World Bank | $10,701 | $10,713 | −0.12% | ✅ Pass |
| IPCA 12m Oct 2026: compounded BCB monthly vs IBGE published | 4.63% | 4.63% | 0.00 pp | ✅ Pass |

Twelve parser tests (`tests/test_parsers.py`) built from real responses also run before every refresh.

## 3. Successful refresh

The refresh runs on GitHub Actions twice a day (10:17 and 22:17 UTC). Evidence to attach:
- a screenshot of a green run in the repository's **Actions → Refresh dashboard** list. Each run's log prints
  `ok <series>` for every source and the latest-observation table;
- `logs/refresh_log.csv`, which gains one line per run, e.g.
  `2026-11-30T10:18:05+00:00,schedule,ok,19,0,,2/2`; and
- a screenshot of the live page's *Data & refresh* tab (status, cross-checks and refresh log), and of the **Last successful
  refresh** line under the question next to a chart's latest value · date line.
