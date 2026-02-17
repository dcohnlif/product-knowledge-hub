# Product Knowledge Hub - System Architecture

**Status:** Approved
**Version:** 2.0 (Generic)

## 1. Overview

The Product Knowledge Hub is a generic infrastructure tool that provides AI agents with "X-Ray Vision" into any product's source code. It functions as a read-only interface to the product's source code, enabling agents to retrieve version-specific UI selectors, API schemas, and logic without the overhead of managing local software builds.

The hub is fully configurable via `product.yaml`, allowing it to work with any product that has versioned git repositories.

## 2. The Core Problem

Generating reliable tests for enterprise software faces the "Version-Context Gap":

| Challenge | Description |
|-----------|-------------|
| **Evolution** | Product v2.x and v3.x differ significantly in implementation |
| **Latency** | Switching context between versions traditionally requires checking out git branches (disk I/O heavy, slow) |
| **Fragmentation** | Product versions ("Product 2.16") do not match component versions ("Dashboard v1.20") |

## 3. Solution: Zero-Checkout Architecture

We utilize a **Git-Native / Zero-Checkout** approach. Instead of maintaining physical copies of files for every version, we use low-level git commands to read directly from the compressed git history.

### Architectural Diagram

```
+-------------------------------------------------------------------------+
|                         Product Knowledge Hub                            |
+-------------------------------------------------------------------------+
|                                                                          |
|   +------------------+                                                   |
|   |  AI Agent / User |                                                   |
|   +--------+---------+                                                   |
|            | MCP Protocol                                                |
|            v                                                             |
|   +------------------+                                                   |
|   |  MCP Server API  |                                                   |
|   +--------+---------+                                                   |
|            |                                                             |
|            v                                                             |
|   +------------------+     +-------------------------------------+      |
|   |   Tool Router    |---->|           Core Logic                |      |
|   +------------------+     |  +-------------+  +--------------+  |      |
|                            |  |  GitLens    |  | BOM Manager  |  |      |
|                            |  |  Engine     |  |              |  |      |
|                            |  +------+------+  +------+-------+  |      |
|                            +---------+---------------+------------+      |
|                                      |               |                  |
|   +-----------+                      v               v                  |
|   |  Config   |        +--------------------------------------------+   |
|   |  Loader   |------->|                   Data Layer               |   |
|   | (product  |        |  +--------------------+  +-----------------+|  |
|   |   .yaml)  |        |  | Local Git Mirrors  |  | version_matrix  ||  |
|   +-----------+        |  | (repos/)           |  | .json (BOM)     ||  |
|                        |  +---------+----------+  +-----------------+|  |
|                        +------------+--------------------------------+   |
|                                     | git fetch                          |
|                                     v                                    |
|                        +------------------+                              |
|                        | GitHub / GitLab  |                              |
|                        | (Upstream)       |                              |
|                        +------------------+                              |
|                                                                          |
+-------------------------------------------------------------------------+
```

### Key Technical Innovations

| Innovation | Description |
|------------|-------------|
| **Virtual File System** | We treat the `.git` folder as a database. We query it using `git grep <tag>` and `git show <tag>:<path>`. |
| **Zero Latency Context Switch** | Switching context from v2.x to v3.x takes **0 milliseconds**. |
| **Bill of Materials (BOM) Resolution** | A dedicated mapping layer translates marketing versions to technical release tags. |
| **Configuration-Driven** | Product-specific details (repos, features, patterns) are defined in `product.yaml`. |

## 4. Component Design

### 4.1. Configuration Layer

The system is configured via `product.yaml`, which defines:

| Section | Purpose |
|---------|---------|
| `repositories` | Git repositories to clone and search |
| `version_config` | How to extract and map version tags |
| `feature_heuristics` | Patterns to detect feature support |
| `ui_search` | Configuration for UI element searches |
| `backend_search` | Configuration for API/type searches |

### 4.2. The Data Layer (Repositories)

The system maintains local clones of the relevant upstream repositories.

**Storage Strategy:** Repositories are cloned as standard clones (with working directory) or mirror clones (bare, smaller footprint).

**Synchronization:** A background `git fetch --tags` operation ensures the Hub always knows about the latest releases.

**Configurable Repositories:** Repositories are defined in `product.yaml`:

```yaml
repositories:
  my-frontend:
    url: "https://github.com/myorg/frontend.git"
    description: "Frontend UI"
    is_primary_operator: false
    aliases: ["frontend", "ui"]
```

### 4.3. The Logic Layer (Python)

| Component | Responsibility |
|-----------|----------------|
| **Config Loader** | Loads `product.yaml`. Provides repository lists, feature heuristics, and search patterns. |
| **BOM Manager** | Loads `version_matrix.json`. Resolves "latest" or specific version aliases. Caches lookups for performance. |
| **BOM Generator** | Extracts component versions from operator tags using **candidate path search** (handles file moves across versions). |
| **GitLens** | Wrapper around subprocess. Enforces read-only safety (preventing command injection) and parses raw git output into structured JSON. |

### 4.4. The Interface Layer (MCP)

The system exposes the following tools to the AI Agent:

| Tool Name | Arguments | Returns | Purpose |
|-----------|-----------|---------|---------|
| `list_versions` | - | `VersionList` | Lists all available product versions in the BOM |
| `locate_ui_element` | `label: str`<br>`version: str`<br>`component: str` | `SelectorJSON` | Finds the stable `data-testid`, `id`, or `aria-label` for a UI element in source code |
| `verify_backend` | `feature: str`<br>`version: str` | `SchemaJSON` | Retrieves the struct or API route definition for a backend feature |
| `search_code` | `pattern: str`<br>`version: str`<br>`repo: str`<br>`path: str` | `MatchList` | Regex search across repository at specific version |
| `read_file` | `file_path: str`<br>`version: str`<br>`repo: str`<br>`start_line: int`<br>`end_line: int` | `FileContent` | Reads file content at specific version, optionally line range |
| `cross_reference` | `concept: str`<br>`version: str` | `ContextJSON` | Searches both docs and code to explain how a feature is implemented |
| `refresh_knowledge` | - | `StatusJSON` | Triggers `git fetch` and BOM regeneration for hot refresh in containerized deployments |
| `check_capability` | `feature_name: str`<br>`version: str` | `CapabilityJSON` | Verifies if a feature is supported in target version by checking for code artifacts |

## 5. Deployment Topologies

The architecture supports two distinct deployment modes depending on the agent's environment.

### Mode A: Local Sidecar (Development)

```
+-----------------------------------------+
|           Developer Machine              |
|  +-------------+    +----------------+  |
|  |  AI Agent   |<-->|  MCP Server    |  |
|  |  (VS Code)  |    |  (subprocess)  |  |
|  +-------------+    +-------+--------+  |
|                             |           |
|                     +-------v--------+  |
|                     |  repos/        |  |
|                     |  (local disk)  |  |
|                     +----------------+  |
+-----------------------------------------+
```

| Aspect | Details |
|--------|---------|
| **Context** | Agent running in VS Code, Cursor, or local Python script |
| **Mechanism** | Agent spawns the Hub as a subprocess. Communication via stdio |
| **Pros** | Zero network latency, no authentication required, easy debugging |
| **Cons** | Each developer needs local repo clones |

### Mode B: Containerized Service (CI/CD)

```
+---------------------------------------------------------+
|                    CI/CD Pipeline                        |
|  +-------------+         +-------------------------+    |
|  |  AI Agent   |<------->|  Knowledge Hub          |    |
|  |  (Tekton)   |  HTTP   |  (Docker Sidecar)       |    |
|  +-------------+         +-----------+-------------+    |
|                                      |                   |
|                          +-----------v-------------+    |
|                          |  Persistent Volume      |    |
|                          |  (shared repo cache)    |    |
|                          +-------------------------+    |
+---------------------------------------------------------+
```

| Aspect | Details |
|--------|---------|
| **Context** | Agent running in Jenkins, Tekton, or GitHub Actions |
| **Mechanism** | Hub runs as Docker container sidecar. Communication via HTTP/SSE |
| **Pros** | Shared cache (one repo clone serves multiple agents), separation of concerns |
| **Cons** | Requires container orchestration, network overhead |

## 6. Directory Structure

```
product-knowledge-hub/
├── product.yaml                 # Product configuration (YOUR PRODUCT)
├── config/
│   └── version_matrix.json      # Generated BOM mapping
├── repos/                       # Persistent storage for git data
│   └── [your-repos]/            # Cloned via setup script
├── src/
│   ├── __init__.py
│   ├── config.py                # Configuration loader
│   ├── mcp_server.py            # MCP Server Entrypoint
│   ├── git_lens.py              # Core Logic (grep/show wrappers)
│   └── bom.py                   # BOM Manager (matrix parser)
├── scripts/
│   ├── generate_matrix.py       # Script to crawl upstream tags
│   └── setup_repos.py           # Script to clone/fetch repos
├── docs/
│   ├── ARCHITECTURE.md          # This document
│   └── IMPLEMENTATION_PLAN.md   # Step-by-step implementation
├── cli.py                       # Management CLI
├── Dockerfile                   # For Mode B deployment
└── pyproject.toml
```

## 7. Success Criteria & Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Accuracy** | `locate_ui_element` returns correct selector >95% of the time | Manual validation against 20 sample queries |
| **Performance** | Search query completes in <200ms | Benchmark `git grep` on largest repo |
| **Freshness** | Support new release within 5 minutes of upstream tag | Time from `git fetch` to matrix regeneration |
| **Zero-Checkout** | No working directory mutations during queries | `git status` clean before and after operations |

## 8. Security Considerations

| Concern | Mitigation |
|---------|------------|
| **Command Injection** | GitLens validates all inputs before passing to subprocess |
| **Read-Only Access** | Only `git grep`, `git show`, `git ls-tree` commands used - no write operations |
| **Credential Isolation** | Repos cloned via HTTPS (no SSH keys in container) |
| **Rate Limiting** | BOM Manager caches version lookups to avoid repeated parsing |

## 9. Future Enhancements

1. **Semantic Search** - Integrate embeddings for natural language queries ("find the button that creates a project")
2. **Change Detection** - Diff selectors between versions to flag breaking changes
3. **Test Generation Hints** - Suggest wait conditions based on component loading patterns
4. **Pre-built Configurations** - Library of product.yaml templates for common products
