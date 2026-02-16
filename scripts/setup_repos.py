#!/usr/bin/env python3
"""Clone all RHOAI repositories.

This script clones all required RHOAI repositories into the repos/ directory.
If a repository already exists, it fetches the latest tags and branches.

Usage:
    uv run scripts/setup_repos.py
"""

import subprocess
import os
from pathlib import Path

REPOS = {
    "odh-dashboard": "https://github.com/opendatahub-io/odh-dashboard.git",
    "opendatahub-operator": "https://github.com/opendatahub-io/opendatahub-operator.git",
    "kserve": "https://github.com/opendatahub-io/kserve.git",
    "data-science-pipelines-operator": "https://github.com/opendatahub-io/data-science-pipelines-operator.git",
    "opendatahub-tests": "https://github.com/opendatahub-io/opendatahub-tests.git",
}

# Get project root (parent of scripts/)
PROJECT_ROOT = Path(__file__).parent.parent
REPOS_DIR = PROJECT_ROOT / "repos"


def setup_repos():
    """Clone or update all RHOAI repositories."""
    REPOS_DIR.mkdir(exist_ok=True)

    for name, url in REPOS.items():
        repo_path = REPOS_DIR / name

        if repo_path.exists():
            print(f"Fetching {name}...")
            subprocess.run(
                ["git", "fetch", "--all", "--tags"],
                cwd=repo_path,
                check=True
            )
        else:
            print(f"Cloning {name}...")
            subprocess.run(
                ["git", "clone", url, str(repo_path)],
                check=True
            )

    print(f"\nAll repositories ready in {REPOS_DIR}")


if __name__ == "__main__":
    setup_repos()
