"""Raw series the dashboard pulls, with the call that fetches each one.

Each entry: key -> (fetch function, human description, source page to check by hand).
"""
from __future__ import annotations

from . import sources as S

RAW = {
    # Exchange rate
    "bis_reer": (lambda: S.fetch_bis_reer("2000-01"),
                 "BIS real effective exchange rate, broad basket (64 economies), 2020=100",
                 "https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR"),
    # Activity
    "gdp_yoy": (lambda: S.fetch_sidra("t/5932/n1/all/v/6561/p/all/c11255/90707"),
                "IBGE SIDRA 5932: real GDP, % change vs same quarter of previous year",
                "https://sidra.ibge.gov.br/tabela/5932"),
    "ibcbr_sa": (lambda: S.fetch_sgs(24364, "2007-01-01"),
                 "BCB SGS 24364: IBC-Br economic activity index, seasonally adjusted (2002=100)",
                 "https://www3.bcb.gov.br/sgspub/ (series 24364)"),
    "gdp_usd_monthly": (lambda: S.fetch_sgs(4385, "2007-01-01"),
                        "BCB SGS 4385: monthly GDP at current prices, US$ million",
                        "https://www3.bcb.gov.br/sgspub/ (series 4385)"),
    "wb_pop": (lambda: S.fetch_worldbank("SP.POP.TOTL"),
               "World Bank WDI SP.POP.TOTL: total population (annual)",
               "https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR"),
    "wb_gdppc_usd": (lambda: S.fetch_worldbank("NY.GDP.PCAP.CD"),
                     "World Bank WDI NY.GDP.PCAP.CD: GDP per capita, current US$ (annual, cross-check)",
                     "https://data.worldbank.org/indicator/NY.GDP.PCAP.CD?locations=BR"),
    "unemployment": (lambda: S.fetch_sidra("t/6381/n1/all/v/4099/p/all"),
                     "IBGE SIDRA 6381 (PNAD Continua): unemployment rate, rolling quarter, %",
                     "https://sidra.ibge.gov.br/tabela/6381"),
    # Inflation
    "ipca_12m": (lambda: S.fetch_sidra("t/1737/n1/all/v/2265/p/all"),
                 "IBGE SIDRA 1737: IPCA, accumulated 12-month change, %",
                 "https://sidra.ibge.gov.br/tabela/1737"),
    "ipca_m": (lambda: S.fetch_sgs(433, "2007-01-01"),
               "BCB SGS 433: IPCA monthly % change (used only to cross-check IBGE's 12-month figure)",
               "https://www3.bcb.gov.br/sgspub/ (series 433)"),
    "core_ms_m": (lambda: S.fetch_sgs(4466, "2007-01-01"),
                  "BCB SGS 4466: IPCA core, smoothed trimmed means (IPCA-MS), monthly % change",
                  "https://www3.bcb.gov.br/sgspub/ (series 4466)"),
    "core_ex0_m": (lambda: S.fetch_sgs(11427, "2007-01-01"),
                   "BCB SGS 11427: IPCA core by exclusion, ex regulated prices and food at home (IPCA-EX0), monthly % change",
                   "https://www3.bcb.gov.br/sgspub/ (series 11427)"),
    # Rates
    "selic_target": (lambda: S.fetch_sgs(432, "2007-01-01"),
                     "BCB SGS 432: Selic target rate set by Copom, % p.a. (daily)",
                     "https://www.bcb.gov.br/controleinflacao/historicotaxasjuros"),
    "focus_ipca12m": (lambda: S.fetch_focus_ipca12m("2009-01-01"),
                      "BCB Focus survey: median expected IPCA inflation over the next 12 months, % (smoothed)",
                      "https://www.bcb.gov.br/publicacoes/focus"),
    "ntnf": (S.fetch_tesouro_ntnf,
             "Tesouro Direto: NTN-F (Tesouro Prefixado com Juros Semestrais) buy rates, % p.a., daily",
             "https://www.tesourodireto.com.br/titulos/precos-e-taxas.htm"),
    # Fiscal
    "gross_debt": (lambda: S.fetch_sgs(13762, "2007-01-01"),
                   "BCB SGS 13762: general government gross debt (DBGG), % of GDP",
                   "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"),
    "primary_nfsp_12m": (lambda: S.fetch_sgs(5793, "2007-01-01"),
                         "BCB SGS 5793: consolidated public sector primary borrowing requirement (NFSP), 12-month, % of GDP (positive = deficit)",
                         "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"),
    # External
    "current_account_12m": (lambda: S.fetch_sgs(23079, "2007-01-01"),
                            "BCB SGS 23079: current account, 12-month sum, % of GDP",
                            "https://www.bcb.gov.br/estatisticas/estatisticassetorexterno"),
}
