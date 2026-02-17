# Testing Guide

This document describes the test suite for Product Knowledge Hub, including how to run tests locally and in CI environments.

## Quick Start

```bash
# Install dependencies (including dev dependencies)
uv sync --dev

# Run all tests
uv run python -m pytest tests/ -v

# Run with coverage
uv run python -m pytest tests/ --cov=src --cov-report=term-missing
```

## Test Structure

```
tests/
├── __init__.py          # Package marker
├── conftest.py          # Shared fixtures and test data
├── test_bom.py          # Bill of Materials tests (37 tests)
├── test_config.py       # Configuration module tests (35 tests)
├── test_git_lens.py     # GitLens class tests (38 tests)
├── test_mcp_server.py   # MCP server handler tests (47 tests)
└── TESTS.md             # This file
```

**Total: 157 tests**

## Running Tests

### All Tests

```bash
uv run python -m pytest tests/ -v
```

### Specific Test File

```bash
uv run python -m pytest tests/test_bom.py -v
```

### Specific Test Class

```bash
uv run python -m pytest tests/test_bom.py::TestVersionNormalization -v
```

### Specific Test

```bash
uv run python -m pytest tests/test_bom.py::TestVersionNormalization::test_latest_alias -v
```

### With Coverage Report

```bash
# Terminal report
uv run python -m pytest tests/ --cov=src --cov-report=term-missing

# HTML report (generates htmlcov/ directory)
uv run python -m pytest tests/ --cov=src --cov-report=html

# XML report (for CI integration)
uv run python -m pytest tests/ --cov=src --cov-report=xml
```

### Parallel Execution

```bash
# Install pytest-xdist first
uv pip install pytest-xdist

# Run tests in parallel
uv run python -m pytest tests/ -n auto
```

## Test Categories

### BOM Tests (`test_bom.py`)

Tests for the Bill of Materials (version mapping) module:

| Category | Tests | Description |
|----------|-------|-------------|
| `TestBOMLoading` | 4 | Loading and initialization of version matrix |
| `TestVersionNormalization` | 6 | Version string normalization (`"2.16"` → `"v2.16.0"`) |
| `TestVersionInfo` | 3 | VersionInfo dataclass behavior |
| `TestComponentTagResolution` | 7 | Resolving git tags for components |
| `TestVersionListing` | 5 | Listing and sorting versions |
| `TestVersionSorting` | 3 | Sort key generation for versions |
| `TestCaching` | 2 | LRU cache behavior |
| `TestAliasHandling` | 3 | Component alias resolution |
| `TestEdgeCases` | 4 | Edge cases and error handling |

### Config Tests (`test_config.py`)

Tests for configuration loading and parsing:

| Category | Tests | Description |
|----------|-------|-------------|
| `TestConfigLoading` | 7 | Loading from files and environment |
| `TestRepositoryParsing` | 3 | Repository configuration parsing |
| `TestRepositoryDataclass` | 2 | Repository dataclass behavior |
| `TestProductConfig` | 6 | ProductConfig methods |
| `TestFeatureHeuristics` | 3 | Feature heuristic parsing |
| `TestUISearchConfig` | 2 | UI search configuration |
| `TestBackendSearchConfig` | 2 | Backend search configuration |
| `TestVersionConfig` | 2 | Version extraction configuration |
| `TestConfigParsing` | 3 | Full configuration parsing |
| `TestConfigEdgeCases` | 3 | Edge cases (empty repos, no primary) |
| `TestDataclasses` | 2 | Dataclass behavior |

### GitLens Tests (`test_git_lens.py`)

Tests for zero-checkout git operations:

| Category | Tests | Description |
|----------|-------|-------------|
| `TestGitLensInitialization` | 4 | Repository initialization |
| `TestSearchMatch` | 1 | SearchMatch dataclass |
| `TestSearchOperations` | 9 | Code search with `git grep` |
| `TestFileReading` | 5 | File reading with `git show` |
| `TestFileListing` | 3 | File listing with `git ls-tree` |
| `TestFileExistence` | 2 | File existence checks |
| `TestTagOperations` | 2 | Tag listing |
| `TestInputValidation` | 6 | **Security: Command injection prevention** |
| `TestAllowedCommands` | 3 | Command allowlist enforcement |
| `TestSelectorAnalysis` | 4 | Static vs dynamic selector detection |
| `TestErrorHandling` | 3 | Timeouts and error handling |
| `TestIntegration` | 3 | Multi-operation workflows |

### MCP Server Tests (`test_mcp_server.py`)

Tests for MCP protocol server and tool handlers:

| Category | Tests | Description |
|----------|-------|-------------|
| `TestServerHelpers` | 7 | Helper functions (get_lens, available_repos) |
| `TestListTools` | 3 | Tool listing endpoint |
| `TestCallTool` | 2 | Tool dispatcher |
| `TestListVersionsHandler` | 3 | `list_versions` tool |
| `TestSearchCodeHandler` | 4 | `search_code` tool |
| `TestReadFileHandler` | 4 | `read_file` tool |
| `TestLocateUIElementHandler` | 3 | `locate_ui_element` tool |
| `TestVerifyBackendHandler` | 1 | `verify_backend` tool |
| `TestCrossReferenceHandler` | 1 | `cross_reference` tool |
| `TestCheckCapabilityHandler` | 3 | `check_capability` tool |
| `TestRefreshKnowledgeHandler` | 2 | `refresh_knowledge` tool |
| `TestToolIntegration` | 2 | Multi-tool workflows |
| `TestErrorRecovery` | 2 | Error handling |
| `TestJSONOutput` | 3 | JSON output validation |

## Test Fixtures

The test suite uses pytest fixtures defined in `conftest.py`:

### Directory Fixtures

- `temp_dir` - Temporary directory for test files
- `temp_config_file` - Temporary `product.yaml` file
- `temp_matrix_file` - Temporary `version_matrix.json` file

### Git Repository Fixtures

- `mock_git_repo` - Creates a real git repository with:
  - Sample source files (App.tsx, routes.ts, user.ts)
  - Two tags: `v1.0.0` and `v1.1.0`
  - Different content between versions for testing
- `mock_repos_dir` - Creates `repos/` directory structure

### Component Fixtures

- `bom_instance` - BOM with test data
- `empty_bom` - BOM without matrix file
- `config_instance` - Loaded ProductConfig
- `git_lens_instance` - GitLens for mock repository
- `mock_mcp_server` - Configured MCP server module

## CI Integration

### GitHub Actions

The test suite is CI-ready. Add this workflow to `.github/workflows/test.yml`:

```yaml
name: Tests

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.11", "3.12", "3.13"]

    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v4
        with:
          version: "latest"

      - name: Set up Python ${{ matrix.python-version }}
        run: uv python install ${{ matrix.python-version }}

      - name: Install dependencies
        run: uv sync --dev

      - name: Run tests
        run: uv run python -m pytest tests/ -v --tb=short

      - name: Run tests with coverage
        run: |
          uv pip install pytest-cov
          uv run python -m pytest tests/ --cov=src --cov-report=xml

      - name: Upload coverage to Codecov
        uses: codecov/codecov-action@v4
        with:
          file: ./coverage.xml
          fail_ci_if_error: false
```

### GitLab CI

```yaml
test:
  image: python:3.11
  before_script:
    - pip install uv
    - uv sync --dev
  script:
    - uv run python -m pytest tests/ -v --tb=short
  coverage: '/TOTAL.*\s+(\d+%)/'
```

### Pre-commit Hook

Add to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: local
    hooks:
      - id: pytest
        name: pytest
        entry: uv run python -m pytest tests/ -v --tb=short
        language: system
        pass_filenames: false
        always_run: true
```

## Security Testing

The test suite includes security tests for command injection prevention in `test_git_lens.py`:

```python
# Tests that validate input sanitization
test_validate_semicolon_injection   # Blocks: v1.0.0; rm -rf /
test_validate_pipe_injection        # Blocks: v1.0.0 | cat /etc/passwd
test_validate_backtick_injection    # Blocks: `whoami`
test_validate_dollar_injection      # Blocks: $(whoami)
test_validate_newline_injection     # Blocks: v1.0.0\nrm -rf /
```

These tests ensure GitLens only executes safe, read-only git commands.

## Writing New Tests

### Test Template

```python
import pytest
from pathlib import Path

class TestMyFeature:
    """Tests for my feature."""

    def test_basic_functionality(self, bom_instance):
        """Should do something specific."""
        result = bom_instance.some_method()
        assert result == expected_value

    def test_error_handling(self, bom_instance):
        """Should handle errors gracefully."""
        with pytest.raises(ExpectedError):
            bom_instance.method_that_fails()
```

### Async Test Template

```python
import pytest

@pytest.mark.asyncio
class TestAsyncFeature:
    """Tests for async feature."""

    async def test_async_operation(self, mock_mcp_server):
        """Should handle async operation."""
        result = await mock_mcp_server.handle_something({})
        assert "expected" in result[0].text
```

## Troubleshooting

### Tests Fail with "Module not found"

Ensure you've installed the package in development mode:

```bash
uv sync --dev
```

### Git-related Tests Fail

The mock git repository requires git to be installed and configured:

```bash
git config --global user.email "test@example.com"
git config --global user.name "Test User"
```

### Async Tests Hang

Ensure `pytest-asyncio` is installed:

```bash
uv pip install pytest-asyncio
```

### Coverage Not Working

Install `pytest-cov`:

```bash
uv pip install pytest-cov
```

## Performance

The full test suite runs in approximately **3-4 seconds** on modern hardware:

```
============================= 157 passed in 3.46s ==============================
```

Tests are designed to be fast by:
- Using temporary directories instead of real filesystem
- Creating minimal mock git repositories
- Mocking external dependencies where appropriate
