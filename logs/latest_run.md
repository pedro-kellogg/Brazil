# Latest refresh: 29 Nov 2026, 22:06 UTC (19:06 Brasília)

Status: **offline rebuild** (trigger: seed snapshot (28 Nov 2026))  
Last fully successful refresh: never

## Series pulled

| Series | Status | Latest observation | Latest value | Check against |
|---|---|---|---|---|
| BIS real effective exchange rate, broad basket (64 economies), 2020=100 | cached | 2026-10-31 | 118.4 | https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR |
| BCB SGS 1: BRL per USD, PTAX sell rate, monthly average of daily quotes | cached | 2026-11-30 | 5.671 | https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes |
| US CPI-U, all items, not seasonally adjusted (BLS, via FRED series CPIAUCNS) | cached | 2026-10-31 | 337.5 | https://fred.stlouisfed.org/series/CPIAUCNS |
| IBGE SIDRA 5932: real GDP, % change vs same quarter of previous year | cached | 2026-06-30 | 2 | https://sidra.ibge.gov.br/tabela/5932 |
| BCB SGS 24364: IBC-Br economic activity index, seasonally adjusted (2002=100) | cached | 2026-09-30 | 109.8 | https://www3.bcb.gov.br/sgspub/ (series 24364) |
| BCB SGS 4385: monthly GDP at current prices, US$ million | cached | 2026-10-31 | 2.285e+05 | https://www3.bcb.gov.br/sgspub/ (series 4385) |
| World Bank WDI SP.POP.TOTL: total population (annual) | cached | 2025-12-31 | 2.128e+08 | https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR |
| World Bank WDI NY.GDP.PCAP.CD: GDP per capita, current US$ (annual, cross-check) | cached | 2025-12-31 | 1.071e+04 | https://data.worldbank.org/indicator/NY.GDP.PCAP.CD?locations=BR |
| IBGE SIDRA 6381 (PNAD Continua): unemployment rate, rolling quarter, % | cached | 2026-10-31 | 5.1 | https://sidra.ibge.gov.br/tabela/6381 |
| IBGE SIDRA 1737: IPCA, accumulated 12-month change, % | cached | 2026-10-31 | 4.63 | https://sidra.ibge.gov.br/tabela/1737 |
| BCB SGS 433: IPCA monthly % change (deflator for the real exchange rate; cross-check of IBGE's 12-month figure) | cached | 2026-10-31 | 0.14 | https://www3.bcb.gov.br/sgspub/ (series 433) |
| BCB SGS 4466: IPCA core, smoothed trimmed means (IPCA-MS), monthly % change | cached | 2026-10-31 | 0.27 | https://www3.bcb.gov.br/sgspub/ (series 4466) |
| BCB SGS 11427: IPCA core by exclusion, ex regulated prices and food at home (IPCA-EX0), monthly % change | cached | 2026-10-31 | 0.1 | https://www3.bcb.gov.br/sgspub/ (series 11427) |
| BCB SGS 432: Selic target rate set by Copom, % p.a. (daily) | cached | 2026-11-28 | 13.75 | https://www.bcb.gov.br/controleinflacao/historicotaxasjuros |
| BCB Focus survey: median expected IPCA inflation over the next 12 months, % (smoothed) | cached | 2026-11-19 | 5.409 | https://www.bcb.gov.br/publicacoes/focus |
| Tesouro Direto: NTN-F (Tesouro Prefixado com Juros Semestrais) buy rates, % p.a., daily | cached | 2026-11-27 | 14.02 | https://www.tesourodireto.com.br/titulos/precos-e-taxas.htm |
| BCB SGS 13762: general government gross debt (DBGG), % of GDP | cached | 2026-09-30 | 82.95 | https://www.bcb.gov.br/estatisticas/estatisticasfiscais |
| BCB SGS 5793: consolidated public sector primary borrowing requirement (NFSP), 12-month, % of GDP (positive = deficit) | cached | 2026-09-30 | 0.52 | https://www.bcb.gov.br/estatisticas/estatisticasfiscais |
| BCB SGS 23079: current account, 12-month sum, % of GDP | cached | 2026-10-31 | -2.34 | https://www.bcb.gov.br/estatisticas/estatisticassetorexterno |

## Automatic cross-checks

| Check | Ours | Reference | Difference | Pass |
|---|---|---|---|---|
| GDP per capita 2025: our calculation vs World Bank | $10,701 | $10,713 | -0.12% | ✅ |
| IPCA 12m Oct 2026: compounded from BCB monthly (SGS 433) vs IBGE published | 4.63% | 4.63% | +0.00 pp | ✅ |
