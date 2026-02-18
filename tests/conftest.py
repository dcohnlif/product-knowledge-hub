"""Pytest fixtures and configuration for Product Knowledge Hub tests.

This module provides shared fixtures for testing the Knowledge Hub components:
- BOM: Version mapping and component resolution
- Config: Configuration loading and parsing
- GitLens: Git operations for code search
- MCP Server: Protocol server and tools

The fixtures use temporary directories and mock data to ensure tests are
isolated and repeatable.
"""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Generator
from unittest.mock import MagicMock, patch

import pytest
import yaml


# ============================================================================
# Path Constants
# ============================================================================

PROJECT_ROOT = Path(__file__).parent.parent


# ============================================================================
# Sample Test Data
# ============================================================================

# Version matrix aligns with mock_git_repo tags (v1.0.0 and v1.1.0)
# Product versions map to the component tags available in mock repos
SAMPLE_VERSION_MATRIX = {
    "v1.0.0": {
        "my-frontend": "v1.0.0",
        "my-backend": "v1.0.0",
    },
    "v1.1.0": {
        "my-frontend": "v1.1.0",
        "my-backend": "v1.1.0",
    },
    "v2.0.0": {
        "my-frontend": "v1.0.0",
        "my-backend": "v1.0.0",
    },
    "v2.1.0": {
        "my-frontend": "v1.1.0",
        "my-backend": "v1.1.0",
    },
}

SAMPLE_CONFIG = {
    "name": "TestProduct",
    "description": "Test product for unit tests",
    "repositories": {
        "my-frontend": {
            "url": "https://github.com/example/frontend.git",
            "description": "Frontend UI",
            "is_primary_operator": False,
            "aliases": ["frontend", "ui"],
        },
        "my-backend": {
            "url": "https://github.com/example/backend.git",
            "description": "Backend API",
            "is_primary_operator": True,
            "aliases": ["backend", "api"],
        },
    },
    "version_config": {
        "tag_prefixes": ["v*"],
        "components": {
            "frontend": "my-frontend",
            "backend": "my-backend",
        },
    },
    "feature_heuristics": {
        "dark_mode": {
            "repo": "my-frontend",
            "pattern": "ThemeProvider",
            "description": "Dark mode support",
        },
        "api_v2": {
            "repo": "my-backend",
            "pattern": "api/v2",
            "description": "API v2 endpoints",
        },
    },
    "ui_search": {
        "default_repo": "my-frontend",
        "search_paths": ["src/components", "src/pages"],
        "selector_patterns": ['data-testid[="{].*', 'aria-label[="{].*'],
    },
    "backend_search": {
        "route_patterns": {
            "typescript": r"(app|router)\.(get|post|put|delete)",
        },
        "type_patterns": {
            "typescript": r"(interface|type)\s+\w+",
        },
        "search_paths": {
            "my-backend": {
                "routes": "src/api",
                "types": "src/types",
            },
        },
    },
}

# Sample code content for mock git operations
SAMPLE_FILE_CONTENT = {
    "src/App.tsx": '''import React from 'react';
import { ThemeProvider } from './theme';

export function App() {
  return (
    <ThemeProvider>
      <div data-testid="app-container">
        <button data-testid="submit-button" aria-label="Submit form">
          Submit
        </button>
      </div>
    </ThemeProvider>
  );
}
''',
    "src/api/routes.ts": '''import express from 'express';
const router = express.Router();

router.get('/api/v2/users', getUsers);
router.post('/api/v2/users', createUser);

export default router;
''',
    "src/types/user.ts": '''export interface User {
  id: string;
  name: string;
  email: string;
}

export type UserRole = 'admin' | 'user' | 'guest';
''',
}


# ============================================================================
# Temporary Directory Fixtures
# ============================================================================

@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def temp_config_file(temp_dir: Path) -> Path:
    """Create a temporary product.yaml configuration file."""
    config_path = temp_dir / "product.yaml"
    with open(config_path, "w") as f:
        yaml.dump(SAMPLE_CONFIG, f)
    return config_path


@pytest.fixture
def temp_matrix_file(temp_dir: Path) -> Path:
    """Create a temporary version_matrix.json file."""
    matrix_path = temp_dir / "version_matrix.json"
    with open(matrix_path, "w") as f:
        json.dump(SAMPLE_VERSION_MATRIX, f)
    return matrix_path


# ============================================================================
# Mock Git Repository Fixtures
# ============================================================================

@pytest.fixture
def mock_git_repo(temp_dir: Path) -> Path:
    """Create a minimal mock git repository for testing GitLens.

    This creates an actual git repository with some test files and tags,
    allowing us to test real git operations.
    """
    repo_path = temp_dir / "test-repo"
    repo_path.mkdir()

    # Initialize git repo
    subprocess.run(
        ["git", "init"],
        cwd=repo_path,
        capture_output=True,
        check=True,
    )

    # Configure git user for commits
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=repo_path,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=repo_path,
        capture_output=True,
    )

    # Create source files
    src_dir = repo_path / "src"
    src_dir.mkdir()

    for file_path, content in SAMPLE_FILE_CONTENT.items():
        full_path = repo_path / file_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_text(content)

    # Initial commit
    subprocess.run(
        ["git", "add", "."],
        cwd=repo_path,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "Initial commit"],
        cwd=repo_path,
        capture_output=True,
    )

    # Create v1.0.0 tag
    subprocess.run(
        ["git", "tag", "v1.0.0"],
        cwd=repo_path,
        capture_output=True,
    )

    # Make a modification and create v1.1.0
    app_file = repo_path / "src" / "App.tsx"
    content = app_file.read_text()
    content = content.replace("Submit form", "Submit form v2")
    app_file.write_text(content)

    subprocess.run(
        ["git", "add", "."],
        cwd=repo_path,
        capture_output=True,
    )
    subprocess.run(
        ["git", "commit", "-m", "Update to v1.1.0"],
        cwd=repo_path,
        capture_output=True,
    )
    subprocess.run(
        ["git", "tag", "v1.1.0"],
        cwd=repo_path,
        capture_output=True,
    )

    return repo_path


@pytest.fixture
def mock_repos_dir(temp_dir: Path, mock_git_repo: Path) -> Path:
    """Create a repos directory structure similar to production."""
    repos_dir = temp_dir / "repos"
    repos_dir.mkdir()

    # Link or copy the mock repo as different component names
    import shutil

    frontend_dir = repos_dir / "my-frontend"
    shutil.copytree(mock_git_repo, frontend_dir)

    backend_dir = repos_dir / "my-backend"
    shutil.copytree(mock_git_repo, backend_dir)

    return repos_dir


# ============================================================================
# BOM Fixtures
# ============================================================================

@pytest.fixture
def bom_instance(temp_matrix_file: Path, temp_config_file: Path):
    """Create a BOM instance with test data.

    This fixture patches the config loading to use the test config file.
    """
    # Reset the global config state before loading
    import src.config as config_module
    config_module._config = None
    config_module._config_path = None

    # Set environment variable for config path
    original_env = os.environ.get("PRODUCT_CONFIG_PATH")
    os.environ["PRODUCT_CONFIG_PATH"] = str(temp_config_file)

    try:
        from src.bom import BOM
        bom = BOM(matrix_path=temp_matrix_file)
        yield bom
    finally:
        # Restore environment
        if original_env:
            os.environ["PRODUCT_CONFIG_PATH"] = original_env
        elif "PRODUCT_CONFIG_PATH" in os.environ:
            del os.environ["PRODUCT_CONFIG_PATH"]

        # Reset config state
        config_module._config = None
        config_module._config_path = None


@pytest.fixture
def empty_bom(temp_dir: Path):
    """Create a BOM instance with no matrix file (empty state)."""
    from src.bom import BOM
    non_existent_path = temp_dir / "nonexistent_matrix.json"
    return BOM(matrix_path=non_existent_path)


# ============================================================================
# Config Fixtures
# ============================================================================

@pytest.fixture
def config_instance(temp_config_file: Path):
    """Load configuration from test config file."""
    import src.config as config_module

    # Reset global state
    config_module._config = None
    config_module._config_path = None

    try:
        config = config_module.load_config(temp_config_file)
        yield config
    finally:
        config_module._config = None
        config_module._config_path = None


@pytest.fixture
def reset_config_state():
    """Reset the global config state before and after test."""
    import src.config as config_module

    config_module._config = None
    config_module._config_path = None

    yield

    config_module._config = None
    config_module._config_path = None


# ============================================================================
# GitLens Fixtures
# ============================================================================

@pytest.fixture
def git_lens_instance(mock_git_repo: Path):
    """Create a GitLens instance with a mock repository."""
    from src.git_lens import GitLens
    return GitLens(mock_git_repo)


# ============================================================================
# MCP Server Fixtures
# ============================================================================

@pytest.fixture
def mock_mcp_server(
    temp_matrix_file: Path,
    temp_config_file: Path,
    mock_repos_dir: Path,
):
    """Set up environment for MCP server testing.

    This fixture patches the necessary paths and configurations
    to allow testing the MCP server handlers in isolation.
    """
    import src.config as config_module
    import src.mcp_server as mcp_module

    # Reset config state
    config_module._config = None
    config_module._config_path = None

    # Set config path
    original_env = os.environ.get("PRODUCT_CONFIG_PATH")
    os.environ["PRODUCT_CONFIG_PATH"] = str(temp_config_file)

    # Patch MCP server paths
    original_repos_dir = mcp_module.REPOS_DIR
    mcp_module.REPOS_DIR = mock_repos_dir

    # Reinitialize BOM with test matrix (lazy init pattern)
    from src.bom import BOM
    original_bom = mcp_module._bom
    mcp_module._bom = BOM(matrix_path=temp_matrix_file)

    # Clear lens cache
    mcp_module._lenses = {}

    try:
        yield mcp_module
    finally:
        # Restore original state
        mcp_module.REPOS_DIR = original_repos_dir
        mcp_module._bom = original_bom
        mcp_module._lenses = {}

        if original_env:
            os.environ["PRODUCT_CONFIG_PATH"] = original_env
        elif "PRODUCT_CONFIG_PATH" in os.environ:
            del os.environ["PRODUCT_CONFIG_PATH"]

        config_module._config = None
        config_module._config_path = None


# ============================================================================
# Async Test Support
# ============================================================================

@pytest.fixture
def event_loop():
    """Create event loop for async tests."""
    import asyncio
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()
