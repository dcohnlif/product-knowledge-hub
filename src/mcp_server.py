#!/usr/bin/env python3
"""Product Knowledge Hub MCP Server.

This module implements the Model Context Protocol (MCP) server that exposes
version-aware code intelligence tools to AI agents. It uses GitLens for
zero-checkout git operations and BOM for version resolution.

The server behavior is configured via product.yaml, making it work with
any product's repositories.

Tools provided:
    - list_versions: List available product versions
    - search_code: Regex search across repository at specific version
    - read_file: Read file content at specific version
    - locate_ui_element: Find UI selectors for Playwright tests
    - verify_backend: Find API routes and types
    - cross_reference: Link documentation concepts to implementation
    - refresh_knowledge: Hot refresh for containerized deployments
    - check_capability: Verify feature support before testing (autonomous agents)

Usage:
    # Start server (stdio mode for local sidecar)
    uv run python -m src.mcp_server

    # Or via CLI
    uv run cli.py serve

Environment:
    PRODUCT_CONFIG_PATH: Optional path to product.yaml
"""

__all__ = [
    "server",
    "get_bom",
    "get_lens",
    "available_repos",
    "main",
]

import asyncio
import json
import logging
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .git_lens import GitLens, GitLensError
from .bom import BOM
from .config import load_config, get_config, ConfigError
from .constants import (
    REFRESH_TIMEOUT,
    MAX_DISPLAYED_RESULTS,
    MAX_UI_MATCHES,
    MAX_CROSS_REF_DOCS,
    MAX_CROSS_REF_IMPL,
    MAX_KEYWORD_SEARCHES,
    MAX_KEYWORDS_PER_SEARCH,
    MAX_CONTENT_PREVIEW_LENGTH,
    MAX_SAMPLE_LOCATIONS,
)
from .utils import get_product_name

logger = logging.getLogger(__name__)

# Project root for resolving paths
PROJECT_ROOT = Path(__file__).parent.parent
REPOS_DIR = PROJECT_ROOT / "repos"

# Initialize server
server = Server("product-knowledge-hub")

# Lazy-initialized BOM instance (prevents import-time side effects)
_bom: BOM | None = None

# Repository lenses (lazy initialization)
_lenses: dict[str, GitLens] = {}


def get_bom() -> BOM:
    """Get the BOM instance, creating it lazily if needed.

    This ensures the BOM is not loaded at import time, which would
    cause issues if the configuration isn't ready yet.

    Returns:
        The BOM instance.
    """
    global _bom
    if _bom is None:
        _bom = BOM()
    return _bom


def validate_args(args: dict[str, Any], required: list[str]) -> None:
    """Validate that required arguments are present.

    Args:
        args: The arguments dictionary to validate.
        required: List of required argument names.

    Raises:
        ValueError: If any required arguments are missing.
    """
    missing = [k for k in required if k not in args or args[k] is None]
    if missing:
        raise ValueError(f"Missing required arguments: {', '.join(missing)}")


def get_lens(repo_name: str) -> GitLens:
    """Get or create GitLens for a repository.

    Args:
        repo_name: Repository name (e.g., "my-frontend").

    Returns:
        GitLens instance for the repository.

    Raises:
        ValueError: If repository doesn't exist.
    """
    if repo_name not in _lenses:
        repo_path = REPOS_DIR / repo_name
        if not repo_path.exists():
            raise ValueError(f"Repository not found: {repo_name}. Run setup first.")
        _lenses[repo_name] = GitLens(repo_path)
    return _lenses[repo_name]


def available_repos() -> list[str]:
    """List available repositories."""
    if not REPOS_DIR.exists():
        return []
    return [d.name for d in REPOS_DIR.iterdir() if d.is_dir() and (d / ".git").exists()]


def _get_feature_heuristics() -> dict[str, dict[str, str]]:
    """Get feature heuristics from configuration."""
    try:
        config = get_config()
        return {
            name: {
                "repo": h.repo,
                "pattern": h.pattern,
                "description": h.description,
            }
            for name, h in config.feature_heuristics.items()
        }
    except ConfigError:
        return {}


def _get_repo_list() -> list[str]:
    """Get list of configured repositories."""
    try:
        config = get_config()
        return config.list_repos()
    except ConfigError:
        return available_repos()


# _get_product_name is imported from .utils


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List all available MCP tools."""
    product_name = get_product_name()
    repos = _get_repo_list()
    feature_heuristics = _get_feature_heuristics()

    return [
        Tool(
            name="list_versions",
            description=f"List all available {product_name} versions in the knowledge base.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="search_code",
            description=(
                f"Search {product_name} code using regex. Searches git history directly - "
                "no checkout needed. Returns matching file locations and content."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "pattern": {
                        "type": "string",
                        "description": "Regex pattern to search for (e.g., 'data-testid.*project')",
                    },
                    "version": {
                        "type": "string",
                        "description": f"{product_name} version (e.g., '2.16', 'v2.16.0', 'latest')",
                    },
                    "repo": {
                        "type": "string",
                        "enum": repos if repos else None,
                        "description": "Repository to search",
                    },
                    "path": {
                        "type": "string",
                        "description": "Path filter within repo (e.g., 'frontend/src/pages')",
                    },
                },
                "required": ["pattern", "version", "repo"],
            },
        ),
        Tool(
            name="read_file",
            description=(
                f"Read a file from {product_name} repos at a specific version. "
                "No checkout needed. Supports optional line range."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path to file within repo (e.g., 'frontend/src/App.tsx')",
                    },
                    "version": {
                        "type": "string",
                        "description": f"{product_name} version",
                    },
                    "repo": {
                        "type": "string",
                        "description": "Repository name",
                    },
                    "start_line": {
                        "type": "integer",
                        "description": "Start line (1-based, optional)",
                    },
                    "end_line": {
                        "type": "integer",
                        "description": "End line (1-based, optional)",
                    },
                },
                "required": ["file_path", "version", "repo"],
            },
        ),
        Tool(
            name="locate_ui_element",
            description=(
                "Find UI selectors (data-testid, aria-label, id) for Playwright tests. "
                "Searches the frontend source code at the specified version."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "label": {
                        "type": "string",
                        "description": "UI element label or description (e.g., 'Create Project button', 'Pipeline table')",
                    },
                    "version": {
                        "type": "string",
                        "description": f"{product_name} version",
                    },
                    "component": {
                        "type": "string",
                        "description": (
                            "UI component area to narrow search (e.g., 'pipelines', 'model-serving', "
                            "'projects', 'workbenches'). Optional but improves performance."
                        ),
                    },
                },
                "required": ["label", "version"],
            },
        ),
        Tool(
            name="verify_backend",
            description=(
                "Find backend API routes and types for a feature. "
                "Searches backend code for routes and type definitions."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "feature": {
                        "type": "string",
                        "description": "Feature to find API for (e.g., 'projects', 'inference service')",
                    },
                    "version": {
                        "type": "string",
                        "description": f"{product_name} version",
                    },
                },
                "required": ["feature", "version"],
            },
        ),
        Tool(
            name="cross_reference",
            description=(
                "Link documentation concept to implementation code. "
                "Searches both docs and code to explain how a feature is implemented."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "concept": {
                        "type": "string",
                        "description": "Documentation concept to find (e.g., 'model serving', 'pipeline run')",
                    },
                    "version": {
                        "type": "string",
                        "description": f"{product_name} version",
                    },
                },
                "required": ["concept", "version"],
            },
        ),
        Tool(
            name="refresh_knowledge",
            description=(
                f"Triggers a git fetch to discover new {product_name} versions. "
                "Use this in containerized deployments to update without restart."
            ),
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="check_capability",
            description=(
                f"Verifies if a feature is supported in target {product_name} version by checking "
                "for code artifacts. Use this BEFORE testing a feature to avoid false failures."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "feature_name": {
                        "type": "string",
                        "description": (
                            "Feature to check. Available: "
                            + ", ".join(feature_heuristics.keys()) if feature_heuristics else "None configured"
                        ),
                    },
                    "version": {
                        "type": "string",
                        "description": f"{product_name} version to check against",
                    },
                },
                "required": ["feature_name", "version"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    """Handle tool invocations."""
    try:
        if name == "list_versions":
            return await handle_list_versions()
        elif name == "search_code":
            return await handle_search_code(arguments)
        elif name == "read_file":
            return await handle_read_file(arguments)
        elif name == "locate_ui_element":
            return await handle_locate_ui_element(arguments)
        elif name == "verify_backend":
            return await handle_verify_backend(arguments)
        elif name == "cross_reference":
            return await handle_cross_reference(arguments)
        elif name == "refresh_knowledge":
            return await handle_refresh_knowledge()
        elif name == "check_capability":
            return await handle_check_capability(arguments)
        else:
            logger.warning("Unknown tool requested: %s", name)
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except (GitLensError, ConfigError, ValueError, KeyError) as e:
        # Expected errors - return user-friendly message
        logger.info("Tool %s returned error: %s", name, e)
        return [TextContent(type="text", text=f"Error: {str(e)}")]
    except Exception as e:
        # Unexpected errors - log full traceback for debugging
        logger.exception("Unexpected error in tool %s: %s", name, e)
        return [TextContent(type="text", text=f"Internal error: {str(e)}")]


async def handle_list_versions() -> list[TextContent]:
    """Handle list_versions tool."""
    bom = get_bom()
    if not bom.is_loaded():
        return [TextContent(
            type="text",
            text="Version matrix not loaded. Run 'uv run scripts/generate_matrix.py' first.",
        )]

    versions = bom.list_versions()
    result = {
        "product": get_product_name(),
        "total_versions": len(versions),
        "versions": versions,
        "latest": versions[-1] if versions else None,
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_search_code(args: dict[str, Any]) -> list[TextContent]:
    """Handle search_code tool."""
    validate_args(args, ["version", "repo", "pattern"])
    version = str(args["version"])
    repo = str(args["repo"])
    pattern = str(args["pattern"])
    path = str(args.get("path", "."))

    # Resolve version to component tag
    bom = get_bom()
    tag = bom.get_component_tag(version, repo)
    if not tag:
        return [TextContent(type="text", text=f"Unknown version: {version}")]

    try:
        lens = get_lens(repo)
    except ValueError as e:
        return [TextContent(type="text", text=str(e))]

    matches = lens.search(tag, pattern, path)

    result = {
        "version": version,
        "repo": repo,
        "tag": tag,
        "pattern": pattern,
        "path": path,
        "total_matches": len(matches),
        "matches": [
            {"file": m.file, "line": m.line, "content": m.content}
            for m in matches[:MAX_DISPLAYED_RESULTS]
        ],
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_read_file(args: dict[str, Any]) -> list[TextContent]:
    """Handle read_file tool."""
    validate_args(args, ["version", "repo", "file_path"])
    version = str(args["version"])
    repo = str(args["repo"])
    file_path = str(args["file_path"])
    start_line = args.get("start_line")
    end_line = args.get("end_line")

    bom = get_bom()
    tag = bom.get_component_tag(version, repo)
    if not tag:
        return [TextContent(type="text", text=f"Unknown version: {version}")]

    try:
        lens = get_lens(repo)
    except ValueError as e:
        return [TextContent(type="text", text=str(e))]

    try:
        if start_line and end_line:
            content = lens.read_lines(tag, file_path, int(start_line), int(end_line))
        else:
            content = lens.read_file(tag, file_path)
    except GitLensError as e:
        return [TextContent(type="text", text=f"Error reading file: {e}")]

    return [TextContent(type="text", text=content)]


async def handle_locate_ui_element(args: dict[str, Any]) -> list[TextContent]:
    """Handle locate_ui_element tool.

    Searches the configured UI repository for UI selectors matching the label.
    """
    validate_args(args, ["version", "label"])
    version = str(args["version"])
    label = str(args["label"])
    component = str(args.get("component", ""))

    # Get UI search configuration
    try:
        config = get_config()
        ui_config = config.ui_search
        ui_repo = ui_config.default_repo
        base_search_paths = ui_config.search_paths or ["frontend/src"]
        selector_patterns = ui_config.selector_patterns or ['data-testid[="{].*', 'aria-label[="{].*']
    except ConfigError:
        ui_repo = available_repos()[0] if available_repos() else None
        base_search_paths = ["frontend/src"]
        selector_patterns = ['data-testid[="{].*', 'aria-label[="{].*']

    if not ui_repo:
        return [TextContent(type="text", text="No UI repository configured")]

    bom = get_bom()
    tag = bom.get_component_tag(version, ui_repo)
    if not tag:
        return [TextContent(type="text", text=f"Unknown version: {version}")]

    try:
        lens = get_lens(ui_repo)
    except ValueError as e:
        return [TextContent(type="text", text=str(e))]

    # Extract keywords from label
    keywords = re.findall(r"\w+", label.lower())

    # Build search paths
    if component:
        search_paths = [
            f"{base}/{component}" for base in base_search_paths
        ] + [f"{base}/**/*{component}*" for base in base_search_paths]
    else:
        search_paths = base_search_paths

    all_matches = []

    # Search for selectors
    for keyword in keywords[:MAX_KEYWORD_SEARCHES]:
        for path in search_paths:
            for pattern_template in selector_patterns:
                try:
                    pattern = pattern_template.replace(".*", f".*{keyword}")
                    matches = lens.search(tag, pattern, path, ignore_case=True)
                    all_matches.extend(matches)
                except GitLensError:
                    continue

    # Deduplicate by file:line
    seen = set()
    unique_matches = []
    for m in all_matches:
        key = (m.file, m.line)
        if key not in seen:
            seen.add(key)
            selector_info = lens.analyze_selector(m.content)
            unique_matches.append({
                "file": m.file,
                "line": m.line,
                "content": m.content,
                "selector_type": selector_info.get("type", "unknown"),
                "hint": selector_info.get("hint", ""),
            })

    result = {
        "version": version,
        "label": label,
        "component": component or "all",
        "tag": tag,
        "selectors_found": len(unique_matches),
        "matches": unique_matches[:MAX_UI_MATCHES],
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_verify_backend(args: dict[str, Any]) -> list[TextContent]:
    """Handle verify_backend tool.

    Searches for API routes and types using configuration.
    """
    validate_args(args, ["version", "feature"])
    version = str(args["version"])
    feature = str(args["feature"])

    keywords = re.findall(r"\w+", feature.lower())
    results: dict[str, Any] = {"feature": feature, "version": version, "routes": [], "types": []}

    # Get backend search configuration
    try:
        config = get_config()
        backend_config = config.backend_search
        route_patterns = backend_config.route_patterns
        type_patterns = backend_config.type_patterns
        search_paths = backend_config.search_paths
    except ConfigError:
        route_patterns = {"typescript": r"(app|router)\.(get|post|put|delete|patch)"}
        type_patterns = {"typescript": r"(interface|type)\s+\w*", "go": r"type\s+\w+\s+struct"}
        search_paths = {}

    # Search each configured repository
    bom = get_bom()
    for repo_name in _get_repo_list():
        tag = bom.get_component_tag(version, repo_name)
        if not tag:
            continue

        try:
            lens = get_lens(repo_name)
        except ValueError:
            continue

        repo_paths = search_paths.get(repo_name, {})

        # Search for routes
        route_path = repo_paths.get("routes", ".")
        for lang, pattern_template in route_patterns.items():
            for kw in keywords[:MAX_KEYWORDS_PER_SEARCH]:
                try:
                    pattern = rf"{pattern_template}.*{kw}"
                    routes = lens.search(tag, pattern, route_path, ignore_case=True)
                    results["routes"].extend([
                        {"file": r.file, "line": r.line, "content": r.content, "repo": repo_name}
                        for r in routes
                    ])
                except GitLensError:
                    pass

        # Search for types
        type_path = repo_paths.get("types", ".")
        for lang, pattern_template in type_patterns.items():
            for kw in keywords[:MAX_KEYWORDS_PER_SEARCH]:
                try:
                    pattern = rf"{pattern_template}.*{kw}"
                    types = lens.search(tag, pattern, type_path, ignore_case=True)
                    results["types"].extend([
                        {"file": t.file, "line": t.line, "content": t.content, "repo": repo_name, "language": lang}
                        for t in types
                    ])
                except GitLensError:
                    pass

    return [TextContent(type="text", text=json.dumps(results, indent=2))]


async def handle_cross_reference(args: dict[str, Any]) -> list[TextContent]:
    """Handle cross_reference tool.

    Links documentation concepts to implementation code.
    """
    validate_args(args, ["version", "concept"])
    version = str(args["version"])
    concept = str(args["concept"])

    keywords = re.findall(r"\w+", concept.lower())
    results: dict[str, Any] = {
        "concept": concept,
        "version": version,
        "documentation": [],
        "implementation": [],
    }

    # Search all repositories
    bom = get_bom()
    for repo_name in _get_repo_list():
        tag = bom.get_component_tag(version, repo_name)
        if not tag:
            continue

        try:
            lens = get_lens(repo_name)
        except ValueError:
            continue

        # Search markdown docs
        for kw in keywords[:MAX_KEYWORDS_PER_SEARCH]:
            try:
                docs = lens.search(tag, kw, "docs", ignore_case=True)
                docs.extend(lens.search(tag, kw, "README", ignore_case=True))
                results["documentation"].extend([
                    {"file": d.file, "line": d.line, "content": d.content[:MAX_CONTENT_PREVIEW_LENGTH], "repo": repo_name}
                    for d in docs[:MAX_CROSS_REF_DOCS]
                ])
            except GitLensError:
                pass

        # Search implementation
        for kw in keywords[:MAX_KEYWORDS_PER_SEARCH]:
            try:
                impl = lens.search(tag, rf"(func|function|class|def)\s+\w*{kw}", ".", ignore_case=True)
                results["implementation"].extend([
                    {"file": i.file, "line": i.line, "content": i.content, "repo": repo_name}
                    for i in impl[:MAX_CROSS_REF_IMPL]
                ])
            except GitLensError:
                pass

    return [TextContent(type="text", text=json.dumps(results, indent=2))]


async def handle_refresh_knowledge() -> list[TextContent]:
    """Handle refresh_knowledge tool.

    Triggers git fetch and reloads the BOM. Useful for containerized deployments
    that need to discover new versions without restart.
    """
    global _bom, _lenses

    # Run setup_repos.py to fetch latest
    setup_script = PROJECT_ROOT / "scripts" / "setup_repos.py"
    try:
        subprocess.run(
            [sys.executable, str(setup_script)],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            timeout=REFRESH_TIMEOUT,
        )
    except subprocess.CalledProcessError as e:
        return [TextContent(type="text", text=f"Error fetching repos: {e.stderr}")]
    except subprocess.TimeoutExpired:
        return [TextContent(type="text", text="Timeout fetching repositories")]

    # Regenerate BOM
    matrix_script = PROJECT_ROOT / "scripts" / "generate_matrix.py"
    try:
        subprocess.run(
            [sys.executable, str(matrix_script)],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            timeout=REFRESH_TIMEOUT,
        )
    except subprocess.CalledProcessError as e:
        return [TextContent(type="text", text=f"Error generating matrix: {e.stderr}")]

    # Reload BOM
    bom = get_bom()
    bom.reload()

    # Clear lens cache
    _lenses = {}

    versions = bom.list_versions()
    result = {
        "status": "success",
        "product": get_product_name(),
        "message": "Knowledge base updated successfully",
        "versions_available": len(versions),
        "latest_version": versions[-1] if versions else None,
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_check_capability(args: dict[str, Any]) -> list[TextContent]:
    """Handle check_capability tool.

    Verifies if a feature is supported in the target version by
    searching for code artifacts. This prevents false test failures when
    testing features that don't exist in older versions.
    """
    validate_args(args, ["feature_name", "version"])
    feature_name = str(args["feature_name"])
    version = str(args["version"])

    feature_heuristics = _get_feature_heuristics()

    # Check if feature is known
    if feature_name not in feature_heuristics:
        available = list(feature_heuristics.keys())
        result = {
            "supported": False,
            "error": f"Unknown feature '{feature_name}'",
            "available_features": available,
        }
        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    rule = feature_heuristics[feature_name]
    repo = rule["repo"]
    pattern = rule["pattern"]
    description = rule["description"]

    # Resolve version to component tag
    bom = get_bom()
    tag = bom.get_component_tag(version, repo)
    if not tag:
        result = {
            "supported": False,
            "feature": feature_name,
            "version": version,
            "reason": f"Component {repo} not found in version {version}",
        }
        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    # Search for code evidence
    try:
        lens = get_lens(repo)
        matches = lens.search(tag, pattern, ".")
    except (ValueError, GitLensError) as e:
        result = {
            "supported": False,
            "feature": feature_name,
            "version": version,
            "error": str(e),
        }
        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    is_supported = len(matches) > 0

    result = {
        "supported": is_supported,
        "feature": feature_name,
        "version": version,
        "description": description,
        "repo": repo,
        "tag": tag,
        "evidence": (
            f"Found {len(matches)} occurrences of '{pattern}' in {repo}@{tag}"
            if is_supported
            else f"Pattern '{pattern}' not found in {repo}@{tag}"
        ),
    }

    # Include sample matches if supported
    if is_supported and matches:
        result["sample_locations"] = [
            {"file": m.file, "line": m.line}
            for m in matches[:MAX_SAMPLE_LOCATIONS]
        ]

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def main():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream)


if __name__ == "__main__":
    asyncio.run(main())
