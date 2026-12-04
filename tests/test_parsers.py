import pytest
"""Parser tests built from real responses captured from each source (28 Nov 2026).

Run with:  python -m pytest -q
"""
import pandas as pd

from dashboard import sources as S
from dashboard.indicators import compound_12m, ten_year_yield


def test_sgs():
    s = S.parse_sgs([{"data": "26/11/2026", "valor": "5.7446"}, {"data": "27/11/2026", "valor": "5.5430"}])
    assert s.index[-1] == pd.Timestamp("2026-11-27") and s.iloc[-1] == 5.5430


def test_sidra_monthly_and_quarterly():
    m = S.parse_sidra([
        {"D3C": "Mês (Código)", "D3N": "Mês", "V": "Valor"},
        {"D3C": "202610", "D3N": "outubro 2026", "V": "4.63"},
    ])
    assert m.index[0] == pd.Timestamp("2026-10-31") and m.iloc[0] == 4.63
    q = S.parse_sidra([
        {"D3C": "Trimestre (Código)", "D3N": "Trimestre", "V": "Valor"},
        {"D3C": "202602", "D3N": "2º trimestre 2026", "V": "2.0"},
        {"D3C": "202603", "D3N": "3º trimestre 2026", "V": "..."},
    ])
    assert list(q.index) == [pd.Timestamp("2026-06-30")] and q.iloc[0] == 2.0


def test_bis():
    text = ("DATAFLOW,FREQ,EER_TYPE,EER_BASKET,REF_AREA,TIME_PERIOD,OBS_VALUE,TIME_FORMAT,COLLECTION,TITLE_TS,UNIT_MEASURE,OBS_STATUS,OBS_CONF,OBS_PRE_BREAK\n"
            "BIS:WS_EER(1.0),M,R,B,BR,2026-09,117.17,,A,Brazil - Real - Broad (64 economies),882,A,F,\n"
            "BIS:WS_EER(1.0),M,R,B,BR,2026-10,118.41,,A,Brazil - Real - Broad (64 economies),882,A,F,\n")
    s = S.parse_bis_csv(text)
    assert s.index[-1] == pd.Timestamp("2026-10-31") and s.iloc[-1] == 118.41


def test_focus():
    s = S.parse_focus({"value": [{"Data": "2026-11-19", "Mediana": 5.4092}]})
    assert s.iloc[0] == 5.4092


def test_tesouro_and_ten_year():
    text = ("Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;PU Compra Manha;PU Venda Manha;PU Base Manha\n"
            "Tesouro Selic;01/03/2031;27/11/2026;0,11;0,12;20299,92;20280,90;20280,90\n"
            "Tesouro Prefixado com Juros Semestrais;01/01/2035;27/11/2026;14,05;14,17;859,31;854,16;854,16\n"
            "Tesouro Prefixado com Juros Semestrais;01/01/2037;27/11/2026;14,02;14,14;838,35;832,76;832,76\n")
    df = S.parse_tesouro_csv(text)
    assert len(df) == 2 and df["rate"].tolist() == [14.05, 14.02]
    y = ten_year_yield(df)
    assert y["method"].iloc[0] == "interpolated" and 14.02 <= y["yield"].iloc[0] <= 14.05


def test_worldbank():
    s = S.parse_worldbank([{}, [{"date": "2025", "value": 10713.29}, {"date": "2024", "value": None}]])
    assert len(s) == 1 and s.index[0] == pd.Timestamp("2025-12-31")


def test_bls():
    s = S.parse_bls({"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"seriesID": "CUUR0000SA0", "data": [
        {"year": "2026", "period": "M13", "value": "330.0"},
        {"year": "2026", "period": "M10", "value": "337.511"},
        {"year": "2026", "period": "M09", "value": "336.94"}]}]}})
    assert list(s.index) == [pd.Timestamp("2026-09-30"), pd.Timestamp("2026-10-31")] and s.iloc[-1] == 337.511


def test_compound_12m():
    s = pd.Series([1.0] * 12, index=pd.date_range("2025-01-31", periods=12, freq="ME"))
    assert round(compound_12m(s).iloc[-1], 4) == round((1.01 ** 12 - 1) * 100, 4)


TD_SAMPLE = {"TesouroLegado": [
    {"treasuryBondName": "Tesouro Selic 2031", "investmentProfitabilityIndexerName": "SELIC + 0,1131%",
     "maturityDate": "2031-03-01T00:00", "lastMarketPricingDate": "2026-11-27T18:00:03.987"},
    {"treasuryBondName": "Tesouro Prefixado com Juros Semestrais 2037", "investmentProfitabilityIndexerName": "14,28%",
     "maturityDate": "2037-01-01T00:00", "lastMarketPricingDate": "2026-11-27T18:00:03.987"}], "Tesouro24x7": []}


def test_td_price_feed():
    df = S.parse_td_prices(TD_SAMPLE)
    assert len(df) == 1 and df["rate"].iloc[0] == 14.28 and df["date"].iloc[0] == pd.Timestamp("2026-11-27")


def test_ntnf_fallback(monkeypatch):
    def boom():
        raise RuntimeError("connection reset")
    class R:
        def json(self): return TD_SAMPLE
    monkeypatch.setattr(S, "fetch_tesouro_ntnf_history", boom)
    monkeypatch.setattr(S, "_get", lambda *a, **k: R())
    hist = pd.DataFrame({"date": [pd.Timestamp("2026-11-26")], "maturity": [pd.Timestamp("2037-01-01")], "rate": [14.1]})
    out = S.fetch_tesouro_ntnf(lambda: hist)
    assert list(out["rate"]) == [14.1, 14.28]


def test_sgs_retries_non_json(monkeypatch):
    calls = {"n": 0}
    class R:
        def json(self):
            calls["n"] += 1
            if calls["n"] == 1:
                raise ValueError("Expecting value")
            return [{"data": "03/11/2026", "valor": "5.50"}]
    monkeypatch.setattr(S, "_get", lambda *a, **k: R())
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    out = S.fetch_sgs(1, "2026-11-01")
    assert calls["n"] == 2 and out.iloc[-1] == 5.50


def test_sgs_old_window_outage_uses_saved(monkeypatch):
    """A 502 on a window that ended years ago falls back to the saved values;
    a failure on the recent window still fails the series."""
    class R:
        def __init__(self, rows): self.rows = rows
        def json(self): return self.rows
    def fake_get(url, params=None, **k):
        if params["dataInicial"].endswith("2014"):
            raise RuntimeError("GET failed after 4 attempts (502 Bad Gateway)")
        return R([{"data": "02/" + params["dataInicial"][3:], "valor": "13.75"}])
    monkeypatch.setattr(S, "_get", fake_get)
    monkeypatch.setattr(S.time, "sleep", lambda s: None)
    saved = pd.Series([11.0, 7.0, 10.5], index=pd.to_datetime(["2016-01-04", "2020-01-02", "2024-06-03"]))
    out = S.fetch_sgs(432, "2004-01-01", cached=lambda: saved)
    assert out.loc["2016-01-04"] == 11.0 and out.loc["2020-01-02"] == 7.0 and out.iloc[-1] == 13.75
    with pytest.raises(RuntimeError):
        S.fetch_sgs(432, "2004-01-01")                       # no saved copy -> still fails
    def recent_down(url, params=None, **k):
        if params["dataInicial"].endswith("2024"):
            raise RuntimeError("502")
        return R([])
    monkeypatch.setattr(S, "_get", recent_down)
    with pytest.raises(RuntimeError):
        S.fetch_sgs(432, "2004-01-01", cached=lambda: saved)  # recent window never falls back
