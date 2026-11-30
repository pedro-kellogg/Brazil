"""Build the static dashboard (docs/index.html + docs/data.json) served by GitHub Pages."""
from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from .indicators import build_charts
from .pipeline import LOGS, ROOT, fmt_time, load_all_raw, load_state

DOCS = ROOT / "docs"
TEMPLATE = Path(__file__).with_name("template.html")
REPO_URL = "https://github.com/pedro-kellogg/Brazil"
SCHEDULE = "Twice a day, 10:17 and 22:17 UTC (07:17 and 19:17 Brasília), by GitHub Actions"


def _log_rows(n: int = 60) -> list[dict]:
    p = LOGS / "refresh_log.csv"
    if not p.exists():
        return []
    with p.open() as f:
        rows = list(csv.DictReader(f))
    return rows[-n:][::-1]


def build_site() -> Path:
    state = load_state()
    charts, checks = build_charts(load_all_raw())
    last_ok = state.get("last_successful_refresh")
    payload = {
        "charts": charts,
        "checks": checks,
        "refresh": {
            "last_success": fmt_time(last_ok) if last_ok else "not yet: showing the bundled 28 Nov 2026 snapshot",
            "last_attempt": fmt_time(state.get("last_attempt")),
            "status": state.get("last_attempt_status", "n/a"),
            "stale": state.get("stale", []),
            "schedule": SCHEDULE,
            "runs_url": f"{REPO_URL}/actions/workflows/refresh.yml",
            "log": _log_rows(),
        },
        "series": [{"Series": v["description"], "Status": v["status"], "Latest obs.": v["latest_date"],
                    "Value": v["latest_value"], "Fetched": (v.get("fetched_at") or "").replace("T", " ")[:16] + (" UTC" if v.get("fetched_at", "")[:2] == "20" else ""), "Check against": v["check_url"]}
                   for v in state.get("series", {}).values()],
        "built_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    DOCS.mkdir(exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    (DOCS / "data.json").write_text(data)
    (DOCS / ".nojekyll").write_text("")
    html = TEMPLATE.read_text().replace("/*__DATA__*/null", data.replace("</", "<\\/"))
    out = DOCS / "index.html"
    out.write_text(html)
    return out
