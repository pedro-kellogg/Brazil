# Latest refresh: 29 Nov 2026, 22:30 UTC (19:30 Brasília)

Status: **partial: 1 of 19 sources failed (usdbrl_m)** (trigger: push)  
Last fully successful refresh: never

## Series pulled

| Series | Status | Latest observation | Latest value | Check against |
|---|---|---|---|---|
| BIS real effective exchange rate, broad basket (64 economies), 2020=100 | ok | 2026-10-31 | 118.4 | https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR |
| BCB SGS 1: BRL per USD, PTAX sell rate, monthly average of daily quotes | failed | 2026-11-30 | 5.671 | https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes |
| US CPI-U, all items, not seasonally adjusted (BLS; FRED CPIAUCNS, BLS API as backup) | ok | 2026-10-31 | 337.5 | https://fred.stlouisfed.org/series/CPIAUCNS |
| IBGE SIDRA 5932: real GDP, % change vs same quarter of previous year | ok | 2026-06-30 | 2 | https://sidra.ibge.gov.br/tabela/5932 |
| BCB SGS 24364: IBC-Br economic activity index, seasonally adjusted (2002=100) | ok | 2026-09-01 | 109.8 | https://www3.bcb.gov.br/sgspub/ (series 24364) |
| BCB SGS 4385: monthly GDP at current prices, US$ million | ok | 2026-10-01 | 2.285e+05 | https://www3.bcb.gov.br/sgspub/ (series 4385) |
| World Bank WDI SP.POP.TOTL: total population (annual) | ok | 2025-12-31 | 2.128e+08 | https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR |
| World Bank WDI NY.GDP.PCAP.CD: GDP per capita, current US$ (annual, cross-check) | ok | 2025-12-31 | 1.071e+04 | https://data.worldbank.org/indicator/NY.GDP.PCAP.CD?locations=BR |
| IBGE SIDRA 6381 (PNAD Continua): unemployment rate, rolling quarter, % | ok | 2026-10-31 | 5.1 | https://sidra.ibge.gov.br/tabela/6381 |
| IBGE SIDRA 1737: IPCA, accumulated 12-month change, % | ok | 2026-10-31 | 4.63 | https://sidra.ibge.gov.br/tabela/1737 |
| BCB SGS 433: IPCA monthly % change (deflator for the real exchange rate; cross-check of IBGE's 12-month figure) | ok | 2026-10-01 | 0.14 | https://www3.bcb.gov.br/sgspub/ (series 433) |
| BCB SGS 4466: IPCA core, smoothed trimmed means (IPCA-MS), monthly % change | ok | 2026-10-01 | 0.27 | https://www3.bcb.gov.br/sgspub/ (series 4466) |
| BCB SGS 11427: IPCA core by exclusion, ex regulated prices and food at home (IPCA-EX0), monthly % change | ok | 2026-10-01 | 0.1 | https://www3.bcb.gov.br/sgspub/ (series 11427) |
| BCB SGS 432: Selic target rate set by Copom, % p.a. (daily) | ok | 2026-11-29 | 13.75 | https://www.bcb.gov.br/controleinflacao/historicotaxasjuros |
| BCB Focus survey: median expected IPCA inflation over the next 12 months, % (smoothed) | ok | 2026-11-19 | 5.409 | https://www.bcb.gov.br/publicacoes/focus |
| Tesouro Direto: NTN-F (Tesouro Prefixado com Juros Semestrais) buy rates, % p.a., daily (history file; official price feed for the latest day if the file is unavailable) | ok | 2026-11-27 | 14.28 | https://www.tesourodireto.com.br/produtos/dados-sobre-titulos/rendimento-dos-titulos |
| BCB SGS 13762: general government gross debt (DBGG), % of GDP | ok | 2026-09-01 | 82.95 | https://www.bcb.gov.br/estatisticas/estatisticasfiscais |
| BCB SGS 5793: consolidated public sector primary borrowing requirement (NFSP), 12-month, % of GDP (positive = deficit) | ok | 2026-09-01 | 0.52 | https://www.bcb.gov.br/estatisticas/estatisticasfiscais |
| BCB SGS 23079: current account, 12-month sum, % of GDP | ok | 2026-10-01 | -2.34 | https://www.bcb.gov.br/estatisticas/estatisticassetorexterno |

## Automatic cross-checks

| Check | Ours | Reference | Difference | Pass |
|---|---|---|---|---|
| GDP per capita 2025: our calculation vs World Bank | $10,701 | $10,713 | -0.12% | ✅ |
| IPCA 12m Oct 2026: compounded from BCB monthly (SGS 433) vs IBGE published | 4.63% | 4.63% | +0.00 pp | ✅ |
