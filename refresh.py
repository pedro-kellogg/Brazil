"""Refresh the cached data behind the Streamlit dashboard.

    python refresh.py            # fetch every source, update data/raw, data/state.json and logs/
    python refresh.py --offline  # recompute state and checks from the cache only (no network)

Run daily by .github/workflows/refresh.yml, which commits the results; Streamlit
Community Cloud then redeploys the app with the new data. Exits with code 1 if
any source failed (its cached copy is kept), so failures show up in GitHub Actions.
"""
import argparse
import sys
from pathlib import Path

from dashboard.pipeline import LOGS, run_refresh

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use cached data/raw only")
    ap.add_argument("--trigger", default="scheduled")
    args = ap.parse_args()
    state = run_refresh(offline=args.offline, trigger=args.trigger)
    print((Path(LOGS) / "latest_run.md").read_text())
    sys.exit(1 if state["stale"] else 0)
