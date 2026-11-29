"""Fetch -> cache (data/raw) -> state (data/state.json) -> logs (logs/)."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from .indicators import build_charts
from .registry import RAW

import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT / "data" / "raw"
STATE = ROOT / "data" / "state.json"
LOGS = ROOT / "logs"
SNAPSHOT = ROOT / "data" / "snapshot.csv"  # bundled data (28 Nov 2026), used until the first fetch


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
