"""The kpi-dashboard command: starts Streamlit on this package's dashboard."""

import sys
from pathlib import Path

from streamlit.web import cli as stcli


def main() -> None:
    """Run `streamlit run dashboard.py`, passing on any extra options."""
    app = Path(__file__).with_name("dashboard.py")
    sys.argv = ["streamlit", "run", str(app), *sys.argv[1:]]
    sys.exit(stcli.main())
