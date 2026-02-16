#!/usr/bin/env python3
"""Generate version_matrix.json from opendatahub-operator tags.

This script analyzes the opendatahub-operator repository to build a
Bill of Materials (BOM) that maps each RHOAI version to its component
versions. It uses git show to read files at each tag without checkout.

Usage:
    uv run scripts/generate_matrix.py

Output:
    config/version_matrix.json
"""

import subprocess
import json
import re
from pathlib import Path

# Get project root (parent of scripts/)
PROJECT_ROOT = Path(__file__).parent.parent
REPO_DIR = PROJECT_ROOT / "repos" / "opendatahub-operator"
OUTPUT_FILE = PROJECT_ROOT / "config" / "version_matrix.json"


def run_cmd(cmd: str, cwd: Path | None = None) -> str:
    """Run a shell command and return output."""
    return subprocess.check_output(
        cmd,
        shell=True,
        cwd=cwd,
        text=True,
        stderr=subprocess.DEVNULL
    ).strip()


def get_component_ref(operator_tag: str, component_path: str, regex_pattern: str) -> str | None:
    """
    Read config file from specific tag without checkout.

    Uses 'git show <tag>:<path>' to read file content at a specific version.
    """
    try:
        content = run_cmd(f"git show {operator_tag}:{component_path}", cwd=REPO_DIR)
        match = re.search(regex_pattern, content)
        if match:
            return match.group(1)
    except subprocess.CalledProcessError:
        return None
    return None


def get_component_version_robust(tag: str, component_name: str, regex_pattern: str) -> str | None:
    """
    Get component version using candidate paths.

    Red Hat engineers move files across versions, so we try multiple
    possible locations for kustomization files.

    Args:
        tag: Git tag to check.
        component_name: Component directory name (e.g., "dashboard", "kserve").
        regex_pattern: Regex to extract version from kustomization.yaml.

    Returns:
        Version string or None if not found in any candidate path.
    """
    # Candidate paths where kustomization.yaml might live
    candidates = [
        f"components/{component_name}/kustomization.yaml",
        f"config/components/{component_name}/kustomization.yaml",
        f"config/{component_name}/kustomization.yaml",
        f"controllers/{component_name}/config/base/kustomization.yaml",
        f"bundle/manifests/{component_name}/kustomization.yaml",
    ]

    for path in candidates:
        version = get_component_ref(tag, path, regex_pattern)
        if version:
            return version

    return None


def parse_version(tag: str) -> list[int]:
    """Parse version tag into sortable list of integers."""
    nums = re.findall(r'\d+', tag)
    return [int(n) for n in nums] if nums else [0]


def build_matrix():
    """Build the version matrix from operator tags."""
    if not REPO_DIR.exists():
        print(f"Error: Repository not found at {REPO_DIR}")
        print("Run 'uv run scripts/setup_repos.py' first.")
        return

    # Get all version tags (v2.x and v3.x)
    raw_tags = []
    for prefix in ["v2*", "v3*"]:
        try:
            tags = run_cmd(f"git tag -l '{prefix}'", cwd=REPO_DIR)
            if tags:
                raw_tags.extend(tags.split('\n'))
        except subprocess.CalledProcessError:
            pass

    # Sort by version number
    tags = sorted([t for t in raw_tags if t], key=parse_version)

    if not tags:
        print("No version tags found.")
        return

    matrix = {}
    print(f"Analyzing {len(tags)} versions...")

    for tag in tags:
        print(f"  Processing {tag}...")

        # Extract component versions using robust candidate path search
        dashboard_v = get_component_version_robust(tag, "dashboard", r"ref=\s*([v0-9.]+)")
        kserve_v = get_component_version_robust(tag, "kserve", r"ref=\s*([v0-9a-z.-]+)")
        dspo_v = get_component_version_robust(tag, "datasciencepipelines", r"ref=\s*([v0-9.]+)")

        # Only add if we found at least one component
        if dashboard_v or kserve_v or dspo_v:
            matrix[tag] = {
                "odh-dashboard": dashboard_v or "unknown",
                "kserve": kserve_v or "unknown",
                "data-science-pipelines-operator": dspo_v or "unknown",
                "opendatahub-operator": tag
            }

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
