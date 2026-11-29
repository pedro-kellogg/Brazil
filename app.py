"""Brazil Macro Monitor: Streamlit app.

    streamlit run app.py

The app re-fetches every source at most every REFRESH_HOURS (default 6) and caches
the result in data/raw/. The sidebar button fetches fresh data on demand.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from dashboard.indicators import build_charts
from dashboard.pipeline import LOGS, STATE, fmt_time, load_all_raw, load_state, run_refresh

st.set_page_config(page_title="Brazil Macro Monitor", page_icon="🇧🇷", layout="wide")

COLORS = {1: "#257de0", 2: "#f47230", 3: "#00a383"}
NEG, NEUTRAL, BAND, GRID, AXIS = "#ec4647", "#9a9a96", "rgba(37,125,224,0.13)", "rgba(128,128,128,0.18)", "rgba(128,128,128,0.45)"

SECTIONS = [
    ("1 · Currency and external position: is the real over- or undervalued?", ["reer", "ca"]),
    ("2 · Economy: improving or deteriorating?", ["growth", "unemp", "gdppc"]),
    ("3 · Inflation and interest rates", ["inflation", "rates"]),
    ("4 · Government: how are the public finances being run?", ["primary", "debt"]),
]
SOURCES_FOR_CHART = {
    "reer": ["bis_reer"], "growth": ["gdp_yoy", "ibcbr_sa"], "gdppc": ["gdp_usd_monthly", "wb_pop"],
    "unemp": ["unemployment"], "inflation": ["ipca_12m", "core_ms_m", "core_ex0_m"],
    "rates": ["selic_target", "ntnf", "focus_ipca12m"], "debt": ["gross_debt"],
    "primary": ["primary_nfsp_12m"], "ca": ["current_account_12m"],
}


# ------------------------------------------------------------------ data
@st.cache_data(show_spinner="Building charts…")
def get_charts(cache_key: str):
    return build_charts(load_all_raw())


def cache_key() -> str:
    return str(STATE.stat().st_mtime) if STATE.exists() else "none"


# ------------------------------------------------------------------ chart rendering
def clip(chart: dict, years: int | None) -> dict:
    """Restrict every trace to the last `years` years (None = full sample)."""
    if not years:
        return chart
    c = copy.deepcopy(chart)
    end = max(pd.Timestamp(x) for t in c["traces"] for x in t["x"])
    start = end - pd.DateOffset(years=years)
    for t in c["traces"]:
        if t["type"] == "band" and len(t["x"]) == 2:  # flat band across the whole chart
            t["x"][0] = max(pd.Timestamp(t["x"][0]), start).strftime("%Y-%m-%d")
            continue
        keep = [i for i, x in enumerate(t["x"]) if pd.Timestamp(x) >= start]
        for k in ("x", "y", "lo", "hi"):
            if k in t:
                t[k] = [t[k][i] for i in keep]
    return c


def hover_fmt(cid: str) -> str:
    return {"gdppc": "%{y:$,.0f}", "reer": "%{y:.1f}", "growth": "%{y:.1f}%"}.get(cid, "%{y:.2f}%")


def figure(c: dict) -> go.Figure:
    fig = go.Figure()
    for t in c["traces"]:
        shape = t.get("shape", "linear")
        if t["type"] == "band":
            fig.add_trace(go.Scatter(x=t["x"], y=t["hi"], mode="lines", line=dict(width=0, shape=shape),
                                     hoverinfo="skip", showlegend=False))
            fig.add_trace(go.Scatter(x=t["x"], y=t["lo"], mode="lines", line=dict(width=0, shape=shape),
                                     fill="tonexty", fillcolor=BAND, name=t["name"], hoverinfo="skip"))
        elif t["type"] == "bar":
            color = [COLORS[t["slot"]] if v >= 0 else NEG for v in t["y"]] if t.get("diverging") else COLORS[t["slot"]]
            fig.add_trace(go.Bar(x=t["x"], y=t["y"], name=t["name"], marker_color=color,
                                 hovertemplate=f"{hover_fmt(c['id'])}<extra>{t['name']}</extra>"))
        elif t["type"] == "markers":
            fig.add_trace(go.Scatter(x=t["x"], y=t["y"], mode="markers", name=t["name"],
                                     marker=dict(size=9, color=COLORS[t["slot"]], line=dict(width=2, color="white")),
                                     hovertemplate=f"{hover_fmt(c['id'])}<extra>{t['name']}</extra>"))
        else:
            color = NEUTRAL if t.get("neutral") else COLORS[t["slot"]]
            fig.add_trace(go.Scatter(x=t["x"], y=t["y"], mode="lines", name=t["name"],
                                     line=dict(width=2, color=color, dash=t.get("dash", "solid"), shape=shape),
                                     hovertemplate=f"{hover_fmt(c['id'])}<extra>{t['name']}</extra>"))
    xs = [x for t in c["traces"] for x in t["x"]]
    for r in c.get("refs", []):
        if r["label"]:  # labelled reference (e.g. long-run average): a dashed line named in the legend
            fig.add_trace(go.Scatter(x=[min(xs), max(xs)], y=[r["y"]] * 2, mode="lines", name=r["label"],
                                     line=dict(width=1.5, color=NEUTRAL, dash="dash"), hoverinfo="skip"))
        else:           # plain zero line
            fig.add_hline(y=r["y"], line_width=1, line_color=AXIS)
    n_named = len(c["traces"]) + sum(1 for r in c.get("refs", []) if r["label"])
    fig.update_layout(
        height=330, margin=dict(l=8, r=8, t=36 if n_named > 1 else 8, b=8),
        hovermode="x unified", bargap=0.25, showlegend=n_named > 1,
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=11), traceorder="normal"),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(showgrid=False, linecolor=AXIS, ticks="outside", tickcolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, tickformat=c["yfmt"],
                     ticksuffix="" if c["id"] in ("reer", "gdppc") else "%")
    return fig


def card(c: dict, years: int | None, stale: list[str]):
    with st.container(border=True):
        is_stale = any(k in stale for k in SOURCES_FOR_CHART.get(c["id"], []))
        st.markdown(f"#### {c['title']}" + ("  :red-badge[stale: source unavailable on last run]" if is_stale else ""))
        st.caption(c["question"])
        cols = st.columns(len(c["kpis"]))
        for col, k in zip(cols, c["kpis"]):
            col.metric(k["label"], k["value"], help=None)
            sub = " · ".join(x for x in (k.get("date"), k.get("note")) if x)
            if sub:
                col.caption(sub)
        st.plotly_chart(figure(clip(c, years)), width="stretch", config={"displayModeBar": False},
                        key=f"chart-{c['id']}")
        m = c["meta"]
        src = "<br>".join(f'<a href="{u}" target="_blank">{n}</a>' for n, u in m["sources"])
        rows = [("Units", m["units"]), ("Frequency", m["frequency"]), ("Latest obs.", m["latest"]),
                ("Source", src), ("Transformation", m["transform"])]
        if m.get("convention"):
            rows.append(("Convention", m["convention"]))
        st.markdown(
            "<table class='meta'>" + "".join(f"<tr><th>{a}</th><td>{b}</td></tr>" for a, b in rows) + "</table>",
            unsafe_allow_html=True)


# ------------------------------------------------------------------ page
st.markdown("""
<style>
  table.meta { width:100%; border-collapse:collapse; font-size:12px; margin-top:4px; }
  table.meta th { text-align:left; vertical-align:top; width:108px; font-weight:500; opacity:.65; padding:3px 8px 3px 0; border:none; }
  table.meta td { padding:3px 0; border:none; opacity:.85; }
  table.meta tr { border:none; }
  table.meta a { color: inherit; }
  div[data-testid="stMetricValue"] { font-size: 1.55rem; }
</style>""", unsafe_allow_html=True)

# ---- automatic refresh: fetch every source at most once every REFRESH_HOURS.
# Streamlit caches the result, so visitors in between see the cached data
# instantly. If a source fails, its bundled/cached copy is used and flagged stale.
REFRESH_HOURS = 6


@st.cache_data(ttl=REFRESH_HOURS * 3600,
               show_spinner="Fetching the latest data from BCB, IBGE, Tesouro, BIS and World Bank (up to a minute)…")
def auto_refresh() -> str:
    try:
        return run_refresh(trigger="automatic (app)", log=lambda m: None)["last_attempt_status"]
    except Exception as e:  # never block the app: fall back to the cached data
        return f"failed: {e}"


auto_refresh()
state = load_state()
LAST_OK = (fmt_time(state["last_successful_refresh"]) if state.get("last_successful_refresh")
           else "not yet: showing the bundled 28 Nov 2026 snapshot")

# ---- sidebar: refresh controls and log
with st.sidebar:
    st.header("Data refresh")
    st.markdown(f"**Last successful refresh**  \n{LAST_OK}")
    st.markdown(f"**Last attempt**  \n{fmt_time(state.get('last_attempt'))}  \n"
                f"Status: `{state.get('last_attempt_status', 'n/a')}`")
    st.caption(f"Schedule: the app pulls fresh data from every source automatically every {REFRESH_HOURS} hours "
               "(on the first visit after that). Each series' latest observation is shown on its chart.")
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

# ---- header
left, right = st.columns([3, 2], vertical_alignment="bottom")
with left:
    st.title("🇧🇷 Brazil Macro Monitor")
    st.markdown("**Question:** Is Brazil's tight monetary policy bringing inflation back to target without "
                "derailing growth, the public finances or the currency?")
with right:
    with st.container(border=True):
        a, b = st.columns(2)
        a.markdown(f"<small>Last successful refresh</small><br><b>{LAST_OK}</b>",
                   unsafe_allow_html=True)
        b.markdown(f"<small>Status of last run</small><br><b>{state.get('last_attempt_status', 'n/a')}</b>",
                   unsafe_allow_html=True)

charts, checks = get_charts(cache_key())
by_id = {c["id"]: c for c in charts}
stale = state.get("stale", [])

rng = st.radio("Time range", ["5Y", "10Y", "All"], index=2, horizontal=True)
years = {"5Y": 5, "10Y": 10, "All": None}[rng]

for title, ids in SECTIONS:
    st.subheader(title)
    for i in range(0, len(ids), 2):
        cols = st.columns(2)
        for col, cid in zip(cols, ids[i:i + 2]):
            with col:
                card(by_id[cid], years, stale)

st.subheader("Data checks run on every refresh")
st.dataframe(
    pd.DataFrame([{"Check": c["check"], "Our figure": c["ours"], "Reference": c["reference"],
                   "Difference": c["diff"], "Result": "✓ Pass" if c["pass"] else "✗ Fail"} for c in checks]),
    hide_index=True, width="stretch")

with st.expander("Latest observation of every raw series"):
    series = state.get("series", {})
    if series:
        st.dataframe(pd.DataFrame([{"Series": v["description"], "Status": v["status"],
                                    "Latest obs.": v["latest_date"], "Value": v["latest_value"],
                                    "Fetched": v.get("fetched_at", ""), "Check against": v["check_url"]}
                                   for v in series.values()]), hide_index=True, width="stretch")

st.caption("Sources: Banco Central do Brasil (SGS, Focus), IBGE (SIDRA), Tesouro Nacional (Tesouro Direto), "
           "BIS, World Bank. Educational project, not investment advice.")
