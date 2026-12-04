"""Fetchers and parsers for the primary sources (BCB SGS and Focus, IBGE SIDRA, BIS,
Tesouro Nacional, World Bank, FRED). Parsers are separate from HTTP calls so they can be tested."""
from __future__ import annotations

import io
import time
from datetime import date
from urllib.parse import quote

import pandas as pd
import requests

import pandas as pd

HEADERS = {"User-Agent": "brazil-macro-dashboard/1.0 (educational project)"}
TIMEOUT = (20, 90)          # (connect, read) seconds


def _get(url: str, *, params=None, headers=None, retries: int = 4, empty_404: bool = False, timeout=None):
    """GET with retries. With empty_404=True a 404 returns None (BCB SGS answers 404
    'Value(s) not found' for a date window before a series begins)."""
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(url, params=params, headers={**HEADERS, **(headers or {})}, timeout=timeout or TIMEOUT)
            if empty_404 and r.status_code == 404:
                return None
            r.raise_for_status()
            return r
        except requests.RequestException as e:  # retry transient errors (timeouts, 5xx)
            last = e
            if attempt < retries - 1:
                time.sleep(5 * 2 ** attempt)    # 5 s, 10 s, 20 s ...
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


def fetch_sgs(code: int, start: str = "2000-01-01", cached=None) -> pd.Series:
    """Fetch a full SGS series. Since March 2025 the API requires a date window
    of at most 10 years per request, so we query in 10-year chunks.

    `cached` (optional) returns the series saved by the previous refresh. If a window that
    ended more than two years ago cannot be downloaded (e.g. the BCB API answers 502), its
    saved values are used instead, so a temporary outage on old history does not mark the
    series stale. Recent windows must always download successfully."""
    start_d = pd.Timestamp(start).date()
    end_d = date.today()
    old_cutoff = date(end_d.year - 2, end_d.month, 1)
    saved = None
    parts = []
    s = start_d
    while s <= end_d:
        e = min(date(s.year + 9, 12, 31), end_d)
        params = {"formato": "json", "dataInicial": s.strftime("%d/%m/%Y"), "dataFinal": e.strftime("%d/%m/%Y")}
        try:
            for attempt in range(3):
                r = _get(SGS_URL.format(code=code), params=params, empty_404=True)
                if r is None:                 # None = no observations in this window
                    break
                try:                          # under load the API sometimes answers with a non-JSON page
                    parts.append(parse_sgs(r.json()))
                    break
                except ValueError:
                    if attempt == 2:
                        raise RuntimeError(f"SGS {code}: invalid response for {params['dataInicial']}–"
                                           f"{params['dataFinal']} after 3 attempts")
                    time.sleep(5 * (attempt + 1))
        except RuntimeError:
            if saved is None and cached is not None:
                saved = cached()
            covered = (saved is not None and len(saved)
                       and saved.index.max() >= pd.Timestamp(e) and saved.index.min() <= pd.Timestamp(e))
            if e >= old_cutoff or not covered:
                raise
            print(f"warning: SGS {code} {params['dataInicial']}–{params['dataFinal']} unavailable; "
                  f"using saved values for that window")
            parts.append(saved[(saved.index >= pd.Timestamp(s)) & (saved.index <= pd.Timestamp(e))])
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


def fetch_tesouro_ntnf_history() -> pd.DataFrame:
    """Full daily history (Tesouro Transparente CSV, ~15 MB)."""
    r = _get(TESOURO_URL, timeout=(20, 180), retries=2)
    r.encoding = "latin-1" if r.encoding is None else r.encoding
    return parse_tesouro_csv(r.text)


# Official Tesouro Direto price feed: the rates shown on tesourodireto.com.br today (latest session only)
TD_PRICES_URL = "https://www.tesourodireto.com.br/o/rentabilidade/investir"


def parse_td_prices(payload: dict) -> pd.DataFrame:
    """NTN-F rows (Tesouro Prefixado com Juros Semestrais) from the price feed: buy ("investir") rate."""
    rows = []
    for b in payload.get("TesouroLegado", []):
        if not b.get("treasuryBondName", "").startswith(NTNF):
            continue
        rate = float(b["investmentProfitabilityIndexerName"].replace("%", "").replace(",", ".").strip())
        rows.append({"date": pd.Timestamp(b["lastMarketPricingDate"][:10]),
                     "maturity": pd.Timestamp(b["maturityDate"][:10]), "rate": rate})
    if not rows:
        raise RuntimeError("Tesouro Direto price feed: no NTN-F bonds found")
    return pd.DataFrame(rows)


def fetch_tesouro_ntnf(history_loader=None) -> pd.DataFrame:
    """NTN-F rates: the full history file if it downloads; otherwise the saved history plus
    today's rates from the official Tesouro Direto price feed."""
    try:
        return fetch_tesouro_ntnf_history()
    except Exception as hist_err:
        try:
            latest = parse_td_prices(_get(TD_PRICES_URL, retries=2).json())
        except Exception as feed_err:
            raise RuntimeError(f"history file: {hist_err} | price feed: {feed_err}") from feed_err
        hist = history_loader() if history_loader else None
        out = latest if hist is None else pd.concat([hist, latest], ignore_index=True)
        out = out.drop_duplicates(subset=["date", "maturity"], keep="last")
        return out.sort_values(["date", "maturity"]).reset_index(drop=True)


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
    return parse_fred_csv(_get(FRED_URL, params={"id": series_id, "cosd": start}, retries=2).text)


# --------------------------------------------------------------------------- BLS (US CPI, original publisher)
BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/{series}"


def parse_bls(payload: dict) -> pd.Series:
    """BLS public API v1 JSON -> monthly Series (periods M01..M12; M13 = annual average is skipped)."""
    if payload.get("status") != "REQUEST_SUCCEEDED":
        raise RuntimeError(f"BLS: {payload.get('status')} {payload.get('message')}")
    rows = payload["Results"]["series"][0]["data"]
    pts = {pd.Period(f"{r['year']}-{r['period'][1:]}", freq="M").to_timestamp(how="end").normalize(): float(r["value"])
           for r in rows if r["period"].startswith("M") and r["period"] != "M13" and r["value"] not in ("-", "")}
    return pd.Series(pts).sort_index()


def fetch_bls(series: str, start_year: int) -> pd.Series:
    """The keyless v1 API returns at most 10 years per request."""
    parts, y = [], start_year
    while y <= date.today().year:
        r = _get(BLS_URL.format(series=series), params={"startyear": y, "endyear": min(y + 9, date.today().year)})
        parts.append(parse_bls(r.json()))
        y += 10
    out = pd.concat(parts).sort_index()
    return out[~out.index.duplicated(keep="last")]


def fetch_us_cpi(start: str = "1994-06-01") -> pd.Series:
    """US CPI-U, all items, NSA: FRED (CPIAUCNS) first, the BLS API (CUUR0000SA0) as backup."""
    try:
        return fetch_fred("CPIAUCNS", start)
    except Exception as fred_err:
        try:
            s = fetch_bls("CUUR0000SA0", pd.Timestamp(start).year)
            return s[s.index >= pd.Timestamp(start)]
        except Exception as bls_err:
            raise RuntimeError(f"FRED: {fred_err} | BLS: {bls_err}") from bls_err


def fetch_usdbrl_monthly(start: str = "1994-07-01") -> pd.Series:
    """BCB SGS 1 (PTAX, BRL per USD, sell, daily) -> monthly average, indexed at month-end.
    The current month is an average of the days published so far."""
    d = fetch_sgs(1, start)
    m = d.groupby(d.index.to_period("M")).mean()
    m.index = m.index.to_timestamp(how="end").normalize()
    return m
