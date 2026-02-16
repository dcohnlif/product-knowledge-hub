#!/usr/bin/env python3
"""RHOAI Knowledge Hub MCP Server.

This module implements the Model Context Protocol (MCP) server that exposes
version-aware code intelligence tools to AI agents. It uses GitLens for
zero-checkout git operations and BOM for version resolution.

Tools provided:
    - list_versions: List available RHOAI versions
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
"""

import asyncio
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

from .git_lens import GitLens, GitLensError
from .bom import BOM

# Project root for resolving paths
PROJECT_ROOT = Path(__file__).parent.parent
REPOS_DIR = PROJECT_ROOT / "repos"

# Feature heuristics for capability checking
# Maps abstract features to concrete code evidence (patterns to search for)
FEATURE_HEURISTICS: dict[str, dict[str, str]] = {
    "kserve_raw": {
        "repo": "kserve",
        "pattern": "RawDeployment",
        "description": "Support for Raw Deployment mode in KServe",
    },
    "model_mesh": {
        "repo": "odh-dashboard",
        "pattern": "ModelMesh",
        "description": "UI support for ModelMesh serving",
    },
    "pipelines_v2": {
        "repo": "data-science-pipelines-operator",
        "pattern": "v2beta1",
        "description": "Data Science Pipelines V2 API",
    },
    "trustyai": {
        "repo": "odh-dashboard",
        "pattern": "TrustyAI|trustyai",
        "description": "TrustyAI model explainability integration",
    },
    "distributed_workloads": {
        "repo": "odh-dashboard",
        "pattern": "DistributedWorkload|distributed-workload",
        "description": "Distributed workload management (Kueue/Ray)",
    },
    "model_registry": {
        "repo": "odh-dashboard",
        "pattern": "ModelRegistry|model-registry",
        "description": "Model Registry UI integration",
    },
}

# Initialize server and core components
server = Server("rhoai-knowledge-hub")
bom = BOM()

# Repository lenses (lazy initialization)
_lenses: dict[str, GitLens] = {}


def get_lens(repo_name: str) -> GitLens:
    """Get or create GitLens for a repository.

    Args:
        repo_name: Repository name (e.g., "odh-dashboard").

    Returns:
        GitLens instance for the repository.

    Raises:
        ValueError: If repository doesn't exist.
    """
    if repo_name not in _lenses:
        repo_path = REPOS_DIR / repo_name
        if not repo_path.exists():
            raise ValueError(f"Repository not found: {repo_name}. Run setup_repos.py first.")
        _lenses[repo_name] = GitLens(repo_path)
    return _lenses[repo_name]


def available_repos() -> list[str]:
    """List available repositories."""
    if not REPOS_DIR.exists():
        return []
    return [d.name for d in REPOS_DIR.iterdir() if d.is_dir() and (d / ".git").exists()]


@server.list_tools()
async def list_tools() -> list[Tool]:
    """List all available MCP tools."""
    return [
        Tool(
            name="list_versions",
            description="List all available RHOAI versions in the knowledge base.",
            inputSchema={
                "type": "object",
                "properties": {},
            },
        ),
        Tool(
            name="search_code",
            description=(
                "Search RHOAI code using regex. Searches git history directly - "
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
                        "description": "RHOAI version (e.g., '2.16', 'v2.16.0', 'latest')",
                    },
                    "repo": {
                        "type": "string",
                        "enum": [
                            "odh-dashboard",
                            "opendatahub-operator",
                            "kserve",
                            "data-science-pipelines-operator",
                            "opendatahub-tests",
                        ],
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
                "Read a file from RHOAI repos at a specific version. "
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
                        "description": "RHOAI version",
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
                "Searches the dashboard frontend source code at the specified version."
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
                        "description": "RHOAI version",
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
                "Searches both dashboard backend (TypeScript) and Go operators."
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
                        "description": "RHOAI version",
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
                        "description": "RHOAI version",
                    },
                },
                "required": ["concept", "version"],
            },
        ),
        Tool(
            name="refresh_knowledge",
            description=(
                "Triggers a git fetch to discover new RHOAI versions. "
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
                "Verifies if a feature is supported in target RHOAI version by checking "
                "for code artifacts. Use this BEFORE testing a feature to avoid false failures."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "feature_name": {
                        "type": "string",
                        "description": (
                            "Feature to check. Available: "
                            + ", ".join(FEATURE_HEURISTICS.keys())
                        ),
                    },
                    "version": {
                        "type": "string",
                        "description": "RHOAI version to check against",
                    },
                },
                "required": ["feature_name", "version"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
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
            return [TextContent(type="text", text=f"Unknown tool: {name}")]
    except Exception as e:
        return [TextContent(type="text", text=f"Error: {str(e)}")]


async def handle_list_versions() -> list[TextContent]:
    """Handle list_versions tool."""
    if not bom.is_loaded():
        return [TextContent(
            type="text",
            text="Version matrix not loaded. Run 'uv run scripts/generate_matrix.py' first.",
        )]

    versions = bom.list_versions()
    result = {
        "total_versions": len(versions),
        "versions": versions,
        "latest": versions[-1] if versions else None,
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_search_code(args: dict) -> list[TextContent]:
    """Handle search_code tool."""
    version = args["version"]
    repo = args["repo"]
    pattern = args["pattern"]
    path = args.get("path", ".")

    # Resolve version to component tag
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
            for m in matches[:50]  # Limit results
        ],
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_read_file(args: dict) -> list[TextContent]:
    """Handle read_file tool."""
    version = args["version"]
    repo = args["repo"]
    file_path = args["file_path"]
    start_line = args.get("start_line")
    end_line = args.get("end_line")

    tag = bom.get_component_tag(version, repo)
    if not tag:
        return [TextContent(type="text", text=f"Unknown version: {version}")]

    try:
        lens = get_lens(repo)
    except ValueError as e:
        return [TextContent(type="text", text=str(e))]

    try:
        if start_line and end_line:
            content = lens.read_lines(tag, file_path, start_line, end_line)
        else:
            content = lens.read_file(tag, file_path)
    except GitLensError as e:
        return [TextContent(type="text", text=f"Error reading file: {e}")]

    return [TextContent(type="text", text=content)]


async def handle_locate_ui_element(args: dict) -> list[TextContent]:
    """Handle locate_ui_element tool.

    Searches the dashboard frontend for UI selectors matching the label.
    """
    version = args["version"]
    label = args["label"]
    component = args.get("component", "")

    # Always search dashboard for UI elements
    tag = bom.get_component_tag(version, "odh-dashboard")
    if not tag:
        return [TextContent(type="text", text=f"Unknown version: {version}")]

    try:
        lens = get_lens("odh-dashboard")
    except ValueError as e:
        return [TextContent(type="text", text=str(e))]

    # Extract keywords from label
    keywords = re.findall(r"\w+", label.lower())

    # Build search path
    if component:
        # Narrow search to component-specific directories
        search_paths = [
            f"frontend/src/pages/{component}",
            f"frontend/src/components/{component}",
            f"frontend/src/**/*{component}*",
        ]
    else:
        search_paths = ["frontend/src"]

    all_matches = []

    # Search for data-testid attributes
    for keyword in keywords[:3]:  # Limit to avoid too many searches
        for path in search_paths:
            try:
                # Search for data-testid
                matches = lens.search(tag, f'data-testid[="{{].*{keyword}', path, ignore_case=True)
                all_matches.extend(matches)

                # Search for aria-label
                matches = lens.search(tag, f'aria-label[="{{].*{keyword}', path, ignore_case=True)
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
            # Analyze if selector is static or dynamic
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
        "matches": unique_matches[:20],  # Limit results
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_verify_backend(args: dict) -> list[TextContent]:
    """Handle verify_backend tool.

    Searches for API routes and types across dashboard backend and Go operators.
    """
    version = args["version"]
    feature = args["feature"]

    keywords = re.findall(r"\w+", feature.lower())
    results: dict[str, Any] = {"feature": feature, "version": version, "routes": [], "types": []}

    # Search dashboard backend
    dashboard_tag = bom.get_component_tag(version, "odh-dashboard")
    if dashboard_tag:
        try:
            lens = get_lens("odh-dashboard")

            # Find Express routes
            for kw in keywords[:2]:
                routes = lens.search(
                    dashboard_tag,
                    rf"(app|router)\.(get|post|put|delete|patch).*{kw}",
                    "backend/src",
                    ignore_case=True,
                )
                results["routes"].extend([
                    {"file": r.file, "line": r.line, "content": r.content}
                    for r in routes
                ])

            # Find TypeScript types/interfaces
            for kw in keywords[:2]:
                types = lens.search(
                    dashboard_tag,
                    rf"(interface|type)\s+\w*{kw}",
                    "frontend/src",
                    ignore_case=True,
                )
                results["types"].extend([
                    {"file": t.file, "line": t.line, "content": t.content}
                    for t in types
                ])
        except (ValueError, GitLensError):
            pass

    # Search operator for Go types
    operator_tag = bom.get_component_tag(version, "opendatahub-operator")
    if operator_tag:
        try:
            lens = get_lens("opendatahub-operator")
            for kw in keywords[:2]:
                types = lens.search(
                    operator_tag,
                    rf"type\s+\w*{kw}\w*\s+struct",
                    ".",
                    ignore_case=True,
                )
                results["types"].extend([
                    {"file": t.file, "line": t.line, "content": t.content, "language": "go"}
                    for t in types
                ])
        except (ValueError, GitLensError):
            pass

    return [TextContent(type="text", text=json.dumps(results, indent=2))]


async def handle_cross_reference(args: dict) -> list[TextContent]:
    """Handle cross_reference tool.

    Links documentation concepts to implementation code.
    """
    version = args["version"]
    concept = args["concept"]

    keywords = re.findall(r"\w+", concept.lower())
    results: dict[str, Any] = {
        "concept": concept,
        "version": version,
        "documentation": [],
        "implementation": [],
    }

    # Search for documentation (markdown, comments)
    for repo in ["odh-dashboard", "opendatahub-operator"]:
        tag = bom.get_component_tag(version, repo)
        if not tag:
            continue

        try:
            lens = get_lens(repo)

            # Search markdown docs
            for kw in keywords[:2]:
                docs = lens.search(tag, kw, "docs", ignore_case=True)
                docs.extend(lens.search(tag, kw, "README", ignore_case=True))
                results["documentation"].extend([
                    {"file": d.file, "line": d.line, "content": d.content[:100], "repo": repo}
                    for d in docs[:5]
                ])

            # Search implementation
            for kw in keywords[:2]:
                impl = lens.search(tag, rf"(func|function|class|def)\s+\w*{kw}", ".", ignore_case=True)
                results["implementation"].extend([
                    {"file": i.file, "line": i.line, "content": i.content, "repo": repo}
                    for i in impl[:10]
                ])
        except (ValueError, GitLensError):
            continue

    return [TextContent(type="text", text=json.dumps(results, indent=2))]


async def handle_refresh_knowledge() -> list[TextContent]:
    """Handle refresh_knowledge tool.

    Triggers git fetch and reloads the BOM. Useful for containerized deployments
    that need to discover new versions without restart.
    """
    global bom

    # Run setup_repos.py to fetch latest
    setup_script = PROJECT_ROOT / "scripts" / "setup_repos.py"
    try:
        subprocess.run(
            ["python3", str(setup_script)],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            timeout=300,  # 5 minute timeout
        )
    except subprocess.CalledProcessError as e:
        return [TextContent(type="text", text=f"Error fetching repos: {e.stderr}")]
    except subprocess.TimeoutExpired:
        return [TextContent(type="text", text="Timeout fetching repositories")]

    # Regenerate BOM
    matrix_script = PROJECT_ROOT / "scripts" / "generate_matrix.py"
    try:
        subprocess.run(
            ["python3", str(matrix_script)],
            cwd=PROJECT_ROOT,
            check=True,
            capture_output=True,
            timeout=300,
        )
    except subprocess.CalledProcessError as e:
        return [TextContent(type="text", text=f"Error generating matrix: {e.stderr}")]

    # Reload BOM
    bom.reload()

    # Clear lens cache
    global _lenses
    _lenses = {}

    result = {
        "status": "success",
        "message": "Knowledge base updated successfully",
        "versions_available": len(bom.list_versions()),
        "latest_version": bom.list_versions()[-1] if bom.list_versions() else None,
    }
    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def handle_check_capability(args: dict) -> list[TextContent]:
    """Handle check_capability tool.

    Verifies if a feature is supported in the target RHOAI version by
    searching for code artifacts. This prevents false test failures when
    testing features that don't exist in older versions.
    """
    feature_name = args["feature_name"]
    version = args["version"]

    # Check if feature is known
    if feature_name not in FEATURE_HEURISTICS:
        available = list(FEATURE_HEURISTICS.keys())
        result = {
            "supported": False,
            "error": f"Unknown feature '{feature_name}'",
            "available_features": available,
        }
        return [TextContent(type="text", text=json.dumps(result, indent=2))]

    rule = FEATURE_HEURISTICS[feature_name]
    repo = rule["repo"]
    pattern = rule["pattern"]
    description = rule["description"]

    # Resolve version to component tag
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
            for m in matches[:3]
        ]

    return [TextContent(type="text", text=json.dumps(result, indent=2))]


async def main():
    """Run the MCP server."""
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream)


if __name__ == "__main__":
    asyncio.run(main())
