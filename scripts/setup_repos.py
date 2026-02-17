#!/usr/bin/env python3
"""Clone all product repositories.

This script clones all repositories defined in product.yaml into the repos/ directory.
If a repository already exists, it fetches the latest tags and branches.

Usage:
    uv run scripts/setup_repos.py

Environment:
    PRODUCT_CONFIG_PATH: Optional path to product.yaml (defaults to project root)
"""

import subprocess
import sys
from pathlib import Path

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config, ConfigError

REPOS_DIR = PROJECT_ROOT / "repos"


def setup_repos():
    """Clone or update all product repositories."""
    try:
        config = load_config()
    except ConfigError as e:
        print(f"Error: {e}")
        sys.exit(1)

    print(f"Setting up repositories for: {config.name}")
    print(f"Configuration: {config.description}\n")

    if not config.repositories:
        print("No repositories defined in configuration.")
        return

    REPOS_DIR.mkdir(exist_ok=True)

    for name, repo in config.repositories.items():
        repo_path = REPOS_DIR / name

        if repo_path.exists():
            print(f"Fetching {name}...")
            subprocess.run(
                ["git", "fetch", "--all", "--tags"],
                cwd=repo_path,
                check=True
            )
        else:
            print(f"Cloning {name} ({repo.description})...")
            subprocess.run(
                ["git", "clone", repo.url, str(repo_path)],
                check=True
            )

    print(f"\nAll repositories ready in {REPOS_DIR}")
    print(f"Repositories configured: {', '.join(config.repositories.keys())}")


if __name__ == "__main__":
    setup_repos()
