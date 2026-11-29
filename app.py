"""Brazil Macro Monitor: single-file Streamlit app.

    pip install -r requirements.txt
    streamlit run app.py

Nine charts on Brazil's economy built from primary sources (Banco Central do Brasil,
IBGE, Tesouro Nacional, BIS, World Bank). The app re-fetches every source at most every
REFRESH_HOURS (default 6) and keeps the latest copy in data/raw/; until the first
successful fetch it uses the bundled snapshot.csv (28 Nov 2026).

Sections of this file:
  1. Source fetchers and parsers
  2. Registry of raw series
  3. Transformations and chart definitions
  4. Refresh pipeline (fetch -> cache -> state -> log)
  5. Streamlit page
"""
from __future__ import annotations

import copy
import csv
import io
import json
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st


# ============================================================================
# 1. SOURCE FETCHERS AND PARSERS
# ============================================================================
import pandas as pd

HEADERS = {"User-Agent": "brazil-macro-dashboard/1.0 (educational project)"}
TIMEOUT = 60


def _get(url: str, *, params=None, headers=None, retries: int = 3, empty_404: bool = False):
    """GET with retries. With empty_404=True a 404 returns None (BCB SGS answers 404
    'Value(s) not found' for a date window before a series begins)."""
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers={**HEADERS, **(headers or {})}, timeout=TIMEOUT)
            if empty_404 and r.status_code == 404:
                return None
            r.raise_for_status()
            return r
        except requests.RequestException as e:  # retry transient errors
            last = e
            if attempt < retries - 1:
                time.sleep(1 + attempt)
    raise RuntimeError(f"GET failed after {retries} attempts: {url} ({last})")


# --------------------------------------------------------------------------- BCB SGS
SGS_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"


def parse_sgs(payload: list[dict]) -> pd.Series:
    """[{"data": "dd/mm/yyyy", "valor": "1.23"}, ...] -> Series."""
    if not payload:
        return pd.Series(dtype=float)
    df = pd.DataFrame(payload)
    idx = pd.to_datetime(df["data"], format="%d/%m/%Y")
    return pd.Series(pd.to_numeric(df["valor"], errors="coerce").values, index=idx).dropna().sort_index()


def fetch_sgs(code: int, start: str = "2000-01-01") -> pd.Series:
    """Fetch a full SGS series. Since March 2025 the API requires a date window
    of at most 10 years per request, so we query in 10-year chunks."""
    start_d = pd.Timestamp(start).date()
    end_d = date.today()
    parts = []
    s = start_d
    while s <= end_d:
        e = min(date(s.year + 9, 12, 31), end_d)
        r = _get(SGS_URL.format(code=code), params={
            "formato": "json",
            "dataInicial": s.strftime("%d/%m/%Y"),
            "dataFinal": e.strftime("%d/%m/%Y"),
        }, empty_404=True)
        if r is not None:                 # None = no observations in this window
            parts.append(parse_sgs(r.json()))
        s = date(e.year + 1, 1, 1)
    parts = [x for x in parts if len(x)]
    if not parts:
        raise RuntimeError(f"SGS {code}: no observations since {start}")
    out = pd.concat(parts).sort_index()
    out = out[~out.index.duplicated(keep="last")]
    # Some SGS series (e.g. 432, Selic target) carry the current value forward
    # to future dates; drop anything after today.
    return out[out.index <= pd.Timestamp(end_d)]


# --------------------------------------------------------------------------- BCB Focus
FOCUS_URL = ("https://olinda.bcb.gov.br/olinda/servico/Expectativas/versao/v1/odata/"
             "ExpectativasMercadoInflacao12Meses")


def parse_focus(payload: dict) -> pd.Series:
    rows = payload.get("value", [])
    if not rows:
        return pd.Series(dtype=float)
    df = pd.DataFrame(rows)
    return pd.Series(df["Mediana"].astype(float).values, index=pd.to_datetime(df["Data"])).sort_index()


def fetch_focus_ipca12m(start: str = "2009-01-01") -> pd.Series:
    """Median market expectation for IPCA inflation over the next 12 months
    (smoothed series, all respondents: Suavizada='S', baseCalculo=0)."""
    flt = (f"Indicador eq 'IPCA' and Suavizada eq 'S' and baseCalculo eq 0 "
           f"and Data ge '{start}'")
    # Olinda rejects '+' for spaces (what requests' params= would send), so
    # build the query string by hand with %20.
    q = "&".join(f"{k}={quote(str(v), safe=',')}" for k, v in {
        "$format": "json", "$select": "Data,Mediana", "$filter": flt,
        "$orderby": "Data", "$top": 100000}.items())
    r = _get(f"{FOCUS_URL}?{q}")
    return parse_focus(r.json())


# --------------------------------------------------------------------------- IBGE SIDRA
SIDRA_URL = "https://apisidra.ibge.gov.br/values/{path}"
_PERIOD_NAMES = {"Mês", "Trimestre", "Trimestre Móvel", "Ano"}


def _sidra_period_to_ts(code: str, kind: str) -> pd.Timestamp:
    if kind == "Ano":
        return pd.Timestamp(f"{code}-12-31")
    if kind == "Trimestre":  # YYYYQQ, e.g. 202602 = 2nd quarter 2026
        y, q = int(code[:4]), int(code[4:])
        return pd.Period(year=y, quarter=q, freq="Q").to_timestamp(how="end").normalize()
    # Monthly, and moving quarters labelled by their last month (YYYYMM)
    return pd.Period(f"{code[:4]}-{code[4:]}", freq="M").to_timestamp(how="end").normalize()


def parse_sidra(payload: list[dict]) -> pd.Series:
    header, rows = payload[0], payload[1:]
    pcol = next(k for k in header if k.endswith("C") and k[:-1] + "N" in header
                and header[k[:-1] + "N"] in _PERIOD_NAMES)
    kind = header[pcol[:-1] + "N"]
    vals, idx = [], []
    for row in rows:
        try:
            v = float(row["V"])
        except (TypeError, ValueError):  # '...' or '-' = not available
            continue
        idx.append(_sidra_period_to_ts(row[pcol], kind))
        vals.append(v)
    return pd.Series(vals, index=pd.DatetimeIndex(idx)).sort_index()


def fetch_sidra(path: str) -> pd.Series:
    return parse_sidra(_get(SIDRA_URL.format(path=path)).json())


# --------------------------------------------------------------------------- BIS
BIS_URL = "https://stats.bis.org/api/v2/data/dataflow/BIS/WS_EER/1.0/M.R.B.BR"


def parse_bis_csv(text: str) -> pd.Series:
    df = pd.read_csv(io.StringIO(text))
    idx = pd.PeriodIndex(df["TIME_PERIOD"], freq="M").to_timestamp(how="end").normalize()
    return pd.Series(pd.to_numeric(df["OBS_VALUE"], errors="coerce").values, index=idx).dropna().sort_index()


def fetch_bis_reer(start: str = "2000-01") -> pd.Series:
    r = _get(BIS_URL, params={"startPeriod": start},
             headers={"Accept": "application/vnd.sdmx.data+csv;version=1.0.0"})
    return parse_bis_csv(r.text)


# --------------------------------------------------------------------------- Tesouro Direto
TESOURO_URL = ("https://www.tesourotransparente.gov.br/ckan/dataset/"
               "df56aa42-484a-4a59-8184-7676580c81e3/resource/"
               "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/precotaxatesourodireto.csv")
NTNF = "Tesouro Prefixado com Juros Semestrais"  # NTN-F, nominal fixed-rate bond


def parse_tesouro_csv(text: str, start: str = "1994-01-01") -> pd.DataFrame:
    df = pd.read_csv(io.StringIO(text), sep=";", decimal=",")
    df = df[df["Tipo Titulo"] == NTNF]
    out = pd.DataFrame({
        "date": pd.to_datetime(df["Data Base"], format="%d/%m/%Y"),
        "maturity": pd.to_datetime(df["Data Vencimento"], format="%d/%m/%Y"),
        "rate": pd.to_numeric(df["Taxa Compra Manha"], errors="coerce"),
    })
    out = out[(out["rate"] > 0) & (out["date"] >= pd.Timestamp(start))]
    return out.sort_values(["date", "maturity"]).reset_index(drop=True)


def fetch_tesouro_ntnf() -> pd.DataFrame:
    r = _get(TESOURO_URL)
    r.encoding = "latin-1" if r.encoding is None else r.encoding
    return parse_tesouro_csv(r.text)


# --------------------------------------------------------------------------- World Bank
WB_URL = "https://api.worldbank.org/v2/country/BRA/indicator/{ind}"


def parse_worldbank(payload: list) -> pd.Series:
    rows = [r for r in payload[1] if r.get("value") is not None]
    idx = pd.to_datetime([f"{r['date']}-12-31" for r in rows])
    return pd.Series([float(r["value"]) for r in rows], index=idx).sort_index()


def fetch_worldbank(indicator: str) -> pd.Series:
    r = _get(WB_URL.format(ind=indicator), params={"format": "json", "date": "1990:2030", "per_page": 200})
    return parse_worldbank(r.json())


# --------------------------------------------------------------------------- FRED (St. Louis Fed)
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def parse_fred_csv(text: str) -> pd.Series:
    """FRED CSV: observation_date,<ID>. Missing months are '.' or blank -> NaN (kept, so gaps are visible)."""
    df = pd.read_csv(io.StringIO(text))
    idx = pd.PeriodIndex(pd.to_datetime(df.iloc[:, 0]), freq="M").to_timestamp(how="end").normalize()
    return pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values, index=idx).sort_index()


def fetch_fred(series_id: str, start: str) -> pd.Series:
    return parse_fred_csv(_get(FRED_URL, params={"id": series_id, "cosd": start}).text)


def fetch_usdbrl_monthly(start: str = "1994-07-01") -> pd.Series:
    """BCB SGS 1 (PTAX, BRL per USD, sell, daily) -> monthly average, indexed at month-end.
    The current month is an average of the days published so far."""
    d = fetch_sgs(1, start)
    m = d.groupby(d.index.to_period("M")).mean()
    m.index = m.index.to_timestamp(how="end").normalize()
    return m


# ============================================================================
# 2. REGISTRY OF RAW SERIES
# ============================================================================
RAW = {
    # Exchange rate
    "bis_reer": (lambda: fetch_bis_reer("1994-01"),
                 "BIS real effective exchange rate, broad basket (64 economies), 2020=100",
                 "https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR"),
    "usdbrl_m": (lambda: fetch_usdbrl_monthly("1994-07-01"),
                 "BCB SGS 1: BRL per USD, PTAX sell rate, monthly average of daily quotes",
                 "https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes"),
    "us_cpi": (lambda: fetch_fred("CPIAUCNS", "1994-06-01"),
               "US CPI-U, all items, not seasonally adjusted (BLS, via FRED series CPIAUCNS)",
               "https://fred.stlouisfed.org/series/CPIAUCNS"),
    # Activity
    "gdp_yoy": (lambda: fetch_sidra("t/5932/n1/all/v/6561/p/all/c11255/90707"),
                "IBGE SIDRA 5932: real GDP, % change vs same quarter of previous year",
                "https://sidra.ibge.gov.br/tabela/5932"),
    "ibcbr_sa": (lambda: fetch_sgs(24364, "1994-01-01"),
                 "BCB SGS 24364: IBC-Br economic activity index, seasonally adjusted (2002=100)",
                 "https://www3.bcb.gov.br/sgspub/ (series 24364)"),
    "gdp_usd_monthly": (lambda: fetch_sgs(4385, "1993-01-01"),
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
    "ipca_m": (lambda: fetch_sgs(433, "1994-06-01"),
               "BCB SGS 433: IPCA monthly % change (deflator for the real exchange rate; cross-check of IBGE's 12-month figure)",
               "https://www3.bcb.gov.br/sgspub/ (series 433)"),
    "core_ms_m": (lambda: fetch_sgs(4466, "1994-01-01"),
                  "BCB SGS 4466: IPCA core, smoothed trimmed means (IPCA-MS), monthly % change",
                  "https://www3.bcb.gov.br/sgspub/ (series 4466)"),
    "core_ex0_m": (lambda: fetch_sgs(11427, "1994-01-01"),
                   "BCB SGS 11427: IPCA core by exclusion, ex regulated prices and food at home (IPCA-EX0), monthly % change",
                   "https://www3.bcb.gov.br/sgspub/ (series 11427)"),
    # Rates
    "selic_target": (lambda: fetch_sgs(432, "1994-01-01"),
                     "BCB SGS 432: Selic target rate set by Copom, % p.a. (daily)",
                     "https://www.bcb.gov.br/controleinflacao/historicotaxasjuros"),
    "focus_ipca12m": (lambda: fetch_focus_ipca12m("2001-01-01"),
                      "BCB Focus survey: median expected IPCA inflation over the next 12 months, % (smoothed)",
                      "https://www.bcb.gov.br/publicacoes/focus"),
    "ntnf": (fetch_tesouro_ntnf,
             "Tesouro Direto: NTN-F (Tesouro Prefixado com Juros Semestrais) buy rates, % p.a., daily",
             "https://www.tesourodireto.com.br/titulos/precos-e-taxas.htm"),
    # Fiscal
    "gross_debt": (lambda: fetch_sgs(13762, "1994-01-01"),
                   "BCB SGS 13762: general government gross debt (DBGG), % of GDP",
                   "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"),
    "primary_nfsp_12m": (lambda: fetch_sgs(5793, "1994-01-01"),
                         "BCB SGS 5793: consolidated public sector primary borrowing requirement (NFSP), 12-month, % of GDP (positive = deficit)",
                         "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"),
    # External
    "current_account_12m": (lambda: fetch_sgs(23079, "1994-01-01"),
                            "BCB SGS 23079: current account, 12-month sum, % of GDP",
                            "https://www.bcb.gov.br/estatisticas/estatisticassetorexterno"),
}

# ============================================================================
# 3. TRANSFORMATIONS AND CHART DEFINITIONS
# ============================================================================
import numpy as np
import pandas as pd

PLANO_REAL = pd.Timestamp("1994-07-31")    # first month of the Plano Real
DISPLAY_START = PLANO_REAL                 # every chart starts here (or at its first observation)
FIRST_FULL_12M = pd.Timestamp("1995-06-30")  # first 12-month window entirely inside the Plano Real

# CMN inflation targets (centre, tolerance band +/- pp). Since 2025 the 3% target
# is assessed continuously (rolling 12 months) rather than per calendar year.
INFLATION_TARGETS = {
    1999: (8.0, 2.0), 2000: (6.0, 2.0), 2001: (4.0, 2.0), 2002: (3.5, 2.0),
    2003: (4.0, 2.5), 2004: (5.5, 2.5), 2005: (4.5, 2.5),
    **{y: (4.5, 2.0) for y in range(2006, 2017)},
    2017: (4.5, 1.5), 2018: (4.5, 1.5), 2019: (4.25, 1.5), 2020: (4.0, 1.5),
    2021: (3.75, 1.5), 2022: (3.5, 1.5), 2023: (3.25, 1.5), 2024: (3.0, 1.5),
}
CONTINUOUS_TARGET = (3.0, 1.5)  # 2025 onwards
TARGETING_START = pd.Timestamp("1999-06-30")  # inflation-targeting regime adopted in June 1999


# ----------------------------------------------------------------- helpers
def month_end(s: pd.Series, how: str = "last") -> pd.Series:
    s = s.dropna()
    g = s.groupby(s.index.to_period("M"))
    out = g.last() if how == "last" else g.mean()
    out.index = out.index.to_timestamp(how="end").normalize()
    return out


def compound_12m(monthly_pct: pd.Series) -> pd.Series:
    """Accumulated 12-month % change from monthly % changes."""
    f = 1 + monthly_pct / 100
    return (f.rolling(12).apply(np.prod, raw=True) - 1) * 100


def _xy(s: pd.Series, start=DISPLAY_START, nd: int = 2):
    s = s[s.index >= start].dropna()
    return [d.strftime("%Y-%m-%d") for d in s.index], [round(float(v), nd) for v in s.values]


def _latest(s: pd.Series):
    s = s.dropna()
    return s.index[-1], float(s.iloc[-1])


def _fmt_month(ts: pd.Timestamp) -> str:
    return ts.strftime("%b %Y")


def _fmt_quarter(ts: pd.Timestamp) -> str:
    return f"Q{ts.quarter} {ts.year}"


def ten_year_yield(ntnf: pd.DataFrame) -> pd.DataFrame:
    """Approximate 10-year nominal yield from Tesouro Direto NTN-F rates.

    For each date, linearly interpolate the buy rate at exactly 10.0 years to
    maturity between the two NTN-F bonds that bracket it. If no bond is longer
    than 10 years, use the longest available bond (flagged as 'longest')."""
    df = ntnf.copy()
    df["yrs"] = (df["maturity"] - df["date"]).dt.days / 365.25
    out = []
    for d, g in df.groupby("date"):
        g = g.sort_values("yrs")
        lo, hi = g[g["yrs"] <= 10], g[g["yrs"] > 10]
        if len(lo) and len(hi):
            a, b = lo.iloc[-1], hi.iloc[0]
            w = (10 - a.yrs) / (b.yrs - a.yrs)
            out.append((d, a.rate + w * (b.rate - a.rate), round(b.yrs, 1), "interpolated"))
        else:
            last = g.iloc[-1]
            out.append((d, last.rate, round(last.yrs, 1), "longest"))
    return pd.DataFrame(out, columns=["date", "yield", "max_yrs", "method"]).set_index("date")


def monthly_population(wb_pop: pd.Series, until: pd.Timestamp) -> pd.Series:
    """World Bank mid-year population -> monthly, log-linear interpolation;
    extended past the last year at the last observed annual growth rate."""
    pts = pd.Series(wb_pop.values, index=[pd.Timestamp(f"{d.year}-07-01") for d in wb_pop.index])
    g = pts.iloc[-1] / pts.iloc[-2]
    y = pts.index[-1].year
    while pts.index[-1] < until:
        y += 1
        pts.loc[pd.Timestamp(f"{y}-07-01")] = pts.iloc[-1] * g
    idx = pd.date_range(pts.index[0], pts.index[-1], freq="MS")
    logp = np.log(pts).reindex(pts.index.union(idx)).interpolate(method="time")
    m = np.exp(logp.reindex(idx))
    m.index = m.index.to_period("M").to_timestamp(how="end").normalize()
    return m


def target_band(index: pd.DatetimeIndex):
    centre, lo, hi = [], [], []
    for d in index:
        c, t = INFLATION_TARGETS.get(d.year, CONTINUOUS_TARGET) if d.year < 2025 else CONTINUOUS_TARGET
        centre.append(c); lo.append(c - t); hi.append(c + t)
    return pd.Series(centre, index), pd.Series(lo, index), pd.Series(hi, index)


# ----------------------------------------------------------------- charts
MONTHLY_KEYS = ("bis_reer", "ibcbr_sa", "gdp_usd_monthly", "unemployment", "ipca_12m", "ipca_m", "core_ms_m",
                "core_ex0_m", "gross_debt", "primary_nfsp_12m", "current_account_12m", "usdbrl_m", "us_cpi")


def _monthly_to_month_end(s: pd.Series) -> pd.Series:
    """BCB SGS dates monthly values on the 1st, IBGE/BIS/FRED parsers on the last day of the month.
    Put every monthly series on month-end dates so '12 months earlier' lookups line up."""
    out = s.copy()
    out.index = out.index.to_period("M").to_timestamp(how="end").normalize()
    return out.groupby(level=0).last().sort_index()


def build_charts(raw: dict) -> tuple[list[dict], list[dict]]:
    charts, checks = [], []
    raw = {k: (_monthly_to_month_end(v) if k in MONTHLY_KEYS else v) for k, v in raw.items()}

    # 1 ---------------------------------------------------- Real exchange rate
    # Bilateral real exchange rate q = E x P_US / P_BR (E = BRL per USD, monthly average PTAX),
    # normalised so that its average since the Plano Real (Jul 1994) = 100.
    E = raw["usdbrl_m"]
    cpi_us = raw["us_cpi"].copy()
    gaps_us = [d.strftime("%b %Y") for d in cpi_us[cpi_us.isna()].index]
    cpi_us = np.exp(np.log(cpi_us).interpolate(limit_area="inside"))   # fill isolated missing months
    ipm = raw["ipca_m"].copy()
    ipm.index = ipm.index.to_period("M").to_timestamp(how="end").normalize()
    p_br = (1 + ipm[ipm.index >= PLANO_REAL] / 100).cumprod()           # IPCA index, Jun 1994 = 1
    q = (E * cpi_us.reindex(E.index) / p_br.reindex(E.index)).dropna()
    q = q[q.index >= PLANO_REAL]
    rer = 100 * q / q.mean()
    sd = rer.std()
    reer_inv = 1 / raw["bis_reer"][raw["bis_reer"].index >= PLANO_REAL]  # invert: higher = weaker real
    reer_n = 100 * reer_inv / reer_inv.mean()
    d_q, v_q = _latest(rer)
    d_e, v_e = _latest(reer_n)
    x, y = _xy(rer, PLANO_REAL, nd=1)
    ex, ey = _xy(reer_n, PLANO_REAL, nd=1)
    gap = v_q - 100
    charts.append({
        "id": "reer",
        "title": "Real exchange rate vs. long-run average",
        "question": "Is the real over- or undervalued?",
        "traces": [
            {"name": "±1 s.d.", "x": [x[0], x[-1]], "lo": [round(100 - sd, 2)] * 2,
             "hi": [round(100 + sd, 2)] * 2, "type": "band"},
            {"name": "Real exchange rate (BRL/USD)", "x": x, "y": y, "type": "line", "slot": 1},
            {"name": "Real effective (trade-weighted)", "x": ex, "y": ey, "type": "line", "slot": 2, "thin": True,
             "hidden": True},
        ],
        "refs": [{"y": 100, "label": "Long-run average = 100"}],
        "kpis": [
            {"label": "Real exchange rate", "value": f"{v_q:,.0f}", "date": _fmt_month(d_q)},
            {"label": "vs. long-run average", "value": f"{gap:+,.1f}%",
             "note": "real weaker than average (undervalued)" if gap > 0 else "real stronger than average (overvalued)"},
            {"label": "Nominal BRL per USD", "value": f"{E.dropna().iloc[-1]:,.2f}",
             "date": f"{_fmt_month(E.dropna().index[-1])} average"
                     + (", month to date" if E.dropna().index[-1].to_period("M") == pd.Timestamp.today().to_period("M") else "")},
        ],
        "meta": {
            "units": f"Index, average {PLANO_REAL.strftime('%b %Y')}–{d_q.strftime('%b %Y')} = 100",
            "frequency": "Monthly",
            "sources": [["Banco Central do Brasil, BRL/USD PTAX sell rate, daily (SGS 1)", "https://www.bcb.gov.br/estabilidadefinanceira/historicocotacoes"],
                        ["IBGE IPCA via Banco Central do Brasil, monthly % change (SGS 433)", "https://sidra.ibge.gov.br/tabela/1737"],
                        ["US Bureau of Labor Statistics CPI-U, NSA, via St. Louis Fed FRED (CPIAUCNS)", "https://fred.stlouisfed.org/series/CPIAUCNS"],
                        ["BIS real effective exchange rate, broad, CPI-based (WS_EER, M.R.B.BR)", "https://data.bis.org/topics/EER/BIS%2CWS_EER%2C1.0/M.R.B.BR"]],
            "latest": f"Real exchange rate {_fmt_month(d_q)} · Real effective {_fmt_month(d_e)} (hidden by default; click its legend entry to show)",
            "transform": "Real exchange rate = E × CPI(US) / IPCA(Brazil), where E is the monthly average of the "
                         "daily PTAX rate in BRL per USD and the IPCA index is compounded from monthly changes "
                         "(June 1994 = base). The series is divided by its own average since the launch of the "
                         "Plano Real (July 1994) and multiplied by 100, so 100 = long-run average. The band is ±1 "
                         "standard deviation. Real effective: the BIS broad index (64 trading partners) is inverted "
                         "(1/x) to share the same direction, then rescaled the same way."
                         + (f" US CPI missing for {', '.join(gaps_us)} (US government shutdown) is filled by "
                            f"log-linear interpolation." if gaps_us else ""),
            "convention": "Quoted like the market rate, in BRL per USD: above 100 = the real is weaker than its "
                          "long-run average in real terms (undervalued); below 100 = stronger (overvalued). The "
                          "1994–98 crawling-peg years, when the real was very strong, pull the average down.",
        },
        "yfmt": ",.0f",
    })
    # 2 ---------------------------------------------------- Real GDP growth + IBC-Br
    gdp = raw["gdp_yoy"]
    ibc = raw["ibcbr_sa"]
    ibc_yoy = ibc.pct_change(12, fill_method=None) * 100
    d_g, v_g = _latest(gdp)
    d_i, v_i = _latest(ibc_yoy)
    gx, gy = _xy(gdp, nd=1)
    ix, iy = _xy(ibc_yoy, nd=2)
    charts.append({
        "id": "growth",
        "title": "Real GDP growth and IBC-Br",
        "question": "Is the economy speeding up or slowing down?",
        "traces": [
            {"name": "Real GDP, % y/y (quarterly)", "x": gx, "y": gy, "type": "bar", "slot": 1},
            {"name": "IBC-Br, % y/y (monthly)", "x": ix, "y": iy, "type": "line", "slot": 2},
        ],
        "refs": [{"y": 0, "label": ""}],
        "kpis": [
            {"label": "Real GDP, y/y", "value": f"{v_g:+.1f}%", "date": _fmt_quarter(d_g)},
            {"label": "IBC-Br, y/y", "value": f"{v_i:+.1f}%", "date": _fmt_month(d_i)},
        ],
        "meta": {
            "units": "% change vs. same period of previous year",
            "frequency": "GDP: quarterly · IBC-Br: monthly",
            "sources": [["IBGE, Quarterly National Accounts (SIDRA table 5932)", "https://sidra.ibge.gov.br/tabela/5932"],
                        ["Banco Central do Brasil, IBC-Br (SGS 24364)", "https://www3.bcb.gov.br/sgspub/"]],
            "latest": f"GDP {_fmt_quarter(d_g)} · IBC-Br {_fmt_month(d_i)}",
            "transform": "GDP: published by IBGE as % y/y (no transformation). IBC-Br: year-on-year % change "
                         "computed from the seasonally adjusted index (2002 = 100). IBC-Br is the central bank's "
                         "monthly proxy for GDP and arrives ~2 months after the month ends.",
            "convention": "",
        },
        "yfmt": ".0f",
    })

    # 3 ---------------------------------------------------- GDP per capita, US$
    gdp_usd_12m = raw["gdp_usd_monthly"].rolling(12).sum() * 1e6
    gdp_usd_12m.index = gdp_usd_12m.index.to_period("M").to_timestamp(how="end").normalize()
    pop_m = monthly_population(raw["wb_pop"], gdp_usd_12m.index[-1])
    gdppc = (gdp_usd_12m / pop_m.reindex(gdp_usd_12m.index)).dropna()
    wb = raw["wb_gdppc_usd"]
    d_pc, v_pc = _latest(gdppc)
    yr_ago = gdppc.get(d_pc - pd.offsets.MonthEnd(12))
    peak_d = gdppc.idxmax()
    px, py = _xy(gdppc, nd=0)
    wx, wy = _xy(wb, nd=0)
    charts.append({
        "id": "gdppc",
        "title": "GDP per capita in US dollars",
        "question": "Are Brazilians richer or poorer in hard-currency terms?",
        "traces": [
            {"name": "Rolling 12 months", "x": px, "y": py,
             "type": "line", "slot": 1},
            {"name": "Calendar year", "x": wx, "y": wy, "type": "markers", "slot": 2},
        ],
        "refs": [],
        "kpis": [
            {"label": "Latest, 12-month", "value": f"${v_pc:,.0f}", "date": _fmt_month(d_pc)},
            {"label": "vs. 12 months earlier", "value": f"{(v_pc / yr_ago - 1) * 100:+.1f}%" if yr_ago else "n/a"},
            {"label": "Peak", "value": f"${gdppc.max():,.0f}", "date": _fmt_month(peak_d)},
        ],
        "meta": {
            "units": "Current US$ per person",
            "frequency": "Monthly (rolling 12-month sum); World Bank points annual",
            "sources": [["Banco Central do Brasil, monthly GDP in US$ (SGS 4385)", "https://www3.bcb.gov.br/sgspub/"],
                        ["World Bank WDI, population SP.POP.TOTL", "https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR"],
                        ["World Bank WDI, GDP per capita NY.GDP.PCAP.CD (cross-check)", "https://data.worldbank.org/indicator/NY.GDP.PCAP.CD?locations=BR"]],
            "latest": _fmt_month(d_pc),
            "transform": "Sum of the last 12 monthly GDP values in US$ (BCB converts each month at that month's "
                         "average exchange rate), divided by population. World Bank mid-year population is "
                         "interpolated to monthly (log-linear) and extended past the latest year at its last "
                         "annual growth rate. Dots: World Bank annual GDP per capita for each calendar "
                         "year, plotted to validate the calculation.",
            "convention": "Nominal US dollars: the line moves with real growth, with the BRL/USD exchange rate and "
                          "with US inflation. A drop can mean a weaker real rather than lower output.",
        },
        "yfmt": "$,.0f",
    })
    wb_last = wb.dropna()
    if len(wb_last):
        y_last = wb_last.index[-1].year
        ours = gdppc.get(pd.Timestamp(f"{y_last}-12-31"))
        if ours is not None:
            diff = (ours / wb_last.iloc[-1] - 1) * 100
            checks.append({"check": f"GDP per capita {y_last}: our calculation vs World Bank",
                           "ours": f"${ours:,.0f}", "reference": f"${wb_last.iloc[-1]:,.0f}",
                           "diff": f"{diff:+.2f}%", "pass": bool(abs(diff) < 2.0)})

    # 4 ---------------------------------------------------- Unemployment
    un = raw["unemployment"]
    d_u, v_u = _latest(un)
    u_prev = un.get(d_u - pd.offsets.MonthEnd(12))
    ux, uy = _xy(un, nd=1)
    charts.append({
        "id": "unemp",
        "title": "Unemployment rate",
        "question": "Is the labour market tightening or loosening?",
        "traces": [{"name": "Unemployment rate", "x": ux, "y": uy, "type": "line", "slot": 1}],
        "refs": [],
        "kpis": [
            {"label": "Latest", "value": f"{v_u:.1f}%", "date": f"rolling quarter to {_fmt_month(d_u)}"},
            {"label": "12 months earlier", "value": f"{u_prev:.1f}%" if u_prev is not None else "n/a"},
            {"label": "Lowest since 2012", "value": f"{un.min():.1f}%", "date": _fmt_month(un[un == un.min()].index[-1])},
        ],
        "meta": {
            "units": "% of the labour force (people aged 14+)",
            "frequency": "Monthly, rolling 3-month average (PNAD Contínua 'trimestre móvel')",
            "sources": [["IBGE, PNAD Contínua (SIDRA table 6381)", "https://sidra.ibge.gov.br/tabela/6381"]],
            "latest": f"Rolling quarter ending {_fmt_month(d_u)}",
            "transform": "None. Not seasonally adjusted, so the rate rises every Q1. Compare with the same "
                         "month a year earlier. Series begins in 2012 (start of PNAD Contínua).",
            "convention": "",
        },
        "yfmt": ".0f",
    })

    # 5 ---------------------------------------------------- Inflation
    ipca = raw["ipca_12m"]
    ms12 = compound_12m(raw["core_ms_m"])
    ex012 = compound_12m(raw["core_ex0_m"])
    ms12.index = ms12.index.to_period("M").to_timestamp(how="end").normalize()
    ex012.index = ex012.index.to_period("M").to_timestamp(how="end").normalize()
    # 12-month rates only from Jun 1995: earlier windows include pre-Real hyperinflation months
    ipca, ms12, ex012 = (x[x.index >= FIRST_FULL_12M] for x in (ipca, ms12, ex012))
    band_idx = pd.date_range(TARGETING_START, ipca.index[-1], freq="ME")
    c, lo, hi = target_band(band_idx)
    d_p, v_p = _latest(ipca)
    d_c, v_c = _latest(ms12)
    bx = [d.strftime("%Y-%m-%d") for d in band_idx]
    charts.append({
        "id": "inflation",
        "title": "Headline and core inflation vs. target",
        "question": "Is inflation inside the central bank's target band?",
        "traces": [
            {"name": "Target tolerance band", "x": bx, "lo": lo.round(2).tolist(), "hi": hi.round(2).tolist(),
             "type": "band", "shape": "hv"},
            {"name": "Target centre", "x": bx, "y": c.round(2).tolist(), "type": "line", "dash": "dot",
             "neutral": True, "shape": "hv"},
            {"name": "IPCA headline", "x": _xy(ipca)[0], "y": _xy(ipca)[1], "type": "line", "slot": 1},
            {"name": "Core: trimmed mean (IPCA-MS)", "x": _xy(ms12)[0], "y": _xy(ms12)[1], "type": "line", "slot": 2},
            {"name": "Core: ex-food & regulated (IPCA-EX0)", "x": _xy(ex012)[0], "y": _xy(ex012)[1], "type": "line", "slot": 3},
        ],
        "refs": [],
        "kpis": [
            {"label": "IPCA, 12m", "value": f"{v_p:.2f}%", "date": _fmt_month(d_p)},
            {"label": "Core IPCA-MS, 12m", "value": f"{v_c:.2f}%", "date": _fmt_month(d_c)},
            {"label": "Target", "value": "3.0% ± 1.5 pp", "note": "continuous since 2025"},
        ],
        "meta": {
            "units": "% change over 12 months",
            "frequency": "Monthly",
            "sources": [["IBGE, IPCA (SIDRA table 1737)", "https://sidra.ibge.gov.br/tabela/1737"],
                        ["Banco Central do Brasil, core IPCA measures (SGS 4466, 11427)", "https://www3.bcb.gov.br/sgspub/"],
                        ["CMN inflation targets", "https://www.bcb.gov.br/controleinflacao/historicometas"]],
            "latest": _fmt_month(d_p),
            "transform": "Headline: 12-month accumulated change published by IBGE. Cores: BCB publishes monthly % "
                         "changes; 12-month rates are compounded here as Π(1 + m/100) − 1 over the last 12 months. "
                         "Lines start in June 1995, the first 12-month window entirely after the Plano Real (earlier "
                         "windows include the hyperinflation months, with 12-month rates above 1,000%). Target band: "
                         "inflation targeting began in June 1999; CMN annual targets through 2024 (final adjusted "
                         "values for 2003–04), continuous 3.0% ± 1.5 pp target from 2025.",
            "convention": "",
        },
        "yfmt": ".0f",
    })
    if "ipca_m" in raw:
        ours = compound_12m(raw["ipca_m"]).iloc[-1]
        diff = round(ours - v_p, 2) + 0.0
        checks.append({"check": f"IPCA 12m {_fmt_month(d_p)}: compounded from BCB monthly (SGS 433) vs IBGE published",
                       "ours": f"{ours:.2f}%", "reference": f"{v_p:.2f}%", "diff": f"{diff:+.2f} pp",
                       "pass": bool(abs(diff) < 0.05)})

    # 6 ---------------------------------------------------- Rates
    selic_d = raw["selic_target"]
    selic = month_end(selic_d)
    focus = month_end(raw["focus_ipca12m"])
    tenyr_daily = ten_year_yield(raw["ntnf"])
    # before ~2007 the longest NTN-F was far shorter than 10 years: show only proper ~10y points
    tenyr_daily = tenyr_daily[(tenyr_daily["method"] == "interpolated") | (tenyr_daily["max_yrs"] >= 8)]
    tenyr = month_end(tenyr_daily["yield"])
    real = ((1 + selic / 100) / (1 + focus.reindex(selic.index) / 100) - 1) * 100
    d_s, v_s = _latest(selic_d)
    d_t, v_t = _latest(tenyr_daily["yield"])
    d_r, v_r = _latest(real)
    d_f, v_f = _latest(raw["focus_ipca12m"])
    method_now = tenyr_daily["method"].iloc[-1]
    charts.append({
        "id": "rates",
        "title": "Selic, 10-year yield and real policy rate",
        "question": "How tight is monetary policy, and what does the market expect?",
        "traces": [
            {"name": "Selic target", "x": _xy(selic)[0], "y": _xy(selic)[1], "type": "line", "slot": 1, "shape": "hv"},
            {"name": "10-year yield", "x": _xy(tenyr)[0], "y": _xy(tenyr)[1], "type": "line", "slot": 2},
            {"name": "Real ex-ante policy rate", "x": _xy(real)[0], "y": _xy(real)[1], "type": "line", "slot": 3},
        ],
        "refs": [{"y": 0, "label": ""}],
        "kpis": [
            {"label": "Selic target", "value": f"{v_s:.2f}%", "date": d_s.strftime("%d %b %Y")},
            {"label": "10-year yield", "value": f"{v_t:.2f}%", "date": d_t.strftime("%d %b %Y")},
            {"label": "Real policy rate", "value": f"{v_r:.2f}%", "note": f"expected inflation {v_f:.2f}% ({d_f.strftime('%d %b')})"},
        ],
        "meta": {
            "units": "% per year",
            "frequency": "Daily source data, shown at month-end (latest month = latest available day)",
            "sources": [["Banco Central do Brasil, Selic target (SGS 432)", "https://www.bcb.gov.br/controleinflacao/historicotaxasjuros"],
                        ["Tesouro Nacional, Tesouro Direto rates (NTN-F)", "https://www.tesourotransparente.gov.br/ckan/dataset/taxas-dos-titulos-ofertados-pelo-tesouro-direto"],
                        ["Banco Central do Brasil, Focus survey (12-month-ahead IPCA)", "https://www.bcb.gov.br/publicacoes/focus"]],
            "latest": f"Selic {d_s.strftime('%d %b %Y')} · 10y {d_t.strftime('%d %b %Y')} · Focus {d_f.strftime('%d %b %Y')}",
            "transform": "10-year yield: Brazil has no official constant-maturity series, so the yield is "
                         "interpolated linearly at exactly 10 years between the two NTN-F bonds (nominal, "
                         "semi-annual coupon) that bracket it, using Tesouro Direto morning buy rates. Where no "
                         f"bond exceeds 10 years, the longest bond is used if it has at least 8 years left (currently: {method_now}); "
                         "the line starts when such a bond first exists (Tesouro Direto data begin in Dec 2004). "
                         "Real ex-ante policy rate = (1 + Selic) / (1 + median Focus expectation for IPCA "
                         "over the next 12 months) − 1.",
            "convention": "Rates are annualised (252 business-day convention in Brazil).",
        },
        "yfmt": ".0f",
    })

    # 7 ---------------------------------------------------- Gross debt
    debt = raw["gross_debt"]
    d_d, v_d = _latest(debt)
    d_prev = debt.get(d_d - pd.offsets.MonthEnd(12))
    charts.append({
        "id": "debt",
        "title": "General government gross debt",
        "question": "Is the public debt burden rising?",
        "traces": [{"name": "Gross debt (DBGG)", "x": _xy(debt)[0], "y": _xy(debt)[1], "type": "line", "slot": 1}],
        "refs": [],
        "kpis": [
            {"label": "Latest", "value": f"{v_d:.1f}% of GDP", "date": _fmt_month(d_d)},
            {"label": "12-month change", "value": f"{v_d - d_prev:+.1f} pp" if d_prev is not None else "n/a"},
        ],
        "meta": {
            "units": "% of GDP",
            "frequency": "Monthly",
            "sources": [["Banco Central do Brasil, fiscal statistics (SGS 13762)", "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"]],
            "latest": _fmt_month(d_d),
            "transform": "None. BCB methodology from 2008: federal, state and municipal governments, including "
                         "the central bank's repo operations; excludes state-owned companies. Denominator is "
                         "GDP over the last 12 months.",
            "convention": "The IMF definition (which counts all central-bank holdings of government bonds) gives a "
                          "higher ratio; this is the official Brazilian figure.",
        },
        "yfmt": ".0f",
    })

    # 8 ---------------------------------------------------- Primary balance
    prim = -raw["primary_nfsp_12m"]
    d_b, v_b = _latest(prim)
    charts.append({
        "id": "primary",
        "title": "Primary fiscal balance",
        "question": "Is the government running a surplus before interest?",
        "traces": [{"name": "Primary balance, 12 months", "x": _xy(prim)[0], "y": _xy(prim)[1], "type": "line",
                    "slot": 1}],
        "refs": [{"y": 0, "label": ""}],
        "kpis": [
            {"label": "Latest, 12 months", "value": f"{v_b:+.2f}% of GDP", "date": _fmt_month(d_b),
             "note": "surplus" if v_b > 0 else "deficit"},
        ],
        "meta": {
            "units": "% of GDP, 12-month sum",
            "frequency": "Monthly",
            "sources": [["Banco Central do Brasil, fiscal statistics, NFSP excluding FX valuation (SGS 5793)", "https://www.bcb.gov.br/estatisticas/estatisticasfiscais"]],
            "latest": _fmt_month(d_b),
            "transform": "Sign flipped. The BCB reports public-sector borrowing requirements (NFSP), where a "
                         "positive number is a deficit. This chart shows −NFSP, so a positive value is a surplus. "
                         "Consolidated public sector (central government, states and municipalities, and state-owned "
                         "companies), measured 'below the line' from financing.",
            "convention": "Primary balance excludes interest payments.",
        },
        "yfmt": ".1f",
    })

    # 9 ---------------------------------------------------- Current account
    ca = raw["current_account_12m"]
    ca = ca[ca.ne(0).cummax()]          # BCB pads the months before the first 12-month sum with zeros
    d_a, v_a = _latest(ca)
    charts.append({
        "id": "ca",
        "title": "Current account balance",
        "question": "Does Brazil rely more or less on foreign financing?",
        "traces": [{"name": "Current account, 12 months", "x": _xy(ca)[0], "y": _xy(ca)[1], "type": "line",
                    "slot": 1}],
        "refs": [{"y": 0, "label": ""}],
        "kpis": [
            {"label": "Latest, 12 months", "value": f"{v_a:+.2f}% of GDP", "date": _fmt_month(d_a),
             "note": "surplus" if v_a > 0 else "deficit"},
        ],
        "meta": {
            "units": "% of GDP, 12-month sum",
            "frequency": "Monthly",
            "sources": [["Banco Central do Brasil, external sector statistics (SGS 23079)", "https://www.bcb.gov.br/estatisticas/estatisticassetorexterno"]],
            "latest": _fmt_month(d_a),
            "transform": "None. Goods, services, primary and secondary income summed over 12 months, divided by "
                         "GDP in US$ over the same 12 months (BPM6 methodology).",
            "convention": "Negative = deficit (Brazil absorbs foreign savings).",
        },
        "yfmt": ".1f",
    })

    return charts, checks

# ============================================================================
# 4. REFRESH PIPELINE
# ============================================================================
import pandas as pd


ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
STATE = ROOT / "data" / "state.json"
LOGS = ROOT / "logs"
SNAPSHOT = ROOT / "snapshot.csv"  # bundled data (28 Nov 2026), used until the first fetch


# ------------------------------------------------------------------ cache I/O
def save_raw(key: str, obj) -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if isinstance(obj, pd.DataFrame):
        obj.to_csv(RAW_DIR / f"{key}.csv", index=False, date_format="%Y-%m-%d")
    else:
        obj.rename("value").to_csv(RAW_DIR / f"{key}.csv", index_label="date", date_format="%Y-%m-%d")


def _snapshot_rows(key: str) -> pd.DataFrame | None:
    if not SNAPSHOT.exists():
        return None
    snap = pd.read_csv(SNAPSHOT)
    df = snap[snap["series"] == key].drop(columns="series")
    if df.empty:
        return None
    if key == "ntnf":
        return df.rename(columns={"value": "rate"})[["date", "maturity", "rate"]]
    return df[["date", "value"]]


def load_raw(key: str):
    """Latest downloaded copy (data/raw), with any older history from the bundled snapshot
    prepended, so a cache saved under a later start date never truncates the charts."""
    p = RAW_DIR / f"{key}.csv"
    snap = _snapshot_rows(key)
    if p.exists():
        df = pd.read_csv(p)
        if snap is not None and len(df):
            older = snap[pd.to_datetime(snap["date"]) < pd.to_datetime(df["date"]).min()]
            df = pd.concat([older, df], ignore_index=True)
    elif snap is not None:
        df = snap
    else:
        return None
    if key == "ntnf":
        df["date"] = pd.to_datetime(df["date"])
        df["maturity"] = pd.to_datetime(df["maturity"])
        return df
    return pd.Series(df["value"].values, index=pd.to_datetime(df["date"]))


def load_all_raw() -> dict:
    out = {k: load_raw(k) for k in RAW}
    missing = [k for k, v in out.items() if v is None]
    if missing:
        raise FileNotFoundError(f"No cached data for: {', '.join(missing)}. Run `python refresh.py` first.")
    return out


def load_state() -> dict:
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def latest_obs(obj) -> tuple[str, float]:
    if isinstance(obj, pd.DataFrame):
        last = obj[obj["date"] == obj["date"].max()]
        return obj["date"].max().strftime("%Y-%m-%d"), float(last["rate"].iloc[-1])
    s = obj.dropna()
    return s.index[-1].strftime("%Y-%m-%d"), float(s.iloc[-1])


def fmt_time(iso: str | None) -> str:
    if not iso:
        return "never"
    t = datetime.fromisoformat(iso)
    brt = t.astimezone(ZoneInfo("America/Sao_Paulo"))
    return f"{t.strftime('%d %b %Y, %H:%M')} UTC ({brt.strftime('%H:%M')} Brasília)"


# ------------------------------------------------------------------ refresh
def run_refresh(offline: bool = False, trigger: str = "scheduled", log=print) -> dict:
    """Fetch every source (unless offline), cache it, update state and logs.

    A source that fails keeps its last cached copy and is reported in
    state['stale']. 'last_successful_refresh' only advances when every source
    succeeded."""
    now = datetime.now(timezone.utc)
    state = load_state()
    raw, status = {}, {}

    for key, (fetch, desc, check_url) in RAW.items():
        entry = {"description": desc, "check_url": check_url}
        obj = None
        if not offline:
            try:
                obj = fetch()
                if obj is None or len(obj) == 0:
                    raise ValueError("source returned no data")
                save_raw(key, obj)
                entry.update(status="ok", fetched_at=now.isoformat(timespec="seconds"))
                log(f"ok      {key}")
            except Exception as e:
                entry.update(status="failed", error=f"{type(e).__name__}: {e}")
                log(f"FAILED  {key}: {type(e).__name__}: {e}")
        if obj is None:
            obj = load_raw(key)
            if obj is None:
                raise RuntimeError(f"No data and no cache for {key}")
            prev = state.get("series", {}).get(key, {})
            entry["fetched_at"] = prev.get("fetched_at", "unknown")
            if offline:
                entry["status"] = "cached"
        entry["latest_date"], entry["latest_value"] = latest_obs(obj)
        raw[key] = obj
        status[key] = entry

    _, checks = build_charts(raw)
    failed = [k for k, v in status.items() if v["status"] == "failed"]
    all_ok = not offline and not failed
    if all_ok:
        state["last_successful_refresh"] = now.isoformat(timespec="seconds")
    state["last_attempt"] = now.isoformat(timespec="seconds")
    state["last_attempt_trigger"] = trigger
    shown = ", ".join(failed[:3]) + ("…" if len(failed) > 3 else "")
    state["last_attempt_status"] = ("offline rebuild" if offline else "ok" if all_ok else
                                    f"partial: {len(failed)} of {len(status)} sources failed ({shown})")
    state["stale"] = failed
    state["series"] = status
    state["checks"] = checks
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=2, ensure_ascii=False))
    _write_logs(now, state, status, failed, checks, trigger)
    return state


def _write_logs(now, state, status, failed, checks, trigger):
    LOGS.mkdir(exist_ok=True)
    log = LOGS / "refresh_log.csv"
    new = not log.exists()
    with log.open("a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["run_utc", "trigger", "status", "sources_ok", "sources_failed", "failed", "checks_passed"])
        w.writerow([now.isoformat(timespec="seconds"), trigger, state["last_attempt_status"],
                    sum(v["status"] == "ok" for v in status.values()), len(failed), ";".join(failed),
                    f"{sum(c['pass'] for c in checks)}/{len(checks)}"])

    lines = [f"# Latest refresh: {fmt_time(state['last_attempt'])}", "",
             f"Status: **{state['last_attempt_status']}** (trigger: {trigger})  ",
             f"Last fully successful refresh: {fmt_time(state.get('last_successful_refresh'))}", "",
             "## Series pulled", "",
             "| Series | Status | Latest observation | Latest value | Check against |",
             "|---|---|---|---|---|"]
    for v in status.values():
        lines.append(f"| {v['description']} | {v['status']} | {v['latest_date']} | {v['latest_value']:,.4g} | {v['check_url']} |")
    lines += ["", "## Automatic cross-checks", "",
              "| Check | Ours | Reference | Difference | Pass |", "|---|---|---|---|---|"]
    for c in checks:
        lines.append(f"| {c['check']} | {c['ours']} | {c['reference']} | {c['diff']} | {'✅' if c['pass'] else '❌'} |")
    (LOGS / "latest_run.md").write_text("\n".join(lines) + "\n")

# ============================================================================
# 5. STREAMLIT PAGE
# ============================================================================

st.set_page_config(page_title="Brazil Macro Monitor", page_icon="🇧🇷", layout="wide")

COLORS = {1: "#257de0", 2: "#f47230", 3: "#00a383"}
NEG, NEUTRAL, BAND, GRID, AXIS = "#ec4647", "#9a9a96", "rgba(37,125,224,0.13)", "rgba(128,128,128,0.18)", "rgba(128,128,128,0.45)"

SECTIONS = [
    ("Currency and external position", ["reer", "ca"]),
    ("Economy", ["growth", "unemp", "gdppc"]),
    ("Inflation and interest rates", ["inflation", "rates"]),
    ("Public finances", ["primary", "debt"]),
]
SOURCES_FOR_CHART = {
    "reer": ["bis_reer"], "growth": ["gdp_yoy", "ibcbr_sa"], "gdppc": ["gdp_usd_monthly", "wb_pop"],
    "unemp": ["unemployment"], "inflation": ["ipca_12m", "core_ms_m", "core_ex0_m"],
    "rates": ["selic_target", "ntnf", "focus_ipca12m"], "debt": ["gross_debt"],
    "primary": ["primary_nfsp_12m"], "ca": ["current_account_12m"],
}
# Format of the end-of-line value labels, per chart
LABEL_FMT = {"reer": "{:,.0f}", "gdppc": "${:,.0f}", "growth": "{:+.1f}%", "unemp": "{:.1f}%",
             "debt": "{:.1f}%", "primary": "{:+.2f}%", "ca": "{:+.2f}%"}  # default: {:.2f}%

# Brazilian flag drawn as inline SVG (the 🇧🇷 emoji shows as the letters "BR" on Windows)
FLAG_SVG = ('<svg viewBox="0 0 20 14" style="height:0.72em;width:auto;border-radius:2px;margin-right:0.3em" aria-label="Brazilian flag">'
            '<rect width="20" height="14" fill="#009c3b"/><polygon points="10,1.7 18.3,7 10,12.3 1.7,7" fill="#ffdf00"/>'
            '<circle cx="10" cy="7" r="3.5" fill="#002776"/>'
            '<path d="M6.6,6.3 Q10,5.4 13.4,7.6" stroke="#fff" stroke-width="0.55" fill="none"/></svg>')


# ------------------------------------------------------------------ data
@st.cache_data(show_spinner="Building charts…")
def get_charts(cache_key: str):
    return build_charts(load_all_raw())


def cache_key() -> str:
    """Charts are rebuilt whenever the data (state.json) or this file (app.py) changes."""
    data = str(STATE.stat().st_mtime) if STATE.exists() else "none"
    code = str(Path(__file__).stat().st_mtime)
    return f"{data}|{code}"


# ------------------------------------------------------------------ chart rendering
def clip(chart: dict, win: dict) -> dict:
    """Restrict every trace to the selected window.
    win = {"years": n} for the last n years of each chart, or {"start": ts, "end": ts|None}."""
    c = copy.deepcopy(chart)
    all_x = [pd.Timestamp(x) for t in c["traces"] for x in t["x"]]
    if not all_x:
        return c
    end_data = max(all_x)
    start = win.get("start") or (end_data - pd.DateOffset(years=win["years"]))
    end = win.get("end") or end_data
    for t in c["traces"]:
        if t["type"] == "band" and len(t["x"]) == 2:  # flat band across the whole chart
            t["x"] = [max(pd.Timestamp(t["x"][0]), start).strftime("%Y-%m-%d"),
                      min(pd.Timestamp(t["x"][1]), end).strftime("%Y-%m-%d")]
            continue
        keep = [i for i, x in enumerate(t["x"]) if start <= pd.Timestamp(x) <= end]
        for k in ("x", "y", "lo", "hi"):
            if k in t:
                t[k] = [t[k][i] for i in keep]
    return c


def hover_fmt(cid: str) -> str:
    return {"gdppc": "%{y:$,.0f}", "reer": "%{y:,.0f}", "growth": "%{y:.1f}%"}.get(cid, "%{y:.2f}%")


def end_labels(fig: go.Figure, c: dict, labels: list[tuple[float, str, str, bool]], x_start=None):
    """Bold, series-coloured latest values just right of the plot area, nudged apart if they collide.

    Each label is a text trace in its series' legend group, so hiding a series in the
    legend also hides its label."""
    if not labels:
        return
    ys = [v for t in c["traces"] for k in ("y", "lo", "hi") for v in t.get(k, []) if v is not None]
    ys += [r["y"] for r in c.get("refs", [])]
    gap = (max(ys) - min(ys)) * 0.085 or 1
    order = sorted(range(len(labels)), key=lambda i: labels[i][0])
    pos = [labels[i][0] for i in order]
    for _ in range(20):                        # push overlapping labels apart, keep them centred
        moved = False
        for i in range(1, len(pos)):
            if pos[i] - pos[i - 1] < gap:
                d = (gap - (pos[i] - pos[i - 1])) / 2
                pos[i - 1] -= d; pos[i] += d; moved = True
        if not moved:
            break
    x0 = min(pd.Timestamp(t["x"][0]) for t in c["traces"] if t["x"])
    if x_start is not None:            # align every chart on the same start date
        x0 = min(x0, pd.Timestamp(x_start))
    x1 = max(pd.Timestamp(t["x"][-1]) for t in c["traces"] if t["x"])
    span = x1 - x0
    x_lab = x1 + span * 0.02                     # small gap after the last data point
    fig.update_xaxes(range=[x0 - span * 0.01, x_lab])   # labels anchor on the right edge, text runs into the margin
    fmt = LABEL_FMT.get(c["id"], "{:.2f}%")
    for i, p in zip(order, pos):
        y, color, group, hidden = labels[i]
        fig.add_trace(go.Scatter(x=[x_lab], y=[p], mode="text", text=[f"<b>{fmt.format(y)}</b>"],
                                 visible="legendonly" if hidden else True,
                                 textposition="middle right", textfont=dict(size=12, color=color),
                                 legendgroup=group, showlegend=False, hoverinfo="skip", cliponaxis=False))


def figure(c: dict, x_start=None) -> go.Figure:
    fig = go.Figure()
    labels = []
    for t in c["traces"]:
        shape, g = t.get("shape", "linear"), t["name"]
        if t["type"] == "band":
            fig.add_trace(go.Scatter(x=t["x"], y=t["hi"], mode="lines", line=dict(width=0, shape=shape),
                                     hoverinfo="skip", showlegend=False, legendgroup=g))
            fig.add_trace(go.Scatter(x=t["x"], y=t["lo"], mode="lines", line=dict(width=0, shape=shape),
                                     fill="tonexty", fillcolor=BAND, name=g, hoverinfo="skip", legendgroup=g))
        elif t["type"] == "bar":
            color = [COLORS[t["slot"]] if v >= 0 else NEG for v in t["y"]] if t.get("diverging") else COLORS[t["slot"]]
            fig.add_trace(go.Bar(x=t["x"], y=t["y"], name=g, marker_color=color, legendgroup=g,
                                 hovertemplate=f"{hover_fmt(c['id'])}<extra>{g}</extra>"))
            if t["y"]:
                labels.append((t["y"][-1], COLORS[t["slot"]], g, False))
        elif t["type"] == "markers":
            fig.add_trace(go.Scatter(x=t["x"], y=t["y"], mode="markers", name=g, legendgroup=g,
                                     marker=dict(size=9, color=COLORS[t["slot"]], line=dict(width=2, color="white")),
                                     hovertemplate=f"{hover_fmt(c['id'])}<extra>{g}</extra>"))
        else:
            color = NEUTRAL if t.get("neutral") else COLORS[t["slot"]]
            fig.add_trace(go.Scatter(x=t["x"], y=t["y"], mode="lines", name=g, legendgroup=g,
                                     visible="legendonly" if t.get("hidden") else True,
                                     line=dict(width=1.5 if t.get("thin") else 2, color=color,
                                               dash=t.get("dash", "solid"), shape=shape),
                                     hovertemplate=f"{hover_fmt(c['id'])}<extra>{g}</extra>"))
            if t["y"] and not t.get("neutral"):
                labels.append((t["y"][-1], color, g, t.get("hidden", False)))
    xs = [x for t in c["traces"] for x in t["x"]]
    for r in c.get("refs", []):
        if r["label"]:  # labelled reference (e.g. long-run average): a dashed line named in the legend
            fig.add_trace(go.Scatter(x=[min(xs), max(xs)], y=[r["y"]] * 2, mode="lines", name=r["label"],
                                     line=dict(width=1.5, color=NEUTRAL, dash="dash"), hoverinfo="skip"))
        else:           # plain zero line
            fig.add_hline(y=r["y"], line_width=1, line_color=AXIS)
    end_labels(fig, c, labels, x_start)
    n_named = len(c["traces"]) + sum(1 for r in c.get("refs", []) if r["label"])
    fig.update_layout(
        height=330, margin=dict(l=8, r=72 if c["id"] == "gdppc" else 58, t=36 if n_named > 1 else 8, b=8),
        hovermode="x unified", bargap=0.25, showlegend=n_named > 1,
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=11), traceorder="normal"),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="outside", tickcolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickformat=c["yfmt"],
                     ticksuffix="" if c["id"] in ("reer", "gdppc") else "%")
    return fig


def meta_table(m: dict) -> str:
    src = "<br>".join(f'<a href="{u}" target="_blank">{n}</a>' for n, u in m["sources"])
    rows = [("Units", m["units"]), ("Frequency", m["frequency"]), ("Latest obs.", m["latest"]),
            ("Source", src), ("Transformation", m["transform"])]
    if m.get("convention"):
        rows.append(("Convention", m["convention"]))
    return "<table class='meta'>" + "".join(f"<tr><th>{a}</th><td>{b}</td></tr>" for a, b in rows) + "</table>"


def card(c: dict, win: dict, stale: list[str]):
    with st.container(border=True):
        is_stale = any(k in stale for k in SOURCES_FOR_CHART.get(c["id"], []))
        title, info = st.columns([12, 1], vertical_alignment="center")
        title.markdown(f"#### {c['title']}" + ("  :red-badge[stale]" if is_stale else ""))
        with info.popover("", icon=":material/info:", help="Units, frequency, source and method"):
            st.markdown(f"**{c['title']}**")
            st.markdown(meta_table(c["meta"]), unsafe_allow_html=True)
            if is_stale:
                st.caption(":red[This source could not be reached on the last refresh; showing the last good data.]")
        cols = st.columns(len(c["kpis"]))
        for col, k in zip(cols, c["kpis"]):
            col.metric(k["label"], k["value"])
            sub = " · ".join(x for x in (k.get("date"), k.get("note")) if x)
            if sub:
                col.caption(sub)
        cw = clip(c, win)
        if not any(t["x"] for t in cw["traces"] if t["type"] != "band"):
            st.info("No data for this chart in the selected period.")
            return
        st.plotly_chart(figure(cw, win.get("start")), width="stretch", config={"displayModeBar": False},
                        key=f"chart-{c['id']}")


# ------------------------------------------------------------------ page
st.markdown("""
<style>
  table.meta { width:100%; border-collapse:collapse; font-size:13px; }
  table.meta th { text-align:left; vertical-align:top; width:110px; font-weight:500; opacity:.65; padding:4px 10px 4px 0; border:none; }
  table.meta td { padding:4px 0; border:none; }
  table.meta tr { border:none; }
  table.meta a { color: inherit; }
  div[data-testid="stPopoverBody"] { width: min(560px, 90vw); }
  /* ⓘ button: just the circled i, no border, background or chevron */
  button[data-testid="stPopoverButton"] { border: none !important; background: transparent !important;
      box-shadow: none !important; padding: 0 2px !important; min-height: 0 !important; }
  button[data-testid="stPopoverButton"] div[aria-hidden="true"] { display: none !important; }
  button[data-testid="stPopoverButton"] [data-testid="stIconMaterial"] { font-size: 1.3rem; opacity: .6; }
  button[data-testid="stPopoverButton"]:hover [data-testid="stIconMaterial"] { opacity: 1; }
  div[data-testid="stMetricValue"] { font-size: 1.55rem; }
  h1.app-title { display:flex; align-items:center; gap:.35em; margin:0; padding:0; }
</style>""", unsafe_allow_html=True)

# ---- automatic refresh: fetch every source at most once every REFRESH_HOURS.
# Streamlit caches the result, so visitors in between see the cached data
# instantly. If a source fails, its bundled/cached copy is used and flagged stale.
REFRESH_HOURS = 6


@st.cache_data(ttl=REFRESH_HOURS * 3600,
               show_spinner="Fetching the latest data from BCB, IBGE, Tesouro, BIS and World Bank (up to a minute)…")
def auto_refresh(code_version: str) -> str:
    try:
        return run_refresh(trigger="automatic (app)", log=lambda m: None)["last_attempt_status"]
    except Exception as e:  # never block the app: fall back to the cached data
        return f"failed: {e}"


auto_refresh(str(Path(__file__).stat().st_mtime))   # new app.py => fresh download
state = load_state()
LAST_OK = (fmt_time(state["last_successful_refresh"]) if state.get("last_successful_refresh")
           else "not yet: showing the bundled 28 Nov 2026 snapshot")

# ---- sidebar: refresh status, controls and log
with st.sidebar:
    st.header("Data refresh")
    st.markdown(f"**Last successful refresh**  \n{LAST_OK}")
    st.markdown(f"**Last attempt**  \n{fmt_time(state.get('last_attempt'))}  \n"
                f"Status: `{state.get('last_attempt_status', 'n/a')}`")
    st.caption(f"Schedule: the app pulls fresh data from every source automatically every {REFRESH_HOURS} hours "
               "(on the first visit after that). Each chart's latest observation is in its ⓘ panel.")
    if st.button("Fetch latest data now", type="primary", width="stretch"):
        box = st.status("Fetching from BCB, IBGE, Tesouro, BIS, World Bank…", expanded=True)
        new_state = run_refresh(trigger="manual (app)", log=box.write)
        box.update(label=f"Refresh: {new_state['last_attempt_status']}",
                   state="complete" if not new_state["stale"] else "error")
        get_charts.clear()
        st.rerun()
    log = LOGS / "refresh_log.csv"
    if log.exists():
        st.subheader("Refresh log")
        st.dataframe(pd.read_csv(log).tail(10).iloc[::-1], hide_index=True, width="stretch")

# ---- header: title left, time range right
left, right = st.columns([5, 3], vertical_alignment="bottom")
left.markdown(f'<h1 class="app-title">{FLAG_SVG}<span>Brazil Macro Monitor</span></h1>', unsafe_allow_html=True)
with right:
    rng = st.radio("Time range", ["5Y", "10Y", "Since beginning of Plano Real", "Custom"],
                   index=1, horizontal=True)
    if rng == "Custom":
        this_year = pd.Timestamp.today().year
        y0, y1 = st.slider("Years", 1994, this_year, (this_year - 15, this_year))
        win = {"start": max(pd.Timestamp(f"{y0}-01-01"), PLANO_REAL - pd.offsets.MonthBegin(1)),
               "end": pd.Timestamp(f"{y1}-12-31")}
    elif rng == "Since beginning of Plano Real":
        win = {"start": PLANO_REAL - pd.offsets.MonthBegin(1)}     # 1 Jul 1994
    else:
        win = {"years": {"5Y": 5, "10Y": 10}[rng]}

charts, checks = get_charts(cache_key())
by_id = {c["id"]: c for c in charts}
stale = state.get("stale", [])

tab_dash, tab_checks = st.tabs(["Dashboard", "Data checks"])

with tab_dash:
    for title, ids in SECTIONS:
        st.subheader(title)
        for i in range(0, len(ids), 2):
            cols = st.columns(2)
            for col, cid in zip(cols, ids[i:i + 2]):
                with col:
                    card(by_id[cid], win, stale)
    st.caption("Sources: Banco Central do Brasil (SGS, Focus), IBGE (SIDRA), Tesouro Nacional (Tesouro Direto), "
               "BIS, World Bank. Educational project, not investment advice.")

with tab_checks:
    st.subheader("Automatic cross-checks (run on every refresh)")
    st.dataframe(
        pd.DataFrame([{"Check": c["check"], "Our figure": c["ours"], "Reference": c["reference"],
                       "Difference": c["diff"], "Result": "✓ Pass" if c["pass"] else "✗ Fail"} for c in checks]),
        hide_index=True, width="stretch")
    st.subheader("Latest observation of every raw series")
    series = state.get("series", {})
    if series:
        st.dataframe(pd.DataFrame([{"Series": v["description"], "Status": v["status"],
                                    "Latest obs.": v["latest_date"], "Value": v["latest_value"],
                                    "Fetched": v.get("fetched_at", ""), "Check against": v["check_url"]}
                                   for v in series.values()]), hide_index=True, width="stretch")
