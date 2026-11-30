"""Transformations from raw series to the dashboard's chart definitions (plain JSON-able dicts)."""
from __future__ import annotations

import numpy as np
import pandas as pd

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
MONTHLY_KEYS = ("bis_reer", "gdp_usd_monthly", "gdp_brl_monthly", "unemployment", "ipca_12m", "ipca_m",
                "core_ex0_m", "gross_debt", "primary_nfsp_12m", "current_account_12m", "usdbrl_m", "us_cpi")


def _monthly_to_month_end(s: pd.Series) -> pd.Series:
    """BCB SGS dates monthly values on the 1st, IBGE/BIS/FRED parsers on the last day of the month.
    Put every monthly series on month-end dates so '12 months earlier' lookups line up."""
    out = s.copy()
    out.index = out.index.to_period("M").to_timestamp(how="end").normalize()
    return out.groupby(level=0).last().sort_index()


# Shown on every chart: a one-line units subtitle (under the title) and a one-line source (under the chart)
CHART_LABELS = {
    "reer": ("Monthly · Index, average since Jul 1994 = 100 · BRL per USD in real terms (higher = weaker real)",
             "BCB (PTAX, IPCA) · BLS via FRED (US CPI) · BIS"),
    "ca": ("Monthly · % of GDP, 12-month sum · negative = deficit", "Banco Central do Brasil, balance of payments"),
    "growth": ("Quarterly · % change vs. same quarter a year earlier", "IBGE, quarterly national accounts"),
    "unemp": ("Monthly · % of the labour force, rolling quarter", "IBGE, PNAD Contínua"),
    "gdppc": ("Monthly · Current US$ per person, rolling 12 months", "BCB (GDP in US$) · World Bank (population)"),
    "gdppc_brl": ("Monthly · R$ per person at latest-month prices (IPCA-deflated), rolling 12 months",
                  "BCB (GDP in R$) · IBGE (IPCA) · World Bank (population)"),
    "inflation": ("Monthly · % change over 12 months, with the inflation target band", "IBGE (IPCA) · BCB (core IPCA-EX0) · CMN"),
    "rates": ("Daily, shown at month-end · % per year", "BCB (Selic, Focus survey) · Tesouro Nacional (NTN-F)"),
    "primary": ("Monthly · % of GDP, 12-month sum · positive = surplus", "Banco Central do Brasil, fiscal statistics"),
    "debt": ("Monthly · % of GDP · general government, 2008 methodology", "Banco Central do Brasil, fiscal statistics"),
}


def build_charts(raw: dict) -> tuple[list[dict], list[dict]]:
    charts, checks = _build_charts(raw)
    for c in charts:
        c["subtitle"], c["source_short"] = CHART_LABELS.get(c["id"], ("", ""))
        k = c["kpis"][0]                                   # headline series: latest value and date
        c["foot"] = {"value": k["value"], "date": k.get("date", "").replace("rolling quarter to ", "")}
    return charts, checks


def _build_charts(raw: dict) -> tuple[list[dict], list[dict]]:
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
    # 2 ---------------------------------------------------- Real GDP growth
    gdp = raw["gdp_yoy"]
    d_g, v_g = _latest(gdp)
    yr_g = gdp.get(d_g - pd.offsets.QuarterEnd(4))
    gx, gy = _xy(gdp, nd=1)
    charts.append({
        "id": "growth",
        "title": "Real GDP growth",
        "question": "Is the economy speeding up or slowing down?",
        "traces": [
            {"name": "Real GDP, % y/y", "x": gx, "y": gy, "type": "bar", "slot": 1},
        ],
        "refs": [{"y": 0, "label": ""}],
        "kpis": [
            {"label": "Real GDP, y/y", "value": f"{v_g:+.1f}%", "date": _fmt_quarter(d_g)},
            {"label": "A year earlier", "value": f"{yr_g:+.1f}%" if yr_g is not None else "n/a",
             "date": _fmt_quarter(d_g - pd.offsets.QuarterEnd(4))},
        ],
        "meta": {
            "units": "% change vs. same quarter of previous year",
            "frequency": "Quarterly",
            "sources": [["IBGE, Quarterly National Accounts (SIDRA table 5932)", "https://sidra.ibge.gov.br/tabela/5932"]],
            "latest": _fmt_quarter(d_g),
            "transform": "None: published by IBGE as the % change in real GDP (at market prices) against the same "
                         "quarter a year earlier. Series starts in 1996 (quarterly accounts begin in 1995).",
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

    # 3b --------------------------------------------------- GDP per capita, R$ at constant prices
    # Deflate each month's nominal GDP by that month's IPCA level, sum 12 months, divide by population,
    # and express in prices of the latest month.
    ipm_b = raw["ipca_m"]
    p_idx = (1 + ipm_b[ipm_b.index >= PLANO_REAL] / 100).cumprod()          # IPCA level, Jun 1994 = 1
    gdp_brl = raw["gdp_brl_monthly"]
    gdp_brl = gdp_brl[gdp_brl.index >= PLANO_REAL]
    p_al = p_idx.reindex(gdp_brl.index)
    base_d = p_al.dropna().index[-1]
    real_m = (gdp_brl * p_al.loc[base_d] / p_al).dropna()                  # R$ million, latest-month prices
    real_12m = real_m.rolling(12).sum().dropna() * 1e6
    pop_b = monthly_population(raw["wb_pop"], real_12m.index[-1])
    gdppc_brl = (real_12m / pop_b.reindex(real_12m.index)).dropna()
    d_b2, v_b2 = _latest(gdppc_brl)
    yr_b2 = gdppc_brl.get(d_b2 - pd.offsets.MonthEnd(12))
    peak_b2 = gdppc_brl.idxmax()
    bx2, by2 = _xy(gdppc_brl, nd=0)
    charts.append({
        "id": "gdppc_brl",
        "title": "GDP per capita in reais (constant prices)",
        "question": "Are Brazilians richer or poorer in local purchasing power?",
        "traces": [{"name": "Rolling 12 months", "x": bx2, "y": by2, "type": "line", "slot": 1}],
        "refs": [],
        "kpis": [
            {"label": "Latest, 12-month", "value": f"R$ {v_b2:,.0f}", "date": _fmt_month(d_b2)},
            {"label": "vs. 12 months earlier", "value": f"{(v_b2 / yr_b2 - 1) * 100:+.1f}%" if yr_b2 else "n/a"},
            {"label": "Peak", "value": f"R$ {gdppc_brl.max():,.0f}", "date": _fmt_month(peak_b2)},
        ],
        "meta": {
            "units": f"R$ per person, in {base_d.strftime('%b %Y')} prices",
            "frequency": "Monthly (rolling 12-month sum)",
            "sources": [["Banco Central do Brasil, monthly GDP at current prices in R$ (SGS 4380)", "https://www3.bcb.gov.br/sgspub/"],
                        ["IBGE IPCA via Banco Central do Brasil, monthly % change (SGS 433)", "https://sidra.ibge.gov.br/tabela/1737"],
                        ["World Bank WDI, population SP.POP.TOTL", "https://data.worldbank.org/indicator/SP.POP.TOTL?locations=BR"]],
            "latest": _fmt_month(d_b2),
            "transform": "Each month's nominal GDP is deflated by that month's IPCA level and restated in prices of "
                         f"the latest month ({base_d.strftime('%b %Y')}); the last 12 months are summed and divided "
                         "by population (World Bank mid-year, interpolated monthly as in the US$ chart). The line "
                         "starts in June 1995, the first 12-month window entirely inside the Plano Real.",
            "convention": "Constant prices, deflated by consumer prices (IPCA) rather than the GDP deflator, so it "
                          "reads as purchasing power in today's reais. Compare with the US$ chart: the gap between "
                          "the two lines is mostly the exchange rate.",
        },
        "yfmt": ",.0f",
    })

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
    ex012 = compound_12m(raw["core_ex0_m"])
    ex012.index = ex012.index.to_period("M").to_timestamp(how="end").normalize()
    # 12-month rates only from Jun 1995: earlier windows include pre-Real hyperinflation months
    ipca, ex012 = (x[x.index >= FIRST_FULL_12M] for x in (ipca, ex012))
    band_idx = pd.date_range(TARGETING_START, ipca.index[-1], freq="ME")
    c, lo, hi = target_band(band_idx)
    d_p, v_p = _latest(ipca)
    d_c, v_c = _latest(ex012)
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
            {"name": "Core: ex-food & regulated (IPCA-EX0)", "x": _xy(ex012)[0], "y": _xy(ex012)[1], "type": "line", "slot": 2},
        ],
        "refs": [],
        "kpis": [
            {"label": "IPCA, 12m", "value": f"{v_p:.2f}%", "date": _fmt_month(d_p)},
            {"label": "Core IPCA-EX0, 12m", "value": f"{v_c:.2f}%", "date": _fmt_month(d_c)},
            {"label": "Target", "value": "3.0% ± 1.5 pp", "note": "continuous since 2025"},
        ],
        "meta": {
            "units": "% change over 12 months",
            "frequency": "Monthly",
            "sources": [["IBGE, IPCA (SIDRA table 1737)", "https://sidra.ibge.gov.br/tabela/1737"],
                        ["Banco Central do Brasil, core IPCA excluding food at home and regulated prices, IPCA-EX0 (SGS 11427)", "https://www3.bcb.gov.br/sgspub/"],
                        ["CMN inflation targets", "https://www.bcb.gov.br/controleinflacao/historicometas"]],
            "latest": _fmt_month(d_p),
            "transform": "Headline: 12-month accumulated change published by IBGE. Core (IPCA-EX0): BCB publishes "
                         "monthly % changes; 12-month rates are compounded here as Π(1 + m/100) − 1 over the last 12 months. "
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
