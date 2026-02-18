"""Tests for the MCP Server module.

The MCP server exposes code intelligence tools to AI agents:
- list_versions: List available product versions
- search_code: Search repository at specific version
- read_file: Read file at specific version
- locate_ui_element: Find UI selectors
- verify_backend: Find API routes and types
- cross_reference: Link docs to implementation
- refresh_knowledge: Hot reload for containerized deployments
- check_capability: Verify feature support

Test categories:
1. Server initialization
2. Tool listing
3. Tool handlers (each tool)
4. Error handling
5. Integration tests
"""

import json
import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock, AsyncMock


class TestServerHelpers:
    """Tests for server helper functions."""

    def test_available_repos(self, mock_mcp_server):
        """Should list available repositories."""
        repos = mock_mcp_server.available_repos()

        assert isinstance(repos, list)
        assert "my-frontend" in repos
        assert "my-backend" in repos

    def test_available_repos_empty(self, temp_dir: Path):
        """Should return empty list when no repos exist."""
        import src.mcp_server as mcp

        original = mcp.REPOS_DIR
        mcp.REPOS_DIR = temp_dir / "nonexistent"

        try:
            repos = mcp.available_repos()
            assert repos == []
        finally:
            mcp.REPOS_DIR = original

    def test_get_lens_creates_instance(self, mock_mcp_server):
        """Should create GitLens instance for valid repo."""
        lens = mock_mcp_server.get_lens("my-frontend")

        assert lens is not None
        assert lens.repo_path.name == "my-frontend"

    def test_get_lens_caches_instance(self, mock_mcp_server):
        """Should cache GitLens instances."""
        lens1 = mock_mcp_server.get_lens("my-frontend")
        lens2 = mock_mcp_server.get_lens("my-frontend")

        assert lens1 is lens2

    def test_get_lens_invalid_repo(self, mock_mcp_server):
        """Should raise ValueError for invalid repo."""
        with pytest.raises(ValueError) as exc_info:
            mock_mcp_server.get_lens("nonexistent-repo")

        assert "not found" in str(exc_info.value)

    def test_get_feature_heuristics(self, mock_mcp_server):
        """Should get feature heuristics from config."""
        heuristics = mock_mcp_server._get_feature_heuristics()

        assert "dark_mode" in heuristics
        assert heuristics["dark_mode"]["repo"] == "my-frontend"

    def test_get_product_name(self, mock_mcp_server):
        """Should get product name from config."""
        # get_product_name is now imported from src.utils
        from src.utils import get_product_name
        name = get_product_name()

        assert name == "TestProduct"


@pytest.mark.asyncio
class TestListTools:
    """Tests for the list_tools endpoint."""

    async def test_list_tools_returns_all(self, mock_mcp_server):
        """Should return all available tools."""
        tools = await mock_mcp_server.list_tools()

        tool_names = [t.name for t in tools]
        assert "list_versions" in tool_names
        assert "search_code" in tool_names
        assert "read_file" in tool_names
        assert "locate_ui_element" in tool_names
        assert "verify_backend" in tool_names
        assert "cross_reference" in tool_names
        assert "refresh_knowledge" in tool_names
        assert "check_capability" in tool_names

    async def test_list_tools_has_descriptions(self, mock_mcp_server):
        """Each tool should have a description."""
        tools = await mock_mcp_server.list_tools()

        for tool in tools:
            assert tool.description
            assert len(tool.description) > 0

    async def test_list_tools_has_input_schema(self, mock_mcp_server):
        """Each tool should have an input schema."""
        tools = await mock_mcp_server.list_tools()

        for tool in tools:
            assert tool.inputSchema is not None
            assert "type" in tool.inputSchema


@pytest.mark.asyncio
class TestCallTool:
    """Tests for the call_tool dispatcher."""

    async def test_call_unknown_tool(self, mock_mcp_server):
        """Should handle unknown tool gracefully."""
        result = await mock_mcp_server.call_tool("unknown_tool", {})

        assert len(result) == 1
        assert "Unknown tool" in result[0].text

    async def test_call_tool_handles_exception(self, mock_mcp_server, monkeypatch):
        """Should catch and report exceptions."""
        async def raise_error(*args):
            raise RuntimeError("Test error")

        monkeypatch.setattr(
            mock_mcp_server,
            "handle_list_versions",
            raise_error,
        )

        result = await mock_mcp_server.call_tool("list_versions", {})

        # Error message may be "Error: ..." or "Internal error: ..."
        assert "error" in result[0].text.lower()


@pytest.mark.asyncio
class TestListVersionsHandler:
    """Tests for the list_versions tool handler."""

    async def test_list_versions_success(self, mock_mcp_server):
        """Should list all versions."""
        result = await mock_mcp_server.handle_list_versions()

        assert len(result) == 1
        data = json.loads(result[0].text)

        assert "versions" in data
        assert "total_versions" in data
        assert data["total_versions"] == 4
        assert "v1.0.0" in data["versions"]
        assert "v2.1.0" in data["versions"]

    async def test_list_versions_includes_latest(self, mock_mcp_server):
        """Should include latest version info."""
        result = await mock_mcp_server.handle_list_versions()
        data = json.loads(result[0].text)

        assert data["latest"] == "v2.1.0"

    async def test_list_versions_includes_product(self, mock_mcp_server):
        """Should include product name."""
        result = await mock_mcp_server.handle_list_versions()
        data = json.loads(result[0].text)

        assert data["product"] == "TestProduct"


@pytest.mark.asyncio
class TestSearchCodeHandler:
    """Tests for the search_code tool handler."""

    async def test_search_code_success(self, mock_mcp_server):
        """Should search code and return matches."""
        args = {
            "pattern": "data-testid",
            "version": "v1.0.0",
            "repo": "my-frontend",
        }

        result = await mock_mcp_server.handle_search_code(args)
        data = json.loads(result[0].text)

        assert "matches" in data
        assert data["total_matches"] > 0

    async def test_search_code_with_path(self, mock_mcp_server):
        """Should filter by path."""
        args = {
            "pattern": "data-testid",
            "version": "v1.0.0",
            "repo": "my-frontend",
            "path": "src/",
        }

        result = await mock_mcp_server.handle_search_code(args)
        data = json.loads(result[0].text)

        assert data["path"] == "src/"

    async def test_search_code_invalid_version(self, mock_mcp_server):
        """Should handle invalid version gracefully."""
        args = {
            "pattern": "test",
            "version": "v99.99.99",
            "repo": "my-frontend",
        }

        result = await mock_mcp_server.handle_search_code(args)

        assert "Unknown version" in result[0].text

    async def test_search_code_invalid_repo(self, mock_mcp_server):
        """Should handle invalid repo gracefully."""
        args = {
            "pattern": "test",
            "version": "v1.0.0",
            "repo": "nonexistent-repo",
        }

        result = await mock_mcp_server.handle_search_code(args)

        # Should indicate repo issue
        assert "Unknown version" in result[0].text or "not found" in result[0].text


@pytest.mark.asyncio
class TestReadFileHandler:
    """Tests for the read_file tool handler."""

    async def test_read_file_success(self, mock_mcp_server):
        """Should read file content."""
        args = {
            "file_path": "src/App.tsx",
            "version": "v1.0.0",
            "repo": "my-frontend",
        }

        result = await mock_mcp_server.handle_read_file(args)

        assert "ThemeProvider" in result[0].text

    async def test_read_file_with_line_range(self, mock_mcp_server):
        """Should read specific lines."""
        args = {
            "file_path": "src/App.tsx",
            "version": "v1.0.0",
            "repo": "my-frontend",
            "start_line": 1,
            "end_line": 3,
        }

        result = await mock_mcp_server.handle_read_file(args)
        lines = result[0].text.split("\n")

        assert len(lines) <= 3

    async def test_read_file_invalid_version(self, mock_mcp_server):
        """Should handle invalid version."""
        args = {
            "file_path": "src/App.tsx",
            "version": "v99.99.99",
            "repo": "my-frontend",
        }

        result = await mock_mcp_server.handle_read_file(args)

        assert "Unknown version" in result[0].text

    async def test_read_file_nonexistent(self, mock_mcp_server):
        """Should handle nonexistent file."""
        args = {
            "file_path": "nonexistent.txt",
            "version": "v1.0.0",
            "repo": "my-frontend",
        }

        result = await mock_mcp_server.handle_read_file(args)

        assert "Error" in result[0].text


@pytest.mark.asyncio
class TestLocateUIElementHandler:
    """Tests for the locate_ui_element tool handler."""

    async def test_locate_ui_element_success(self, mock_mcp_server):
        """Should find UI selectors."""
        args = {
            "label": "submit button",
            "version": "v1.0.0",
        }

        result = await mock_mcp_server.handle_locate_ui_element(args)
        data = json.loads(result[0].text)

        assert "selectors_found" in data
        assert "matches" in data

    async def test_locate_ui_element_with_component(self, mock_mcp_server):
        """Should narrow search by component."""
        args = {
            "label": "submit button",
            "version": "v1.0.0",
            "component": "forms",
        }

        result = await mock_mcp_server.handle_locate_ui_element(args)
        data = json.loads(result[0].text)

        assert data["component"] == "forms"

    async def test_locate_ui_element_invalid_version(self, mock_mcp_server):
        """Should handle invalid version."""
        args = {
            "label": "test",
            "version": "v99.99.99",
        }

        result = await mock_mcp_server.handle_locate_ui_element(args)

        assert "Unknown version" in result[0].text


@pytest.mark.asyncio
class TestVerifyBackendHandler:
    """Tests for the verify_backend tool handler."""

    async def test_verify_backend_success(self, mock_mcp_server):
        """Should find backend routes and types."""
        args = {
            "feature": "users",
            "version": "v1.0.0",
        }

        result = await mock_mcp_server.handle_verify_backend(args)
        data = json.loads(result[0].text)

        assert "routes" in data
        assert "types" in data
        assert data["feature"] == "users"


@pytest.mark.asyncio
class TestCrossReferenceHandler:
    """Tests for the cross_reference tool handler."""

    async def test_cross_reference_success(self, mock_mcp_server):
        """Should link documentation to implementation."""
        args = {
            "concept": "theme",
            "version": "v1.0.0",
        }

        result = await mock_mcp_server.handle_cross_reference(args)
        data = json.loads(result[0].text)

        assert "documentation" in data
        assert "implementation" in data
        assert data["concept"] == "theme"


@pytest.mark.asyncio
class TestCheckCapabilityHandler:
    """Tests for the check_capability tool handler."""

    async def test_check_capability_supported(self, mock_mcp_server):
        """Should confirm supported feature."""
        args = {
            "feature_name": "dark_mode",
            "version": "v1.0.0",
        }

        result = await mock_mcp_server.handle_check_capability(args)
        data = json.loads(result[0].text)

        assert data["supported"] is True
        assert data["feature"] == "dark_mode"
        assert "evidence" in data

    async def test_check_capability_unknown_feature(self, mock_mcp_server):
        """Should handle unknown feature."""
        args = {
            "feature_name": "unknown_feature",
            "version": "v1.0.0",
        }

        result = await mock_mcp_server.handle_check_capability(args)
        data = json.loads(result[0].text)

        assert data["supported"] is False
        assert "error" in data
        assert "available_features" in data

    async def test_check_capability_invalid_version(self, mock_mcp_server):
        """Should handle invalid version."""
        args = {
            "feature_name": "dark_mode",
            "version": "v99.99.99",
        }

        result = await mock_mcp_server.handle_check_capability(args)
        data = json.loads(result[0].text)

        assert data["supported"] is False
        assert "reason" in data


@pytest.mark.asyncio
class TestRefreshKnowledgeHandler:
    """Tests for the refresh_knowledge tool handler."""

    async def test_refresh_knowledge_scripts_missing(self, mock_mcp_server):
        """Should handle missing setup scripts gracefully."""
        # The mock environment doesn't have real scripts
        result = await mock_mcp_server.handle_refresh_knowledge()

        # Should return some result (may be error about scripts)
        assert len(result) == 1
        # Result could be success or error depending on script presence

    async def test_refresh_knowledge_with_mock_scripts(
        self,
        mock_mcp_server,
        temp_dir: Path,
        monkeypatch,
    ):
        """Should run scripts and reload BOM."""
        import subprocess

        # Mock subprocess.run to succeed
        mock_run = MagicMock()
        mock_run.return_value = MagicMock(returncode=0)
        monkeypatch.setattr(subprocess, "run", mock_run)

        result = await mock_mcp_server.handle_refresh_knowledge()
        data = json.loads(result[0].text)

        assert data["status"] == "success"
        assert "versions_available" in data


@pytest.mark.asyncio
class TestToolIntegration:
    """Integration tests for tool combinations."""

    async def test_list_then_search(self, mock_mcp_server):
        """Should list versions then search."""
        # List versions
        versions_result = await mock_mcp_server.handle_list_versions()
        versions_data = json.loads(versions_result[0].text)

        # Search at first version
        version = versions_data["versions"][0]
        search_result = await mock_mcp_server.handle_search_code({
            "pattern": "data-testid",
            "version": version,
            "repo": "my-frontend",
        })
        search_data = json.loads(search_result[0].text)

        assert search_data["version"] == version

    async def test_check_then_test(self, mock_mcp_server):
        """Should check capability then test feature."""
        # Check capability
        check_result = await mock_mcp_server.handle_check_capability({
            "feature_name": "dark_mode",
            "version": "v1.0.0",
        })
        check_data = json.loads(check_result[0].text)

        if check_data["supported"]:
            # If supported, search for implementation
            search_result = await mock_mcp_server.handle_search_code({
                "pattern": "ThemeProvider",
                "version": "v1.0.0",
                "repo": "my-frontend",
            })
            search_data = json.loads(search_result[0].text)

            assert search_data["total_matches"] > 0


@pytest.mark.asyncio
class TestErrorRecovery:
    """Tests for error handling and recovery."""

    async def test_bom_not_loaded(self, temp_dir: Path):
        """Should handle unloaded BOM gracefully."""
        import src.mcp_server as mcp
        from src.bom import BOM

        # Use _bom (lazy init pattern)
        original_bom = mcp._bom
        mcp._bom = BOM(matrix_path=temp_dir / "nonexistent.json")

        try:
            result = await mcp.handle_list_versions()
            assert "not loaded" in result[0].text
        finally:
            mcp._bom = original_bom

    async def test_partial_data(self, mock_mcp_server):
        """Should handle partial/incomplete data."""
        # Search with minimal results expected
        result = await mock_mcp_server.handle_search_code({
            "pattern": "nonexistent_pattern_xyz",
            "version": "v1.0.0",
            "repo": "my-frontend",
        })
        data = json.loads(result[0].text)

        assert data["total_matches"] == 0
        assert data["matches"] == []


@pytest.mark.asyncio
class TestJSONOutput:
    """Tests for JSON output format."""

    async def test_list_versions_json_valid(self, mock_mcp_server):
        """list_versions should return valid JSON."""
        result = await mock_mcp_server.handle_list_versions()

        # Should not raise
        data = json.loads(result[0].text)
        assert isinstance(data, dict)

    async def test_search_code_json_valid(self, mock_mcp_server):
        """search_code should return valid JSON."""
        result = await mock_mcp_server.handle_search_code({
            "pattern": "test",
            "version": "v1.0.0",
            "repo": "my-frontend",
        })

        data = json.loads(result[0].text)
        assert isinstance(data, dict)

    async def test_check_capability_json_valid(self, mock_mcp_server):
        """check_capability should return valid JSON."""
        result = await mock_mcp_server.handle_check_capability({
            "feature_name": "dark_mode",
            "version": "v1.0.0",
        })

        data = json.loads(result[0].text)
        assert isinstance(data, dict)
        assert "supported" in data
