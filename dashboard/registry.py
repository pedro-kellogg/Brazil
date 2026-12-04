"""Raw series the dashboard pulls: key -> (fetch function, description, page to check by hand)."""
from __future__ import annotations

from .sources import (fetch_bis_reer, fetch_focus_ipca12m, fetch_fred, fetch_sgs, fetch_sidra,
                      fetch_tesouro_ntnf, fetch_us_cpi, fetch_usdbrl_monthly, fetch_worldbank)

def _saved(key):
    from .pipeline import load_raw   # imported here to avoid a circular import
    return lambda: load_raw(key)


def _saved_ntnf():
    from .pipeline import load_raw   # imported here to avoid a circular import
    return load_raw("ntnf")


RAW = {
    # Exchange rate
    "bis_reer": (lambda: fetch_bis_reer("1994-01"),
                 "BIS real effective exchange rate, broad basket (64 economies), 2020=100",
                 "https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR"),
    "usdbrl_m": (lambda: fetch_usdbrl_monthly("1994-07-01"),
                 "BCB SGS 1: BRL per USD, PTAX sell rate, monthly average of daily quotes",
                 "https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes"),
    "us_cpi": (lambda: fetch_us_cpi("1994-06-01"),
               "US CPI-U, all items, not seasonally adjusted (BLS; FRED CPIAUCNS, BLS API as backup)",
               "https://fred.stlouisfed.org/series/CPIAUCNS"),
    # Activity
    "gdp_yoy": (lambda: fetch_sidra("t/5932/n1/all/v/6561/p/all/c11255/90707"),
                "IBGE SIDRA 5932: real GDP, % change vs same quarter of previous year",
                "https://sidra.ibge.gov.br/tabela/5932"),
    "gdp_brl_monthly": (lambda: fetch_sgs(4380, "1993-01-01", _saved("gdp_brl_monthly")),
                        "BCB SGS 4380: monthly GDP at current prices, R$ million",
                        "https://www3.bcb.gov.br/sgspub/ (series 4380)"),
    "gdp_usd_monthly": (lambda: fetch_sgs(4385, "1993-01-01", _saved("gdp_usd_monthly")),
                        "BCB SGS 4385: monthly GDP at current prices, US$ million",
                        "https://www3.bcb.gov.br/sgspub/ (series 4385)"),
    "wb_pop": (lambda: fetch_worldbank("SP.POP.TOTL"),
               "World Bank WDI SP.POP.TOTL: total population (annual)",
               "https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR"),
    "wb_gdppc_usd": (lambda: fetch_worldbank("NY.GDP.PCAP.CD"),
                     "World Bank WDI NY.GDP.PCAP.CD: GDP per capita, current US$ (annual, cross-check)",
                     "https://data.worldbank.org/indicator/NY.GDP.PCAP.CD?locations=BR"),
    "unemployment": (lambda: fetch_sidra("t/6381/n1/all/v/4099/p/all"),
                     "IBGE SIDRA 6381 (PNAD Continua): unemployment rate, rolling quarter, %",
                     "https://sidra.ibge.gov.br/tabela/6381"),
    # Inflation
    "ipca_12m": (lambda: fetch_sidra("t/1737/n1/all/v/2265/p/all"),
                 "IBGE SIDRA 1737: IPCA, accumulated 12-month change, %",
                 "https://sidra.ibge.gov.br/tabela/1737"),
    "ipca_m": (lambda: fetch_sgs(433, "1994-06-01", _saved("ipca_m")),
               "BCB SGS 433: IPCA monthly % change (deflator for the real exchange rate; cross-check of IBGE's 12-month figure)",
               "https://www3.bcb.gov.br/sgspub/ (series 433)"),
    "core_ex0_m": (lambda: fetch_sgs(11427, "1994-01-01", _saved("core_ex0_m")),
                   "BCB SGS 11427: IPCA core by exclusion, ex regulated prices and food at home (IPCA-EX0), monthly % change",
                   "https://www3.bcb.gov.br/sgspub/ (series 11427)"),
    # Rates
    "selic_target": (lambda: fetch_sgs(432, "1994-01-01", _saved("selic_target")),
                     "BCB SGS 432: Selic target rate set by Copom, % p.a. (daily)",
                     "https://www.bcb.gov.br/controleinflacao/historicotaxasjuros"),
    "focus_ipca12m": (lambda: fetch_focus_ipca12m("2001-01-01"),
                      "BCB Focus survey: median expected IPCA inflation over the next 12 months, % (smoothed)",
                      "https://www.bcb.gov.br/publicacoes/focus"),
    "ntnf": (lambda: fetch_tesouro_ntnf(_saved_ntnf),
             "Tesouro Direto: NTN-F (Tesouro Prefixado com Juros Semestrais) buy rates, % p.a., daily "
             "(history file; official price feed for the latest day if the file is unavailable)",
             "https://www.tesourodireto.com.br/produtos/dados-sobre-titulos/rendimento-dos-titulos"),
    # Fiscal
    "gross_debt": (lambda: fetch_sgs(13762, "1994-01-01", _saved("gross_debt")),
                   "BCB SGS 13762: general government gross debt (DBGG), % of GDP",
                   "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"),
    "primary_nfsp_12m": (lambda: fetch_sgs(5793, "1994-01-01", _saved("primary_nfsp_12m")),
                         "BCB SGS 5793: consolidated public sector primary borrowing requirement (NFSP), 12-month, % of GDP (positive = deficit)",
                         "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"),
    # External
    "current_account_12m": (lambda: fetch_sgs(23079, "1994-01-01", _saved("current_account_12m")),
                            "BCB SGS 23079: current account, 12-month sum, % of GDP",
                            "https://www.bcb.gov.br/estatisticas/estatisticassetorexterno"),
}
