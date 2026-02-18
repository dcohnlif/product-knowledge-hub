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

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config, ConfigError
from src.utils import validate_git_url, is_placeholder_url

# Configure logging for script
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

REPOS_DIR = PROJECT_ROOT / "repos"


def print_configuration_help():
    """Print helpful instructions for configuring product.yaml."""
    print("\n" + "=" * 70)
    print("CONFIGURATION REQUIRED")
    print("=" * 70)
    print("""
The product.yaml file contains placeholder URLs that need to be updated.

Edit 'product.yaml' and replace the placeholder URL with your repository:

  Single repository example:

    name: "MyProject"
    repositories:
      my-app:
        url: "https://github.com/YOUR-ORG/YOUR-REPO.git"  # <-- Change this!
        is_primary_operator: true
    version_config:
      tag_prefixes: ["v*"]

  Multiple repositories example:

    repositories:
      frontend:
        url: "https://github.com/myorg/frontend.git"
        is_primary_operator: true   # Pick ONE repo for version tags
      backend:
        url: "https://github.com/myorg/backend.git"

Tip: Run 'uv run cli.py validate product.yaml' to check your configuration.
""")
    print("=" * 70)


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
            # Check for placeholder URLs first
            if is_placeholder_url(repo.url):
                print(f"Error: Repository '{name}' has a placeholder URL: {repo.url}")
                print_configuration_help()
                sys.exit(1)

            # Validate URL before cloning
            if not validate_git_url(repo.url):
                print(f"Error: Invalid repository URL for {name}: {repo.url}")
                print("  URL must use https, http, git, or ssh scheme")
                sys.exit(1)

            print(f"Cloning {name} ({repo.description})...")
            try:
                subprocess.run(
                    ["git", "clone", repo.url, str(repo_path)],
                    check=True,
                    capture_output=True,
                    text=True
                )
            except subprocess.CalledProcessError as e:
                print(f"\nError: Failed to clone repository '{name}'")
                print(f"  URL: {repo.url}")
                if e.stderr:
                    # Extract the key error message
                    stderr_lines = e.stderr.strip().split('\n')
                    for line in stderr_lines:
                        if 'fatal:' in line or 'error:' in line:
                            print(f"  Git: {line.strip()}")
                            break
                    else:
                        print(f"  Git: {stderr_lines[-1].strip()}")

                print("\nPossible causes:")
                print("  - The repository URL is incorrect")
                print("  - The repository does not exist or is private")
                print("  - You don't have access to the repository")
                print("  - Network connectivity issues")
                print("\nPlease verify the URL in product.yaml and try again.")
                sys.exit(1)

    print(f"\nAll repositories ready in {REPOS_DIR}")
    print(f"Repositories configured: {', '.join(config.repositories.keys())}")


if __name__ == "__main__":
    setup_repos()
