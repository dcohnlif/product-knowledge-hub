# RHOAI Knowledge Hub

Version-aware code intelligence for AI agents working with Red Hat OpenShift AI (RHOAI).

## Overview

The RHOAI Knowledge Hub provides AI agents with "X-Ray Vision" into RHOAI source code. It enables:

- **Version-specific code search** — Find UI selectors, API routes, and types at any RHOAI version
- **Zero-checkout operations** — Query any version without disk-heavy git checkouts
- **Bill of Materials (BOM)** — Maps RHOAI versions to component versions automatically

## Quick Start

```bash
# Install dependencies
uv sync

# Clone repositories and generate version matrix
uv run cli.py setup

# Check status
uv run cli.py status

# List available versions
uv run cli.py versions

# Search for UI selectors
uv run cli.py search 2.16 "data-testid.*project" --repo odh-dashboard
```

## MCP Server

The knowledge hub exposes tools via the Model Context Protocol (MCP):

| Tool | Purpose |
|------|---------|
| `list_versions` | List available RHOAI versions |
| `locate_ui_element` | Find UI selectors for Playwright tests |
| `verify_backend` | Find API routes and types |
| `search_code` | Regex search at specific version |
| `read_file` | Read file content at version |
| `refresh_knowledge` | Hot refresh for containerized deployments |
| `check_capability` | Verify feature support before testing (autonomous agents) |

### Start the server

```bash
uv run cli.py serve
```

### Claude Desktop Integration

Add to `~/.config/claude/mcp.json`:

```json
{
  "mcpServers": {
    "rhoai-knowledge": {
      "command": "uv",
      "args": ["run", "cli.py", "serve"],
      "cwd": "/path/to/rhoai-knowledge-hub"
    }
  }
}
```

## Architecture

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full system design.

**Key Innovation: Zero-Checkout**

Traditional code search requires checking out each version:

```bash
# Slow approach
git checkout v2.16.0
grep -r "data-testid" frontend/src/
```

We use git's built-in capabilities:

```bash
# Fast approach (no checkout)
git grep "data-testid" v2.16.0 -- frontend/src/
git show v2.16.0:frontend/src/App.tsx
```

## Project Structure

```
rhoai-knowledge-hub/
├── config/
│   └── version_matrix.json   # Generated BOM
├── repos/                     # Cloned repositories
├── src/
│   ├── git_lens.py           # Zero-checkout git operations
│   ├── bom.py                # Version matrix loader
│   └── mcp_server.py         # MCP tools
├── scripts/
│   ├── setup_repos.py        # Clone repositories
│   └── generate_matrix.py    # Generate BOM
├── docs/
│   ├── ARCHITECTURE.md       # System design
│   └── IMPLEMENTATION_PLAN.md
└── cli.py                    # Management CLI
```

## Updating

To get new RHOAI versions:

```bash
# Fetch latest from all repos
uv run cli.py update

# Regenerate version matrix
uv run scripts/generate_matrix.py
```

Or use the MCP tool:

```
refresh_knowledge()
```

## Requirements

- Python 3.11+
- [uv](https://github.com/astral-sh/uv)
- Git 2.25+
- ~2GB disk space for repository clones

## License

Apache 2.0
