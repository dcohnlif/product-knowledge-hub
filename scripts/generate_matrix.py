#!/usr/bin/env python3
"""Generate version_matrix.json from operator tags.

This script analyzes the primary operator repository to build a
Bill of Materials (BOM) that maps each product version to its component
versions. It uses git show to read files at each tag without checkout.

The behavior is controlled by product.yaml configuration.

Usage:
    uv run scripts/generate_matrix.py

Output:
    config/version_matrix.json

Environment:
    PRODUCT_CONFIG_PATH: Optional path to product.yaml (defaults to project root)
"""

import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import load_config, ConfigError
from src.constants import GIT_COMMAND_TIMEOUT
from src.utils import version_sort_key

# Configure logging for script
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

OUTPUT_FILE = PROJECT_ROOT / "config" / "version_matrix.json"


def run_git_cmd(args: list[str], cwd: Path) -> str:
    """Run a git command safely without shell interpolation.

    Args:
        args: Git command arguments (without 'git' prefix).
        cwd: Working directory for the command.

    Returns:
        Command stdout as string.

    Raises:
        subprocess.CalledProcessError: If command fails.
        subprocess.TimeoutExpired: If command times out.
    """
    return subprocess.check_output(
        ["git"] + args,
        cwd=cwd,
        text=True,
        stderr=subprocess.DEVNULL,
        timeout=GIT_COMMAND_TIMEOUT,
    ).strip()


def get_component_ref(operator_repo: Path, operator_tag: str, component_path: str, regex_pattern: str) -> str | None:
    """
    Read config file from specific tag without checkout.

    Uses 'git show <tag>:<path>' to read file content at a specific version.
    """
    try:
        content = run_git_cmd(["show", f"{operator_tag}:{component_path}"], cwd=operator_repo)
        match = re.search(regex_pattern, content)
        if match:
            return match.group(1)
    except subprocess.CalledProcessError:
        return None
    return None


def get_component_version_robust(
    operator_repo: Path,
    tag: str,
    component_name: str,
    regex_pattern: str,
    version_paths: list[str] | None = None
) -> str | None:
    """
    Get component version using candidate paths.

    Component configuration files may move across versions, so we try multiple
    possible locations for kustomization files.

    Args:
        operator_repo: Path to the primary operator repository.
        tag: Git tag to check.
        component_name: Component directory name (e.g., "dashboard", "api").
        regex_pattern: Regex to extract version from kustomization.yaml.
        version_paths: Optional explicit paths to check (from configuration).

    Returns:
        Version string or None if not found in any candidate path.
    """
    # Use configured paths if provided
    if version_paths:
        candidates = version_paths
    else:
        # Default candidate paths where kustomization.yaml might live
        candidates = [
            f"components/{component_name}/kustomization.yaml",
            f"config/components/{component_name}/kustomization.yaml",
            f"config/{component_name}/kustomization.yaml",
            f"controllers/{component_name}/config/base/kustomization.yaml",
            f"bundle/manifests/{component_name}/kustomization.yaml",
        ]

    for path in candidates:
        version = get_component_ref(operator_repo, tag, path, regex_pattern)
        if version:
            return version

    return None


def build_matrix() -> None:
    """Build the version matrix from operator tags."""
    try:
        config = load_config()
    except ConfigError as e:
        print(f"Error: {e}")
        sys.exit(1)

    print(f"Generating version matrix for: {config.name}")

    # Find the primary operator repository
    primary_operator = config.get_primary_operator()
    if not primary_operator:
        print("Error: No primary operator repository defined (is_primary_operator: true)")
        print("The primary operator repository is used to extract version tags.")
        sys.exit(1)

    operator_repo = PROJECT_ROOT / "repos" / primary_operator.name
    if not operator_repo.exists():
        print(f"Error: Repository not found at {operator_repo}")
        print("Run 'uv run scripts/setup_repos.py' first.")
        sys.exit(1)

    # Get tag prefixes from configuration
    tag_prefixes = config.version_config.tag_prefixes or ["v*"]

    # Get all version tags
    raw_tags = []
    for prefix in tag_prefixes:
        try:
            tags = run_git_cmd(["tag", "-l", prefix], cwd=operator_repo)
            if tags:
                raw_tags.extend(tags.split('\n'))
        except subprocess.CalledProcessError:
            pass

    # Sort by version number
    tags = sorted([t for t in raw_tags if t], key=version_sort_key)

    if not tags:
        print("No version tags found.")
        return

    # Build component mapping from configuration
    component_mapping = config.version_config.components
    if not component_mapping:
        print("Warning: No components defined in version_config.components")
        print("The matrix will only contain operator versions.")

    matrix = {}
    print(f"Analyzing {len(tags)} versions...")

    for tag in tags:
        print(f"  Processing {tag}...")

        version_data = {}

        # Extract component versions using configuration
        for component_dir, repo_name in component_mapping.items():
            # Get the repository config for version pattern
            repo_config = config.repositories.get(repo_name)
            if repo_config:
                version_pattern = repo_config.version_pattern
                version_paths = repo_config.version_paths
            else:
                version_pattern = r"ref=\s*([v0-9a-z.-]+)"
                version_paths = None

            component_version = get_component_version_robust(
                operator_repo,
                tag,
                component_dir,
                version_pattern,
                version_paths
            )
            version_data[repo_name] = component_version or "unknown"

        # Always include the primary operator version
        version_data[primary_operator.name] = tag

        # Only add if we found at least one component (besides operator)
        has_components = any(v != "unknown" for k, v in version_data.items() if k != primary_operator.name)
        if has_components or not component_mapping:
            matrix[tag] = version_data

    # Write output
    OUTPUT_FILE.parent.mkdir(exist_ok=True)
    with open(OUTPUT_FILE, "w") as f:
        json.dump(matrix, f, indent=2)

    print(f"\nGenerated {OUTPUT_FILE} with {len(matrix)} versions.")

    # Show sample
    if matrix:
        sample_key = list(matrix.keys())[-1]
        print(f"\nSample ({sample_key}):")
        for comp, ver in matrix[sample_key].items():
            print(f"  {comp}: {ver}")


if __name__ == "__main__":
    build_matrix()
