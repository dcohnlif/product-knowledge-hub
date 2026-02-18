#!/usr/bin/env python3
"""
Product Knowledge Hub - Setup Wizard

Interactive wizard to generate product.yaml configuration.
Works on Windows, macOS, and Linux.

Usage:
    python scripts/setup_wizard.py
    # or via wrapper scripts:
    ./setup.sh      (Unix)
    setup.bat       (Windows)
"""

import os
import re
import sys
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Optional

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.utils import validate_git_url as _validate_git_url_base

# =============================================================================
# ANSI Colors (with Windows support)
# =============================================================================

# Enable ANSI on Windows 10+
if sys.platform == "win32":
    os.system("")  # Enables ANSI escape sequences in Windows terminal


class Colors:
    """ANSI color codes with fallback for non-color terminals."""

    def __init__(self):
        # Check if we should use colors
        self.enabled = self._supports_color()

        if self.enabled:
            self.RED = "\033[0;31m"
            self.GREEN = "\033[0;32m"
            self.YELLOW = "\033[1;33m"
            self.BLUE = "\033[0;34m"
            self.CYAN = "\033[0;36m"
            self.BOLD = "\033[1m"
            self.NC = "\033[0m"  # No Color
        else:
            self.RED = self.GREEN = self.YELLOW = ""
            self.BLUE = self.CYAN = self.BOLD = self.NC = ""

    def _supports_color(self) -> bool:
        """Check if the terminal supports colors."""
        # Check for NO_COLOR environment variable
        if os.environ.get("NO_COLOR"):
            return False

        # Check if stdout is a terminal
        if not hasattr(sys.stdout, "isatty") or not sys.stdout.isatty():
            return False

        # Check for dumb terminal
        if os.environ.get("TERM") == "dumb":
            return False

        return True


C = Colors()

# =============================================================================
# Configuration Storage
# =============================================================================


class WizardConfig:
    """Stores wizard configuration as it's collected."""

    def __init__(self):
        self.product_name: str = "MyProduct"
        self.repositories: list[dict] = []
        self.primary_repo: str = ""
        self.tag_prefix: str = "v*"


config = WizardConfig()

# =============================================================================
# Helper Functions
# =============================================================================


def clear_screen() -> None:
    """Clear the terminal screen."""
    os.system("cls" if sys.platform == "win32" else "clear")


def print_header(text: str) -> None:
    """Print a section header."""
    print()
    print(f"{C.BLUE}{'━' * 70}{C.NC}")
    print(f"{C.BOLD}  {text}{C.NC}")
    print(f"{C.BLUE}{'━' * 70}{C.NC}")


def print_step(text: str) -> None:
    """Print a step indicator."""
    print()
    print(f"{C.CYAN}▸ {text}{C.NC}")


def print_success(text: str) -> None:
    """Print a success message."""
    print(f"{C.GREEN}✓ {text}{C.NC}")


def print_warning(text: str) -> None:
    """Print a warning message."""
    print(f"{C.YELLOW}⚠ {text}{C.NC}")


def print_error(text: str) -> None:
    """Print an error message."""
    print(f"{C.RED}✗ {text}{C.NC}")


def print_info(text: str) -> None:
    """Print an info message."""
    print(f"  {C.BOLD}{text}{C.NC}")


def read_input(prompt: str, default: str = "") -> str:
    """Read input with an optional default value."""
    if default:
        display_prompt = f"  {prompt} {C.BOLD}[{default}]{C.NC}: "
    else:
        display_prompt = f"  {prompt}: "

    try:
        result = input(display_prompt).strip()
    except EOFError:
        print()
        return default

    return result if result else default


def confirm(prompt: str, default: bool = True) -> bool:
    """Ask a yes/no question."""
    if default:
        hint = f"{C.BOLD}[Y/n]{C.NC}"
    else:
        hint = f"{C.BOLD}[y/N]{C.NC}"

    try:
        result = input(f"  {prompt} {hint}: ").strip().lower()
    except EOFError:
        print()
        return default

    if not result:
        return default

    return result.startswith("y")


def validate_git_url(url: str) -> bool:
    """Validate a git repository URL.

    Uses the shared validation from src.utils, with additional
    pattern matching for common git hosting providers.
    """
    # First check with the shared validator (handles placeholders too)
    if not _validate_git_url_base(url):
        return False

    # Additional checks for common git URL patterns
    patterns = [
        r"^https?://.*\.git$",
        r"^git@.*:.*\.git$",
        r"^https?://github\.com/.+/.+",
        r"^https?://gitlab\.com/.+/.+",
        r"^https?://bitbucket\.org/.+/.+",
        r"^https?://.*/.+/.+",  # Generic HTTPS
    ]

    return any(re.match(pattern, url) for pattern in patterns)


def extract_repo_name(url: str) -> str:
    """Extract a repository name from a URL."""
    # Remove .git suffix
    name = url.rstrip("/")
    if name.endswith(".git"):
        name = name[:-4]

    # Get the last path component
    name = name.split("/")[-1]

    # Also handle git@ style URLs
    if ":" in name:
        name = name.split(":")[-1]

    # Normalize: lowercase, replace special chars with hyphens
    name = re.sub(r"[^a-zA-Z0-9]", "-", name.lower())
    name = re.sub(r"-+", "-", name)  # Collapse multiple hyphens
    name = name.strip("-")

    return name or "repo"


# =============================================================================
# Wizard Steps
# =============================================================================


def show_welcome() -> bool:
    """Show welcome screen and confirm user wants to proceed."""
    clear_screen()
    print()
    print(f"{C.BOLD}╔═══════════════════════════════════════════════════════════════════════╗{C.NC}")
    print(f"{C.BOLD}║                                                                       ║{C.NC}")
    print(f"{C.BOLD}║           {C.CYAN}Product Knowledge Hub - Setup Wizard{C.NC}{C.BOLD}                       ║{C.NC}")
    print(f"{C.BOLD}║                                                                       ║{C.NC}")
    print(f"{C.BOLD}║   This wizard will help you create your product.yaml configuration.  ║{C.NC}")
    print(f"{C.BOLD}║   You can also skip this and edit product.yaml manually.             ║{C.NC}")
    print(f"{C.BOLD}║                                                                       ║{C.NC}")
    print(f"{C.BOLD}╚═══════════════════════════════════════════════════════════════════════╝{C.NC}")
    print()

    return confirm("Ready to begin?")


def get_product_name() -> None:
    """Get the product name from the user."""
    print_header("Step 1: Product Name")
    print()
    print("  Give your product a name. This is used for display purposes.")
    print()

    config.product_name = read_input("Product name", "MyProduct")
    print_success(f"Product name: {config.product_name}")


def get_repositories() -> None:
    """Get repository information from the user."""
    print_header("Step 2: Repositories")
    print()
    print("  Add the Git repositories that make up your product.")
    print("  You can add multiple repositories (frontend, backend, docs, etc.)")
    print()

    repo_count = 0

    while True:
        repo_count += 1

        if repo_count == 1:
            print_step(f"Adding repository #{repo_count}")
        else:
            print()
            if not confirm("Add another repository?"):
                break
            print_step(f"Adding repository #{repo_count}")

        # Get repository URL
        while True:
            url = read_input("Repository URL (e.g., https://github.com/org/repo.git)")

            if not url:
                print_error("Repository URL is required")
                continue

            if not validate_git_url(url):
                print_warning("URL doesn't look like a valid Git repository URL")
                if not confirm("Use it anyway?", default=False):
                    continue

            break

        # Suggest a name based on URL
        suggested_name = extract_repo_name(url)
        name = read_input("Repository name (used in commands)", suggested_name)

        # Get description
        description = read_input("Description (optional)")

        # Store repository info
        config.repositories.append({
            "name": name,
            "url": url,
            "description": description,
        })

        print_success(f"Added: {name}")

    if not config.repositories:
        print_error("At least one repository is required")
        sys.exit(1)

    print()
    print_success(f"Added {len(config.repositories)} repository(s)")


def select_primary_repo() -> None:
    """Select which repository is the primary (has version tags)."""
    print_header("Step 3: Primary Repository")
    print()
    print("  Select which repository contains your version tags (v1.0.0, v2.0.0, etc.)")
    print("  The Knowledge Hub reads version information from this repository.")
    print()

    if len(config.repositories) == 1:
        config.primary_repo = config.repositories[0]["name"]
        print_info(f"Using '{config.primary_repo}' as the primary repository (only one configured)")
    else:
        print("  Available repositories:")
        for i, repo in enumerate(config.repositories, 1):
            print(f"    {i}) {repo['name']}")
        print()

        while True:
            selection = read_input(f"Select primary repository (1-{len(config.repositories)})", "1")

            try:
                idx = int(selection) - 1
                if 0 <= idx < len(config.repositories):
                    config.primary_repo = config.repositories[idx]["name"]
                    break
                else:
                    print_error(f"Please enter a number between 1 and {len(config.repositories)}")
            except ValueError:
                print_error(f"Please enter a number between 1 and {len(config.repositories)}")

    print_success(f"Primary repository: {config.primary_repo}")


def configure_versions() -> None:
    """Configure version tag pattern."""
    print_header("Step 4: Version Tags")
    print()
    print("  What pattern do your version tags follow?")
    print()
    print("    v*        - matches v1.0.0, v2.5.1, etc. (most common)")
    print("    release-* - matches release-1.0, release-2.0, etc.")
    print("    *         - matches all tags")
    print()

    config.tag_prefix = read_input("Tag pattern", "v*")
    print_success(f"Tag pattern: {config.tag_prefix}")


def generate_yaml() -> str:
    """Generate the product.yaml file."""
    print_header("Step 5: Generating Configuration")
    print()

    # Determine output path
    script_dir = Path(__file__).parent
    project_root = script_dir.parent
    output_file = project_root / "product.yaml"

    # Check if file exists
    if output_file.exists():
        print_warning("product.yaml already exists")
        if not confirm("Overwrite it?"):
            output_file = project_root / "product.yaml.new"
            print_info(f"Writing to {output_file.name} instead")

    # Generate YAML content
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    yaml_lines = [
        "# =============================================================================",
        "# PRODUCT KNOWLEDGE HUB CONFIGURATION",
        "# =============================================================================",
        f"# Generated by setup wizard on {timestamp}",
        "#",
        "# To reconfigure, run: ./setup.sh (Unix) or setup.bat (Windows)",
        "# To validate, run: uv run cli.py validate product.yaml",
        "# =============================================================================",
        "",
        f'name: "{config.product_name}"',
        f'description: "Knowledge Hub configuration for {config.product_name}"',
        "",
        "# =============================================================================",
        "# REPOSITORIES",
        "# =============================================================================",
        "",
        "repositories:",
    ]

    # Add each repository
    for repo in config.repositories:
        yaml_lines.append(f"  {repo['name']}:")
        yaml_lines.append(f'    url: "{repo["url"]}"')

        if repo["description"]:
            yaml_lines.append(f'    description: "{repo["description"]}"')

        if repo["name"] == config.primary_repo:
            yaml_lines.append("    is_primary_operator: true")

        yaml_lines.append("")

    # Add version config
    first_repo = config.repositories[0]["name"]
    yaml_lines.extend([
        "# =============================================================================",
        "# VERSION CONFIGURATION",
        "# =============================================================================",
        "",
        "version_config:",
        "  tag_prefixes:",
        f'    - "{config.tag_prefix}"',
        "  components: {}",
        "",
        "# =============================================================================",
        "# OPTIONAL CONFIGURATIONS",
        "# =============================================================================",
        "# Uncomment and customize these sections as needed.",
        "",
        "# Feature detection patterns for check_capability()",
        "# feature_heuristics:",
        "#   dark_mode:",
        f'#     repo: "{first_repo}"',
        '#     pattern: "ThemeContext|DarkModeProvider"',
        '#     description: "Dark mode theme support"',
        "",
        "# UI element search configuration for locate_ui_element()",
        "# ui_search:",
        f'#   default_repo: "{first_repo}"',
        "#   search_paths:",
        '#     - "src/components"',
        '#     - "src/pages"',
        "#   selector_patterns:",
        "#     - 'data-testid[=\"{].*'",
        "#     - 'aria-label[=\"{].*'",
        "",
        "# Backend API search configuration for verify_backend()",
        "# backend_search:",
        "#   route_patterns:",
        '#     typescript: "(app|router)\\.(get|post|put|delete|patch)"',
        '#     python: "@app\\.(get|post|put|delete)|@router\\."',
    ])

    # Write the file
    output_file.write_text("\n".join(yaml_lines) + "\n")

    print_success(f"Created {output_file.name}")
    print()

    return str(output_file)


def show_next_steps(output_file: str) -> None:
    """Show next steps and optionally run setup."""
    print_header("Setup Complete!")
    print()
    print("  Your product.yaml has been configured. Next steps:")
    print()
    print(f"  {C.BOLD}1.{C.NC} Initialize the Knowledge Hub:")
    print(f"     {C.CYAN}uv run cli.py setup{C.NC}")
    print()
    print(f"  {C.BOLD}2.{C.NC} (Optional) Test a search:")
    print(f"     {C.CYAN}uv run cli.py search <version> \"your search term\"{C.NC}")
    print()

    # Determine the project root
    script_dir = Path(__file__).parent
    project_root = script_dir.parent

    setup_succeeded = False

    if confirm("Run 'uv run cli.py setup' now?"):
        print()
        print_step("Running setup...")
        print()

        try:
            subprocess.run(
                ["uv", "run", "cli.py", "setup"],
                cwd=project_root,
                check=True,
            )
            setup_succeeded = True
        except subprocess.CalledProcessError:
            print_error("Setup failed. Please check the error messages above.")
        except FileNotFoundError:
            print_error("Could not find 'uv'. Make sure it's installed and in your PATH.")
    else:
        print()
        print_info("Run 'uv run cli.py setup' when you're ready.")

    # Show MCP configuration instructions
    print()
    print_header("Configure MCP Server")
    print()
    print("  To use this Knowledge Hub with Claude Desktop or other MCP clients,")
    print("  add it as an MCP server.")
    print()
    print(f"  {C.BOLD}Server command:{C.NC}")
    print(f"     {C.CYAN}uv run cli.py serve{C.NC}")
    print()
    print(f"  {C.BOLD}Working directory:{C.NC}")
    print(f"     {C.CYAN}{project_root}{C.NC}")
    print()
    print(f"  {C.BOLD}For Claude Code:{C.NC}")
    print(f"     {C.CYAN}claude mcp add knowledge-hub \"uv run cli.py serve\"{C.NC}")
    print()
    print(f"  {C.BOLD}For Claude Desktop / other clients:{C.NC}")
    print("     See: https://modelcontextprotocol.io/quickstart/user")
    print()
    print("  Add this to your MCP settings (claude_desktop_config.json):")
    print()
    print(f"     {C.CYAN}\"knowledge-hub\": {{{C.NC}")
    print(f"     {C.CYAN}  \"command\": \"uv\",{C.NC}")
    print(f"     {C.CYAN}  \"args\": [\"run\", \"cli.py\", \"serve\"],{C.NC}")
    print(f"     {C.CYAN}  \"cwd\": \"{project_root}\"{C.NC}")
    print(f"     {C.CYAN}}}{C.NC}")
    print()


# =============================================================================
# Main
# =============================================================================


def main() -> None:
    """Run the setup wizard."""
    # Check if running in a terminal
    if not sys.stdin.isatty():
        print_error("This wizard requires an interactive terminal")
        print("  For non-interactive setup, edit product.yaml directly.")
        sys.exit(1)

    try:
        if not show_welcome():
            print()
            print_info("No problem! You can edit product.yaml manually instead.")
            print()
            sys.exit(0)

        get_product_name()
        get_repositories()
        select_primary_repo()
        configure_versions()
        output_file = generate_yaml()
        show_next_steps(output_file)

    except KeyboardInterrupt:
        print()
        print()
        print_info("Setup cancelled. You can edit product.yaml manually.")
        print()
        sys.exit(0)


if __name__ == "__main__":
    main()
