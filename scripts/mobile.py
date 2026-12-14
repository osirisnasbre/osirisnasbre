"""Refresh the narrow-screen profile after the desktop assets and catalog."""
from pathlib import Path

import mobile_projects
import mobile_stats
import mobile_top


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    mobile_top.render(root)
    mobile_stats.render(root)
    mobile_projects.render(root)
