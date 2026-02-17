#!/usr/bin/env python3
"""Clone all product repositories.

This script clones all repositories defined in product.yaml into the repos/ directory.
If a repository already exists, it fetches the latest tags and branches.

Usage:
    uv run scripts/setup_repos.py

Environment:
    PRODUCT_CONFIG_PATH: Optional path to product.yaml (defaults to project root)
"""

import logging
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config, ConfigError

# Configure logging for script
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

REPOS_DIR = PROJECT_ROOT / "repos"

# Allowed URL schemes for git repositories
ALLOWED_URL_SCHEMES = ('https', 'http', 'git', 'ssh', '')


def validate_git_url(url: str) -> bool:
    """Validate a git repository URL.

    Checks that the URL uses an allowed scheme and has a valid structure.
    Empty scheme allows for scp-style URLs (git@github.com:user/repo.git).

    Args:
        url: The repository URL to validate.

    Returns:
        True if the URL is valid, False otherwise.
    """
    if not url or not isinstance(url, str):
        return False

    try:
        parsed = urlparse(url)

        # Check scheme is allowed
        if parsed.scheme not in ALLOWED_URL_SCHEMES:
            return False

        # For URLs with schemes, require netloc
        if parsed.scheme and not parsed.netloc:
            return False

        # For scp-style URLs (empty scheme), check for @ and : pattern
        if not parsed.scheme:
            if '@' not in url or ':' not in url:
                return False

        return True
    except Exception:
        return False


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
            # Validate URL before cloning
            if not validate_git_url(repo.url):
                print(f"Error: Invalid repository URL for {name}: {repo.url}")
                print("  URL must use https, http, git, or ssh scheme")
                sys.exit(1)

            print(f"Cloning {name} ({repo.description})...")
            subprocess.run(
                ["git", "clone", repo.url, str(repo_path)],
                check=True
            )

    print(f"\nAll repositories ready in {REPOS_DIR}")
    print(f"Repositories configured: {', '.join(config.repositories.keys())}")


if __name__ == "__main__":
    setup_repos()
