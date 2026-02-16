# RHOAI Knowledge Hub — Implementation Plan

This document provides step-by-step implementation instructions with code samples.

## Prerequisites

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) package manager
- Git 2.25+
- ~2GB disk space for repository clones

## Phase 1: Project Setup

### 1.1 Initialize Project

```bash
cd ~/GIT/rhoai-knowledge-hub
uv init
uv add mcp click pydantic
```

### 1.2 Directory Structure

```
rhoai-knowledge-hub/
├── config/
│   └── version_matrix.json      # Generated BOM
├── repos/                        # Git clones
├── src/
│   ├── __init__.py
│   ├── git_lens.py
│   ├── bom.py
│   └── mcp_server.py
├── scripts/
│   ├── generate_matrix.py
│   └── setup_repos.py
├── docs/
├── cli.py
└── pyproject.toml
```

## Phase 2: Repository Setup Script

**File:** `scripts/setup_repos.py`

This script clones all RHOAI repositories once. Subsequent updates use `git fetch`.

```python
#!/usr/bin/env python3
"""Clone all RHOAI repositories."""

import subprocess
import os

REPOS = {
    "odh-dashboard": "https://github.com/opendatahub-io/odh-dashboard.git",
    "opendatahub-operator": "https://github.com/opendatahub-io/opendatahub-operator.git",
    "kserve": "https://github.com/opendatahub-io/kserve.git",
    "data-science-pipelines-operator": "https://github.com/opendatahub-io/data-science-pipelines-operator.git",
    "opendatahub-tests": "https://github.com/opendatahub-io/opendatahub-tests.git",
}

REPOS_DIR = "repos"

def setup_repos():
    os.makedirs(REPOS_DIR, exist_ok=True)

    for name, url in REPOS.items():
        path = os.path.join(REPOS_DIR, name)
        if os.path.exists(path):
            print(f"Fetching {name}...")
            subprocess.run(["git", "fetch", "--all", "--tags"], cwd=path)
        else:
            print(f"Cloning {name}...")
            subprocess.run(["git", "clone", url, path])

if __name__ == "__main__":
    setup_repos()
```

**Usage:**

```bash
uv run scripts/setup_repos.py
```

## Phase 3: BOM Generator

**File:** `scripts/generate_matrix.py`

Generates `version_matrix.json` by parsing opendatahub-operator tags.

**Key Feature: Candidate Path Search**

Red Hat engineers move files across versions. Instead of hardcoding paths, we try multiple candidate locations:

```python
def get_component_version_robust(tag, component_name, regex_pattern):
    """Get component version using candidate paths."""
    candidates = [
        f"components/{component_name}/kustomization.yaml",
        f"config/components/{component_name}/kustomization.yaml",
        f"config/{component_name}/kustomization.yaml",
        f"controllers/{component_name}/config/base/kustomization.yaml",
    ]

    for path in candidates:
        version = get_component_ref(tag, path, regex_pattern)
        if version:
            return version
    return None
```

**Full Implementation:**

```python
#!/usr/bin/env python3
"""Generate version_matrix.json from opendatahub-operator tags."""

import subprocess
import json
import re
import os

REPO_DIR = "repos/opendatahub-operator"
OUTPUT_FILE = "config/version_matrix.json"

def run_cmd(cmd, cwd=None):
    return subprocess.check_output(cmd, shell=True, cwd=cwd, text=True).strip()

def get_component_ref(operator_tag, component_path, regex_pattern):
    """Read config file from specific tag without checkout."""
    try:
        content = run_cmd(f"git show {operator_tag}:{component_path}", cwd=REPO_DIR)
        match = re.search(regex_pattern, content)
        if match:
            return match.group(1)
    except subprocess.CalledProcessError:
        return None
    return None

def build_matrix():
    # Get all version tags
    raw_tags = run_cmd("git tag -l 'v2*'", cwd=REPO_DIR).split('\n')
    raw_tags += run_cmd("git tag -l 'v3*'", cwd=REPO_DIR).split('\n')

    def parse_version(tag):
        nums = re.findall(r'\d+', tag)
        return [int(n) for n in nums] if nums else [0]

    tags = sorted([t for t in raw_tags if t], key=parse_version)
    matrix = {}

    print(f"Analyzing {len(tags)} versions...")

    for tag in tags:
        print(f"  Processing {tag}...")

        # Extract component versions from kustomization files
        dashboard_v = get_component_ref(
            tag,
            "components/dashboard/kustomization.yaml",
            r"ref=\s*([v0-9.]+)"
        )

        kserve_v = get_component_ref(
            tag,
            "components/kserve/kustomization.yaml",
            r"ref=\s*([v0-9a-z.-]+)"
        )

        dspo_v = get_component_ref(
            tag,
            "components/datasciencepipelines/kustomization.yaml",
            r"ref=\s*([v0-9.]+)"
        )

        if dashboard_v:  # Only add if we found at least dashboard
            matrix[tag] = {
                "odh-dashboard": dashboard_v,
                "kserve": kserve_v or "unknown",
                "data-science-pipelines-operator": dspo_v or "unknown",
                "opendatahub-operator": tag
            }

    os.makedirs("config", exist_ok=True)
    with open(OUTPUT_FILE, "w") as f:
        json.dump(matrix, f, indent=2)

    print(f"\nGenerated {OUTPUT_FILE} with {len(matrix)} versions.")

if __name__ == "__main__":
    build_matrix()
```

**Usage:**

```bash
uv run scripts/generate_matrix.py
```

## Phase 4: GitLens Module

**File:** `src/git_lens.py`

Core zero-checkout git operations.

```python
"""Zero-checkout git operations using git grep and git show."""

import subprocess
from dataclasses import dataclass
from typing import List, Optional
from pathlib import Path


@dataclass
class SearchMatch:
    file: str
    line: int
    content: str


class GitLens:
    """Search and read git repos without checkout."""

    def __init__(self, repo_path: str | Path):
        self.repo_path = Path(repo_path)

    def _run(self, args: List[str]) -> str:
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.repo_path,
                capture_output=True,
                text=True,
                check=True
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            if "grep" in args:
                return ""  # No matches is not an error
            raise

    def search(
        self,
        version_tag: str,
        pattern: str,
        path_filter: str = ".",
        ignore_case: bool = False
    ) -> List[SearchMatch]:
        """
        Search code at a specific version using git grep.
        No checkout required.
        """
        args = ["grep", "-n", "-I"]
        if ignore_case:
            args.append("-i")
        args.extend([pattern, version_tag, "--", path_filter])

        output = self._run(args)
        if not output:
            return []

        results = []
        for line in output.splitlines():
            # Format: <tag>:<path>:<line>:<content>
            parts = line.split(":", 3)
            if len(parts) >= 4:
                results.append(SearchMatch(
                    file=parts[1],
                    line=int(parts[2]),
                    content=parts[3].strip()
                ))
        return results

    def read_file(self, version_tag: str, file_path: str) -> str:
        """
        Read entire file at a specific version using git show.
        No checkout required.
        """
        return self._run(["show", f"{version_tag}:{file_path}"])

    def read_lines(
        self,
        version_tag: str,
        file_path: str,
        start: int,
        end: int
    ) -> str:
        """Read specific line range from a file."""
        content = self.read_file(version_tag, file_path)
        lines = content.splitlines()
        return "\n".join(lines[start-1:end])

    def list_files(self, version_tag: str, path: str = "") -> List[str]:
        """List files at a path in a specific version."""
        output = self._run(["ls-tree", "-r", "--name-only", version_tag, path])
        return output.splitlines() if output else []

    def file_exists(self, version_tag: str, file_path: str) -> bool:
        """Check if a file exists at a specific version."""
        try:
            self._run(["cat-file", "-e", f"{version_tag}:{file_path}"])
            return True
        except subprocess.CalledProcessError:
            return False
```

**Key Operations:**

| Method | Git Command | Purpose |
|--------|-------------|---------|
| `search()` | `git grep <pattern> <tag>` | Find code patterns |
| `read_file()` | `git show <tag>:<path>` | Read file content |
| `list_files()` | `git ls-tree -r <tag>` | List files in directory |

## Phase 5: BOM Loader

**File:** `src/bom.py`

```python
"""Bill of Materials - version mapping."""

import json
from pathlib import Path
from typing import Dict, Optional
from dataclasses import dataclass


@dataclass
class VersionInfo:
    rhoai_version: str
    odh_dashboard: str
    kserve: str
    dspo: str
    operator: str


class BOM:
    """Load and query version_matrix.json."""

    def __init__(self, matrix_path: str = "config/version_matrix.json"):
        self.matrix_path = Path(matrix_path)
        self._matrix: Dict = {}
        self._load()

    def _load(self):
        if self.matrix_path.exists():
            with open(self.matrix_path) as f:
                self._matrix = json.load(f)

    def get_version(self, rhoai_version: str) -> Optional[VersionInfo]:
        """Get component versions for an RHOAI version."""
        key = f"v{rhoai_version}" if not rhoai_version.startswith("v") else rhoai_version

        if key in self._matrix:
            v = self._matrix[key]
            return VersionInfo(
                rhoai_version=rhoai_version,
                odh_dashboard=v.get("odh-dashboard", "unknown"),
                kserve=v.get("kserve", "unknown"),
                dspo=v.get("data-science-pipelines-operator", "unknown"),
                operator=v.get("opendatahub-operator", key),
            )
        return None

    def list_versions(self) -> list[str]:
        """List all available RHOAI versions."""
        return sorted(self._matrix.keys())

    def get_component_tag(self, rhoai_version: str, component: str) -> Optional[str]:
        """Get the git tag for a specific component at a version."""
        info = self.get_version(rhoai_version)
        if not info:
            return None

        mapping = {
            "odh-dashboard": info.odh_dashboard,
            "dashboard": info.odh_dashboard,
            "kserve": info.kserve,
            "dspo": info.dspo,
            "data-science-pipelines-operator": info.dspo,
            "operator": info.operator,
            "opendatahub-operator": info.operator,
        }
        return mapping.get(component.lower())
```

## Phase 6: MCP Server

**File:** `src/mcp_server.py`

This is the AI agent interface. Key tools:

| Tool | Input | Output |
|------|-------|--------|
| `list_versions` | — | Available RHOAI versions |
| `search_code` | `pattern`, `version`, `repo`, `path` | Matching code locations |
| `read_file` | `file_path`, `version`, `repo`, `start_line`, `end_line` | File content |
| `locate_ui_element` | `label`, `version`, `component` | UI selectors for Playwright |
| `verify_backend` | `feature`, `version` | API routes and types |
| `cross_reference` | `concept`, `version` | Docs and implementation links |
| `refresh_knowledge` | — | Hot refresh status |

See full implementation in `src/mcp_server.py`.

### Dynamic Selector Detection

The `locate_ui_element` tool identifies dynamic selectors:

```python
def analyze_selector(content: str) -> dict:
    """Analyze if selector is static or dynamic."""
    if "${" in content or "{`" in content:
        return {
            "type": "dynamic",
            "hint": "Selector is constructed dynamically"
        }
    return {"type": "static"}
```

### Hot Refresh (Containerized Deployments)

The `refresh_knowledge` tool solves the "stale knowledge" problem in Mode B (containerized):

```python
@mcp.tool()
async def refresh_knowledge():
    """Triggers git fetch to discover new RHOAI versions."""
    subprocess.run(["python3", "scripts/setup_repos.py"])
    bom.reload()
    return {"status": "success", "versions_available": len(bom.list_versions())}
```

This allows agents (or cron jobs) to update the knowledge base without container restart.

## Phase 7: CLI

**File:** `cli.py`

Management commands:

```bash
# Initial setup
uv run cli.py setup

# Update repos
uv run cli.py update

# List versions
uv run cli.py versions

# Quick search
uv run cli.py search 2.16 "data-testid" --repo odh-dashboard

# Start MCP server
uv run cli.py serve
```

## Phase 8: Claude Desktop Integration

**File:** `.mcp.json`

```json
{
  "mcpServers": {
    "rhoai-knowledge": {
      "command": "uv",
      "args": ["run", "python", "-m", "src.mcp_server"],
      "cwd": "/path/to/rhoai-knowledge-hub"
    }
  }
}
```

## Implementation Checklist

### Phase 1: Foundation

- [ ] Create directory structure
- [ ] Initialize with `uv init`
- [ ] Add dependencies: `mcp`, `click`, `pydantic`

### Phase 2: Repository Setup

- [ ] Implement `scripts/setup_repos.py`
- [ ] Run: clone all 5 repositories
- [ ] Verify: `ls repos/` shows all repos

### Phase 3: BOM Generation

- [ ] Implement `scripts/generate_matrix.py`
- [ ] Run: generate version matrix
- [ ] Verify: `config/version_matrix.json` exists with multiple versions

### Phase 4: GitLens

- [ ] Implement `src/git_lens.py`
- [ ] Test: `search()` finds data-testid patterns
- [ ] Test: `read_file()` returns file content
- [ ] Verify: no checkout occurs (check `git status`)

### Phase 5: BOM Loader

- [ ] Implement `src/bom.py`
- [ ] Test: `get_component_tag("2.16", "odh-dashboard")` returns correct tag
- [ ] Test: `list_versions()` returns sorted version list

### Phase 6: MCP Server

- [ ] Implement `src/mcp_server.py`
- [ ] Test: `list_versions` returns versions
- [ ] Test: `search_code` finds patterns
- [ ] Test: `locate_ui_element` finds selectors
- [ ] Test: dynamic selectors are flagged

### Phase 7: CLI

- [ ] Implement `cli.py`
- [ ] Test: `setup`, `update`, `versions`, `search` commands
- [ ] Test: `serve` starts MCP server

### Phase 8: Integration

- [ ] Create `.mcp.json` for Claude Desktop
- [ ] End-to-end test: AI agent generates Playwright test with real selectors

## Validation Tests

### Test 1: Zero-Checkout Verification

```bash
cd repos/odh-dashboard
git status  # Should show clean working directory

# Run search
uv run cli.py search v2.15.0 "data-testid"

git status  # Should still be clean - no checkout occurred
```

### Test 2: Version Isolation

```python
from src.git_lens import GitLens
from src.bom import BOM

bom = BOM()
lens = GitLens("repos/odh-dashboard")

# Search same pattern in different versions
v216 = bom.get_component_tag("2.16", "odh-dashboard")
v300 = bom.get_component_tag("3.0", "odh-dashboard")

results_216 = lens.search(v216, "create-project")
results_300 = lens.search(v300, "create-project")

# Results should differ if UI changed between versions
```

### Test 3: Selector Detection

```python
# Should find and categorize selectors
results = locate_ui_element("Create Project button", "2.16")

for match in results["matches"]:
    print(f"{match['file']}:{match['line']}")
    print(f"  Selector: {match['content']}")
    print(f"  Type: {match['hint']}")
```

## Estimated Implementation Time

| Phase | Effort |
|-------|--------|
| Phase 1-2: Setup | 1-2 hours |
| Phase 3: BOM Generator | 2-3 hours |
| Phase 4-5: GitLens + BOM | 3-4 hours |
| Phase 6: MCP Server | 4-6 hours |
| Phase 7-8: CLI + Integration | 2-3 hours |
| **Total** | **12-18 hours** |

## Files Summary

| File | Lines | Purpose |
|------|-------|---------|
| `scripts/setup_repos.py` | ~30 | Clone repositories |
| `scripts/generate_matrix.py` | ~60 | Generate BOM |
| `src/git_lens.py` | ~80 | Zero-checkout git operations |
| `src/bom.py` | ~60 | Version matrix loader |
| `src/mcp_server.py` | ~200 | MCP tools for AI agents |
| `cli.py` | ~80 | Management CLI |
| **Total** | **~510** | |
