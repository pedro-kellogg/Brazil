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
