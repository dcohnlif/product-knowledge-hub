#!/usr/bin/env python3
"""RHOAI Knowledge Hub CLI.

Management commands for the knowledge hub:
- setup: Clone repositories and generate version matrix
- update: Fetch latest from all repositories
- versions: List available RHOAI versions
- search: Quick code search for testing
- serve: Start the MCP server

Usage:
    uv run cli.py setup
    uv run cli.py versions
    uv run cli.py search 2.16 "data-testid" --repo odh-dashboard
    uv run cli.py serve
"""

import subprocess
import json
from pathlib import Path

import click

PROJECT_ROOT = Path(__file__).parent


@click.group()
def cli():
    """RHOAI Knowledge Hub management commands."""
    pass


@cli.command()
def setup():
    """Clone all repositories and generate version matrix.

    This is the first command to run after cloning the project.
    It clones all RHOAI repositories and generates the BOM.
    """
    click.echo("Setting up RHOAI Knowledge Hub...\n")

    # Clone/fetch repositories
    click.echo("Step 1: Setting up repositories...")
    setup_script = PROJECT_ROOT / "scripts" / "setup_repos.py"
    result = subprocess.run(
        ["python3", str(setup_script)],
        cwd=PROJECT_ROOT,
    )
    if result.returncode != 0:
        click.echo("Error setting up repositories", err=True)
        return

    click.echo()

    # Generate version matrix
    click.echo("Step 2: Generating version matrix...")
    matrix_script = PROJECT_ROOT / "scripts" / "generate_matrix.py"
    result = subprocess.run(
        ["python3", str(matrix_script)],
        cwd=PROJECT_ROOT,
    )
    if result.returncode != 0:
        click.echo("Error generating version matrix", err=True)
        return

    click.echo("\nSetup complete! You can now use the knowledge hub.")
    click.echo("Try: uv run cli.py versions")


@cli.command()
def update():
    """Fetch latest from all repositories.

    Run this periodically to get new RHOAI versions and tags.
    """
    repos_dir = PROJECT_ROOT / "repos"

    if not repos_dir.exists():
        click.echo("No repositories found. Run 'setup' first.", err=True)
        return

    for repo in repos_dir.iterdir():
        if repo.is_dir() and (repo / ".git").exists():
            click.echo(f"Updating {repo.name}...")
            subprocess.run(
                ["git", "fetch", "--all", "--tags"],
                cwd=repo,
                capture_output=True,
            )

    click.echo("\nRepositories updated. Run 'uv run scripts/generate_matrix.py' to update the BOM.")


@cli.command()
def versions():
    """List available RHOAI versions.

    Shows all versions in the version matrix with their component tags.
    """
    matrix_path = PROJECT_ROOT / "config" / "version_matrix.json"

    if not matrix_path.exists():
        click.echo("Version matrix not found. Run 'setup' first.", err=True)
        return

    with open(matrix_path) as f:
        matrix = json.load(f)

    if not matrix:
        click.echo("No versions found in matrix.", err=True)
        return

    click.echo(f"Available RHOAI versions ({len(matrix)} total):\n")

    # Sort versions
    def version_key(v):
        import re
        nums = re.findall(r'\d+', v)
        return [int(n) for n in nums] if nums else [0]

    for version in sorted(matrix.keys(), key=version_key):
        components = matrix[version]
        click.echo(f"{version}:")
        for comp, tag in components.items():
            click.echo(f"  {comp}: {tag}")
        click.echo()


@cli.command()
@click.argument("version")
@click.argument("pattern")
@click.option("--repo", default="odh-dashboard", help="Repository to search")
@click.option("--path", default=".", help="Path filter within repo")
@click.option("-i", "--ignore-case", is_flag=True, help="Case insensitive search")
def search(version: str, pattern: str, repo: str, path: str, ignore_case: bool):
    """Quick search for testing.

    Example: uv run cli.py search 2.16 "data-testid" --repo odh-dashboard
    """
    from src.git_lens import GitLens, GitLensError
    from src.bom import BOM

    bom = BOM()

    if not bom.is_loaded():
        click.echo("Version matrix not loaded. Run 'setup' first.", err=True)
        return

    tag = bom.get_component_tag(version, repo)
    if not tag:
        click.echo(f"Unknown version or repo: {version} / {repo}", err=True)
        return

    repo_path = PROJECT_ROOT / "repos" / repo
    if not repo_path.exists():
        click.echo(f"Repository not found: {repo}. Run 'setup' first.", err=True)
        return

    try:
        lens = GitLens(repo_path)
        matches = lens.search(tag, pattern, path, ignore_case=ignore_case)
    except GitLensError as e:
        click.echo(f"Search error: {e}", err=True)
        return

    click.echo(f"Searching {repo} @ {tag} for '{pattern}'...")
    click.echo(f"Found {len(matches)} matches:\n")

    for m in matches[:30]:  # Limit output
        click.echo(f"{m.file}:{m.line}: {m.content}")

    if len(matches) > 30:
        click.echo(f"\n... and {len(matches) - 30} more matches")


@cli.command()
@click.argument("version")
@click.argument("file_path")
@click.option("--repo", default="odh-dashboard", help="Repository name")
@click.option("--start", type=int, help="Start line (1-based)")
@click.option("--end", type=int, help="End line (1-based)")
def read(version: str, file_path: str, repo: str, start: int, end: int):
    """Read a file at a specific version.

    Example: uv run cli.py read 2.16 frontend/src/App.tsx --repo odh-dashboard
    """
    from src.git_lens import GitLens, GitLensError
    from src.bom import BOM

    bom = BOM()
    tag = bom.get_component_tag(version, repo)

    if not tag:
        click.echo(f"Unknown version or repo: {version} / {repo}", err=True)
        return

    repo_path = PROJECT_ROOT / "repos" / repo
    try:
        lens = GitLens(repo_path)
        if start and end:
            content = lens.read_lines(tag, file_path, start, end)
        else:
            content = lens.read_file(tag, file_path)
        click.echo(content)
    except GitLensError as e:
        click.echo(f"Error: {e}", err=True)


@cli.command()
def serve():
    """Start the MCP server.

    This starts the server in stdio mode for local sidecar deployment.
    """
    click.echo("Starting RHOAI Knowledge Hub MCP server...")
    subprocess.run(
        ["python3", "-m", "src.mcp_server"],
        cwd=PROJECT_ROOT,
    )


@cli.command()
def status():
    """Show knowledge hub status.

    Displays information about loaded versions and repository state.
    """
    from src.bom import BOM

    click.echo("RHOAI Knowledge Hub Status\n")

    # Check repos
    repos_dir = PROJECT_ROOT / "repos"
    if repos_dir.exists():
        repos = [d.name for d in repos_dir.iterdir() if d.is_dir() and (d / ".git").exists()]
        click.echo(f"Repositories: {len(repos)} cloned")
        for repo in repos:
            click.echo(f"  - {repo}")
    else:
        click.echo("Repositories: Not set up")

    click.echo()

    # Check BOM
    bom = BOM()
    if bom.is_loaded():
        versions = bom.list_versions()
        click.echo(f"Version matrix: {len(versions)} versions")
        if versions:
            click.echo(f"  Latest: {versions[-1]}")
            click.echo(f"  Oldest: {versions[0]}")
    else:
        click.echo("Version matrix: Not generated")

    click.echo()

    # Check MCP config
    mcp_config = PROJECT_ROOT / ".mcp.json"
    if mcp_config.exists():
        click.echo("MCP config: Present")
    else:
        click.echo("MCP config: Not configured")


if __name__ == "__main__":
    cli()
