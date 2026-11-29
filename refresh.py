"""Refresh the data and rebuild the dashboard.

    python refresh.py              # fetch every source, update data/ and logs/, rebuild docs/index.html
    python refresh.py --offline    # rebuild docs/ from the cached data only (no network)

Run on a schedule by .github/workflows/refresh.yml, which commits data/, logs/ and docs/ and
publishes docs/ to GitHub Pages. Exits with code 1 if any source failed (its last good copy is
kept and its chart is flagged stale), so the failure shows in GitHub Actions.
"""
import argparse
import sys

from dashboard.pipeline import LOGS, run_refresh
from dashboard.site import build_site

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="use cached data only")
    ap.add_argument("--trigger", default="manual")
    args = ap.parse_args()
    state = run_refresh(offline=args.offline, trigger=args.trigger)
    page = build_site()
    print((LOGS / "latest_run.md").read_text())
    print(f"Built {page}")
    sys.exit(1 if state.get("stale") else 0)
