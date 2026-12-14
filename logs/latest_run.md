# Latest refresh: 14 Dec 2026, 01:52 UTC (22:52 Brasília)

Status: **partial: 3 of 18 sources failed (selic_target, gross_debt, current_account_12m)** (trigger: schedule)  
Last fully successful refresh: 12 Dec 2026, 03:19 UTC (00:19 Brasília)

## Series pulled

| Series | Status | Latest observation | Latest value | Check against |
|---|---|---|---|---|
| BIS real effective exchange rate, broad basket (64 economies), 2020=100 | ok | 2026-10-31 | 118.4 | https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR |
| BCB SGS 1: BRL per USD, PTAX sell rate, monthly average of daily quotes | ok | 2026-12-31 | 5.674 | https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes |
| US CPI-U, all items, not seasonally adjusted (BLS; FRED CPIAUCNS, BLS API as backup) | ok | 2026-11-30 | 336 | https://fred.stlouisfed.org/series/CPIAUCNS |
| IBGE SIDRA 5932: real GDP, % change vs same quarter of previous year | ok | 2026-09-30 | 1.1 | https://sidra.ibge.gov.br/tabela/5932 |
| BCB SGS 4380: monthly GDP at current prices, R$ million | ok | 2026-10-01 | 1.173e+06 | https://www3.bcb.gov.br/sgspub/ (series 4380) |
| BCB SGS 4385: monthly GDP at current prices, US$ million | ok | 2026-10-01 | 2.285e+05 | https://www3.bcb.gov.br/sgspub/ (series 4385) |
| World Bank WDI SP.POP.TOTL: total population (annual) | ok | 2025-12-31 | 2.128e+08 | https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR |
| World Bank WDI NY.GDP.PCAP.CD: GDP per capita, current US$ (annual, cross-check) | ok | 2025-12-31 | 1.071e+04 | https://data.worldbank.org/indicator/NY.GDP.PCAP.CD?locations=BR |
| IBGE SIDRA 6381 (PNAD Continua): unemployment rate, rolling quarter, % | ok | 2026-10-31 | 5.1 | https://sidra.ibge.gov.br/tabela/6381 |
| IBGE SIDRA 1737: IPCA, accumulated 12-month change, % | ok | 2026-11-30 | 4.82 | https://sidra.ibge.gov.br/tabela/1737 |
| BCB SGS 433: IPCA monthly % change (deflator for the real exchange rate; cross-check of IBGE's 12-month figure) | ok | 2026-11-01 | 0.36 | https://www3.bcb.gov.br/sgspub/ (series 433) |
| BCB SGS 11427: IPCA core by exclusion, ex regulated prices and food at home (IPCA-EX0), monthly % change | ok | 2026-11-01 | 0.06 | https://www3.bcb.gov.br/sgspub/ (series 11427) |
| BCB SGS 432: Selic target rate set by Copom, % p.a. (daily) | failed | 2026-12-13 | 13.75 | https://www.bcb.gov.br/controleinflacao/historicotaxasjuros |
| BCB Focus survey: median expected IPCA inflation over the next 12 months, % (smoothed) | ok | 2026-12-04 | 5.525 | https://www.bcb.gov.br/publicacoes/focus |
| Tesouro Direto: NTN-F (Tesouro Prefixado com Juros Semestrais) buy rates, % p.a., daily (history file; official price feed for the latest day if the file is unavailable) | ok | 2026-12-11 | 14.48 | https://www.tesourodireto.com.br/produtos/dados-sobre-titulos/rendimento-dos-titulos |
| BCB SGS 13762: general government gross debt (DBGG), % of GDP | failed | 2026-10-01 | 83.7 | https://www.bcb.gov.br/estatisticas/estatisticasfiscais |
| BCB SGS 5793: consolidated public sector primary borrowing requirement (NFSP), 12-month, % of GDP (positive = deficit) | ok | 2026-10-01 | 0.4 | https://www.bcb.gov.br/estatisticas/estatisticasfiscais |
| BCB SGS 23079: current account, 12-month sum, % of GDP | failed | 2026-10-01 | -2.34 | https://www.bcb.gov.br/estatisticas/estatisticassetorexterno |

## Automatic cross-checks

| Check | Ours | Reference | Difference | Pass |
|---|---|---|---|---|
| GDP per capita 2025: our calculation vs World Bank | $10,701 | $10,713 | -0.12% | ✅ |
| IPCA 12m Nov 2026: compounded from BCB monthly (SGS 433) vs IBGE published | 4.82% | 4.82% | +0.00 pp | ✅ |
