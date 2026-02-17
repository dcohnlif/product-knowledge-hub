#!/usr/bin/env python3
"""Product Knowledge Hub CLI.

Management commands for the knowledge hub:
- setup: Clone repositories and generate version matrix
- update: Fetch latest from all repositories
- versions: List available product versions
- search: Quick code search for testing
- serve: Start the MCP server
- config: Show current configuration

Usage:
    uv run cli.py setup
    uv run cli.py versions
    uv run cli.py search v1.0.0 "data-testid" --repo my-frontend
    uv run cli.py serve

Environment:
    PRODUCT_CONFIG_PATH: Optional path to product.yaml
"""

import subprocess
import json
from pathlib import Path

import click

PROJECT_ROOT = Path(__file__).parent


def _get_product_name() -> str:
    """Get the product name from configuration."""
    try:
        from src.config import get_config, ConfigError
        return get_config().name
    except ConfigError:
        # Config not available, use generic name
        return "Product"
    except ImportError:
        # Module not available (shouldn't happen normally)
        return "Product"


@click.group()
def cli():
    """Product Knowledge Hub management commands."""
    pass


@cli.command()
def setup():
    """Clone all repositories and generate version matrix.

    This is the first command to run after cloning the project.
    It clones all product repositories and generates the BOM.
    """
    product_name = _get_product_name()
    click.echo(f"Setting up {product_name} Knowledge Hub...\n")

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

    Run this periodically to get new product versions and tags.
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
    """List available product versions.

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

    product_name = _get_product_name()
    click.echo(f"Available {product_name} versions ({len(matrix)} total):\n")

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
@click.option("--repo", help="Repository to search (uses first available if not specified)")
@click.option("--path", default=".", help="Path filter within repo")
@click.option("-i", "--ignore-case", is_flag=True, help="Case insensitive search")
def search(version: str, pattern: str, repo: str | None, path: str, ignore_case: bool):
    """Quick search for testing.

    Example: uv run cli.py search v1.0.0 "data-testid" --repo my-frontend
    """
    from src.git_lens import GitLens, GitLensError
    from src.bom import BOM

    bom = BOM()

    if not bom.is_loaded():
        click.echo("Version matrix not loaded. Run 'setup' first.", err=True)
        return

    # If no repo specified, use first available
    if not repo:
        components = bom.list_components()
        if components:
            repo = components[0]
        else:
            click.echo("No repositories found. Run 'setup' first.", err=True)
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


@cli.command("read")
@click.argument("version")
@click.argument("file_path")
@click.option("--repo", help="Repository name (uses first available if not specified)")
@click.option("--start", type=int, help="Start line (1-based)")
@click.option("--end", type=int, help="End line (1-based)")
def read_file(version: str, file_path: str, repo: str | None, start: int, end: int):
    """Read a file at a specific version.

    Example: uv run cli.py read v1.0.0 src/App.tsx --repo my-frontend
    """
    from src.git_lens import GitLens, GitLensError
    from src.bom import BOM

    bom = BOM()

    # If no repo specified, use first available
    if not repo:
        components = bom.list_components()
        if components:
            repo = components[0]
        else:
            click.echo("No repositories found. Run 'setup' first.", err=True)
            return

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
    product_name = _get_product_name()
    click.echo(f"Starting {product_name} Knowledge Hub MCP server...")
    subprocess.run(
        ["python3", "-m", "src.mcp_server"],
        cwd=PROJECT_ROOT,
    )


@cli.command()
def status():
    """Show knowledge hub status.

    Displays information about loaded versions, repository state, and configuration.
    """
    from src.bom import BOM

    product_name = _get_product_name()
    click.echo(f"{product_name} Knowledge Hub Status\n")

    # Show configuration
    try:
        from src.config import get_config, ConfigError
        config = get_config()
        click.echo(f"Product: {config.name}")
        click.echo(f"Description: {config.description}")
        click.echo(f"Configured repos: {', '.join(config.list_repos())}")
    except ConfigError as e:
        click.echo(f"Configuration: Not loaded ({e})")
    except ImportError as e:
        click.echo(f"Configuration: Module error ({e})")

    click.echo()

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


@cli.command()
def config():
    """Show current product configuration.

    Displays the loaded product.yaml configuration.
    """
    try:
        from src.config import get_config, ConfigError
        cfg = get_config()

        click.echo("Product Configuration")
        click.echo("=" * 40)
        click.echo(f"Name: {cfg.name}")
        click.echo(f"Description: {cfg.description}")
        click.echo()

        click.echo("Repositories:")
        for name, repo in cfg.repositories.items():
            operator_mark = " (primary operator)" if repo.is_primary_operator else ""
            click.echo(f"  {name}{operator_mark}")
            click.echo(f"    URL: {repo.url}")
            if repo.aliases:
                click.echo(f"    Aliases: {', '.join(repo.aliases)}")

        click.echo()
        click.echo("Feature Heuristics:")
        for name, heuristic in cfg.feature_heuristics.items():
            click.echo(f"  {name}: {heuristic.description}")

        click.echo()
        click.echo("Version Config:")
        click.echo(f"  Tag prefixes: {cfg.version_config.tag_prefixes}")
        click.echo(f"  Components: {cfg.version_config.components}")

    except ConfigError as e:
        click.echo(f"Configuration error: {e}", err=True)
    except ImportError as e:
        click.echo(f"Module import error: {e}", err=True)


@cli.command()
@click.argument("config_path", type=click.Path(exists=True))
def validate(config_path: str):
    """Validate a product.yaml configuration file.

    Example: uv run cli.py validate /path/to/product.yaml
    """
    from src.config import load_config, ConfigError

    try:
        config = load_config(config_path)
        click.echo(f"Configuration valid: {config.name}")
        click.echo(f"  Repositories: {len(config.repositories)}")
        click.echo(f"  Feature heuristics: {len(config.feature_heuristics)}")

        # Check for primary operator
        primary = config.get_primary_operator()
        if primary:
            click.echo(f"  Primary operator: {primary.name}")
        else:
            click.echo("  Warning: No primary operator defined (is_primary_operator: true)")

    except ConfigError as e:
        click.echo(f"Configuration invalid: {e}", err=True)


if __name__ == "__main__":
    cli()
