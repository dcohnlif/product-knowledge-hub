# Product Knowledge Hub

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://github.com/dcohnlif/product-knowledge-hub/blob/main/LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![GitHub](https://img.shields.io/github/stars/dcohnlif/product-knowledge-hub?style=social)](https://github.com/dcohnlif/product-knowledge-hub)

**Give your AI Agents "X-Ray Vision" into your source code.**

> Query any version. Find any selector. Verify any feature. Instantly.

---

## Why This Exists

AI agents are powerful, but when they generate tests, they often "hallucinate" selectors or assume features exist in versions where they don't. This leads to flaky tests and broken pipelines.

**Product Knowledge Hub** solves this by giving your Agent a direct line to the **Source of Truth**—your codebase. It allows agents to "teleport" into any version of your product to retrieve accurate, version-specific facts without the slowness of checking out git branches.

| The Old Way (Guesswork) | The Knowledge Hub Way (Ground Truth) |
|-------------------------|---------------------------------------|
| Agent guesses `data-testid="submit"` | Agent looks up `data-testid="submit-btn-v2"` |
| Agent fails on v2.16 because it assumes v3.0 features | Agent verifies feature existence before testing |
| Context switching takes seconds/minutes (Git checkout) | Context switching takes milliseconds (Zero-Checkout) |

---

## Key Capabilities

- **Zero-Checkout Architecture** — Search code, read files, and grep patterns across 10+ versions simultaneously without touching your disk.

- **Automatic BOM Mapping** — Translates marketing versions (e.g., "v2.16") into exact technical commit hashes for every microservice and component.

- **Native MCP Support** — Plug-and-play with Claude Desktop, Cursor, or any MCP-compliant agent.

- **Hallucination Guardrails** — Agents can use `check_capability` to verify if a feature exists before attempting to test it.

---

## Quick Start

Get up and running in less than 2 minutes.

### 1. Install & Sync

```bash
git clone https://github.com/dcohnlif/product-knowledge-hub.git
cd product-knowledge-hub
uv sync
```

### 2. Define Your Product

Create a simple `product.yaml` to tell the Hub where your code lives.

```yaml
name: "MySaaSPlatform"
repositories:
  frontend:
    url: "https://github.com/myorg/frontend.git"
    is_primary_operator: true  # Tags here define your product versions
version_config:
  tag_prefixes: ["v*"]
```

### 3. Initialize

```bash
# Clones repos (once) and generates the version matrix
uv run cli.py setup
```

### 4. Give Your Agent Superpowers

Start the MCP server to expose tools to your AI agent.

```bash
uv run cli.py serve
```

---

## The Brain: MCP Tools

Once connected, your AI Agent gains access to these specific tools:

| Tool | The "Superpower" It Gives the Agent |
|------|-------------------------------------|
| `locate_ui_element` | "Find the exact Playwright selector for the 'Login' button in v2.14." |
| `check_capability` | "Does v1.9 support the 'Dark Mode' feature? (If no, skip test)." |
| `verify_backend` | "Get the exact API schema for the /users endpoint in v3.0." |
| `search_code` | "Find all occurrences of this error message in the v2.0 source." |
| `read_file` | "Read the exact contents of App.tsx at version v1.5." |
| `list_versions` | "What versions are available in the knowledge base?" |
| `refresh_knowledge` | "Fetch the latest tags and update the version matrix." |

---

## Performance Comparison

**Traditional Git Switching:**

```bash
# Slow. Mutates disk. Breaks other processes.
git checkout v2.16.0  # 5-30s
grep -r "data-testid" src/
```

**Product Knowledge Hub:**

```bash
# Instant. No side effects. Parallel-safe.
uv run cli.py search v2.16.0 "data-testid" --repo frontend  # <200ms
```

---

## Configuration Reference

The system is fully agnostic. It works for **Monorepos**, **Polyrepos**, **K8s Operators**, and standard **Web Apps**.

### Advanced `product.yaml` Example

```yaml
repositories:
  my-repo:
    url: "https://github.com/org/repo.git"
    version_paths: ["kustomization.yaml"]  # Auto-detect component versions
    version_pattern: "ref=\\s*([v0-9.]+)"

feature_heuristics:
  # Teach the agent how to verify feature existence
  dark_mode:
    repo: "frontend"
    pattern: "ThemeContext"
    description: "Dark mode theme support"

ui_search:
  default_repo: "frontend"
  search_paths: ["src/components", "src/pages"]
  selector_patterns: ['data-testid[="{].*']
```

---

## Architecture

The system sits between your AI Agent and your Git Repositories, acting as a high-speed translation layer.

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │
│   ┌──────────┐         ┌─────────────────┐                  │
│   │ AI Agent │◄───────►│  Knowledge Hub  │                  │
│   └──────────┘   MCP   └────────┬────────┘                  │
│                                 │                           │
│                    ┌────────────┴────────────┐              │
│                    │                         │              │
│              ┌─────▼─────┐           ┌───────▼───────┐      │
│              │    BOM    │           │   GitLens     │      │
│              │  Lookup   │           │  (git grep)   │      │
│              └─────┬─────┘           └───────┬───────┘      │
│                    │                         │              │
│              ┌─────▼─────────────────────────▼─────┐        │
│              │       Local Git Mirrors (repos/)    │        │
│              └─────────────────┬───────────────────┘        │
│                                │ fetch                      │
│                         ┌──────▼──────┐                     │
│                         │ GitHub/Lab  │                     │
│                         └─────────────┘                     │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

---

## Use Cases

- **Autonomous Test Generation** — Agents generate Playwright/Cypress scripts that pass on the first run.

- **Self-Healing CI Pipelines** — If a selector changes in a new version, the agent queries the Hub to find the new one automatically.

- **Documentation Assistants** — Chatbots can answer questions about legacy versions by "reading" the old code instantly.

- **Version Compatibility Checks** — Verify feature support before generating tests to avoid false failures.

---

## CLI Commands

| Command | Description |
|---------|-------------|
| `setup` | Clone repos and generate version matrix |
| `update` | Fetch latest from all repos |
| `versions` | List available versions |
| `search` | Quick code search |
| `read` | Read file at version |
| `serve` | Start MCP server |
| `status` | Show hub status |
| `config` | Show configuration |
| `validate` | Validate a product.yaml |

---

## Claude Desktop Integration

Add to `~/.config/claude/mcp.json`:

```json
{
  "mcpServers": {
    "product-knowledge": {
      "command": "uv",
      "args": ["run", "cli.py", "serve"],
      "cwd": "/path/to/product-knowledge-hub"
    }
  }
}
```

---

## Requirements

- Python 3.11+
- [uv](https://github.com/astral-sh/uv) package manager
- Git 2.25+
- Disk space for repository clones

---

## Testing

The project includes a comprehensive test suite with **157 tests** covering all modules.

```bash
# Install dev dependencies
uv sync --dev

# Run all tests
uv run python -m pytest tests/ -v

# Run with coverage
uv run python -m pytest tests/ --cov=src --cov-report=term-missing
```

For detailed testing documentation, CI integration, and test categories, see **[tests/TESTS.md](tests/TESTS.md)**.

---

## Contributing

We love contributions! Please see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache 2.0 — see [LICENSE](LICENSE).
