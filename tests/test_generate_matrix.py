"""Tests for the generate_matrix.py script.

This script generates version_matrix.json from operator tags by analyzing
the primary operator repository to build a Bill of Materials (BOM).

Test categories:
1. run_git_cmd - Git command execution with timeout
2. get_component_ref - Extracting version from file at tag
3. get_component_version_robust - Multi-path version discovery
4. build_matrix - Full matrix generation (integration)
"""

import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# Add project root to path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ============================================================================
# run_git_cmd Tests
# ============================================================================

class TestRunGitCmd:
    """Tests for the run_git_cmd function."""

    def test_run_git_cmd_success(self, mock_git_repo: Path):
        """Should execute git command and return output."""
        from scripts.generate_matrix import run_git_cmd

        result = run_git_cmd(["status", "--short"], cwd=mock_git_repo)

        # Empty status for clean repo
        assert isinstance(result, str)

    def test_run_git_cmd_with_output(self, mock_git_repo: Path):
        """Should return command output as string."""
        from scripts.generate_matrix import run_git_cmd

        result = run_git_cmd(["tag", "-l"], cwd=mock_git_repo)

        assert "v1.0.0" in result
        assert "v1.1.0" in result

    def test_run_git_cmd_invalid_command(self, mock_git_repo: Path):
        """Should raise CalledProcessError for invalid command."""
        from scripts.generate_matrix import run_git_cmd

        with pytest.raises(subprocess.CalledProcessError):
            run_git_cmd(["nonexistent-command"], cwd=mock_git_repo)

    def test_run_git_cmd_timeout(self, mock_git_repo: Path, monkeypatch):
        """Should respect timeout parameter."""
        import scripts.generate_matrix as gm

        # Mock check_output to simulate timeout
        def mock_timeout(*args, **kwargs):
            raise subprocess.TimeoutExpired(cmd="git", timeout=60)

        monkeypatch.setattr(subprocess, "check_output", mock_timeout)

        with pytest.raises(subprocess.TimeoutExpired):
            gm.run_git_cmd(["status"], cwd=mock_git_repo)

    def test_run_git_cmd_strips_output(self, mock_git_repo: Path):
        """Should strip whitespace from output."""
        from scripts.generate_matrix import run_git_cmd

        # rev-parse HEAD returns a hash with newline
        result = run_git_cmd(["rev-parse", "--short", "HEAD"], cwd=mock_git_repo)

        # Should not have trailing newline
        assert result == result.strip()
        assert "\n" not in result


# ============================================================================
# get_component_ref Tests
# ============================================================================

class TestGetComponentRef:
    """Tests for the get_component_ref function."""

    def test_get_component_ref_success(self, mock_git_repo: Path):
        """Should extract version from file at tag using regex."""
        from scripts.generate_matrix import get_component_ref

        # Create a kustomization.yaml with version reference
        kustom_dir = mock_git_repo / "components" / "dashboard"
        kustom_dir.mkdir(parents=True)
        kustom_file = kustom_dir / "kustomization.yaml"
        kustom_file.write_text("""
resources:
  - github.com/org/dashboard?ref=v2.5.0
""")

        # Commit the file
        subprocess.run(["git", "add", "."], cwd=mock_git_repo, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Add kustomization"],
            cwd=mock_git_repo,
            capture_output=True,
        )
        subprocess.run(["git", "tag", "v2.0.0"], cwd=mock_git_repo, capture_output=True)

        result = get_component_ref(
            mock_git_repo,
            "v2.0.0",
            "components/dashboard/kustomization.yaml",
            r"ref=\s*([v0-9a-z.-]+)"
        )

        assert result == "v2.5.0"

    def test_get_component_ref_file_not_found(self, mock_git_repo: Path):
        """Should return None when file doesn't exist at tag."""
        from scripts.generate_matrix import get_component_ref

        result = get_component_ref(
            mock_git_repo,
            "v1.0.0",
            "nonexistent/file.yaml",
            r"ref=\s*([v0-9a-z.-]+)"
        )

        assert result is None

    def test_get_component_ref_no_match(self, mock_git_repo: Path):
        """Should return None when regex doesn't match."""
        from scripts.generate_matrix import get_component_ref

        # The App.tsx file exists but doesn't contain version refs
        result = get_component_ref(
            mock_git_repo,
            "v1.0.0",
            "src/App.tsx",
            r"ref=\s*([v0-9a-z.-]+)"
        )

        assert result is None


# ============================================================================
# get_component_version_robust Tests
# ============================================================================

class TestGetComponentVersionRobust:
    """Tests for the get_component_version_robust function."""

    def test_robust_with_explicit_paths(self, mock_git_repo: Path):
        """Should use explicit paths when provided."""
        from scripts.generate_matrix import get_component_version_robust

        # Create a file at a custom path
        custom_dir = mock_git_repo / "custom" / "mycomp"
        custom_dir.mkdir(parents=True)
        custom_file = custom_dir / "version.yaml"
        custom_file.write_text("version: 3.1.0\n")

        subprocess.run(["git", "add", "."], cwd=mock_git_repo, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Add custom version"],
            cwd=mock_git_repo,
            capture_output=True,
        )
        subprocess.run(["git", "tag", "v3.0.0"], cwd=mock_git_repo, capture_output=True)

        result = get_component_version_robust(
            mock_git_repo,
            "v3.0.0",
            "mycomp",
            r"version:\s*([0-9.]+)",
            version_paths=["custom/mycomp/version.yaml"]
        )

        assert result == "3.1.0"

    def test_robust_tries_candidate_paths(self, mock_git_repo: Path):
        """Should try default candidate paths when no explicit paths given."""
        from scripts.generate_matrix import get_component_version_robust

        # Create file at one of the default candidate paths
        comp_dir = mock_git_repo / "components" / "api"
        comp_dir.mkdir(parents=True)
        kustom_file = comp_dir / "kustomization.yaml"
        kustom_file.write_text("image: api:v1.2.3\nref= v1.2.3")

        subprocess.run(["git", "add", "."], cwd=mock_git_repo, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Add api component"],
            cwd=mock_git_repo,
            capture_output=True,
        )
        subprocess.run(["git", "tag", "v4.0.0"], cwd=mock_git_repo, capture_output=True)

        result = get_component_version_robust(
            mock_git_repo,
            "v4.0.0",
            "api",
            r"ref=\s*([v0-9a-z.-]+)"
        )

        assert result == "v1.2.3"

    def test_robust_returns_none_when_not_found(self, mock_git_repo: Path):
        """Should return None when component not found in any path."""
        from scripts.generate_matrix import get_component_version_robust

        result = get_component_version_robust(
            mock_git_repo,
            "v1.0.0",
            "nonexistent-component",
            r"ref=\s*([v0-9a-z.-]+)"
        )

        assert result is None


# ============================================================================
# build_matrix Integration Tests
# ============================================================================

class TestBuildMatrixIntegration:
    """Integration tests for the build_matrix function."""

    def test_build_matrix_no_config(self, temp_dir: Path, monkeypatch):
        """Should exit with error when config is missing."""
        from src.config import ConfigError

        monkeypatch.chdir(temp_dir)

        # Mock load_config to raise ConfigError
        with patch("scripts.generate_matrix.load_config") as mock_load:
            mock_load.side_effect = ConfigError("Config not found")

            with pytest.raises(SystemExit) as exc_info:
                from scripts.generate_matrix import build_matrix
                build_matrix()

            assert exc_info.value.code == 1

    def test_build_matrix_no_primary_operator(
        self,
        temp_dir: Path,
        temp_config_file: Path,
        monkeypatch,
    ):
        """Should exit with error when no primary operator defined."""
        import src.config as config_module

        # Reset config
        config_module._config = None
        config_module._config_path = None
        monkeypatch.setenv("PRODUCT_CONFIG_PATH", str(temp_config_file))

        # Create config without primary operator
        import yaml
        config_data = {
            "name": "TestProduct",
            "repositories": {
                "my-repo": {
                    "url": "https://github.com/example/repo.git",
                    "is_primary_operator": False,
                },
            },
            "version_config": {"tag_prefixes": ["v*"]},
        }
        with open(temp_config_file, "w") as f:
            yaml.dump(config_data, f)

        with pytest.raises(SystemExit) as exc_info:
            from scripts import generate_matrix
            # Reload to get fresh config
            import importlib
            importlib.reload(generate_matrix)
            generate_matrix.build_matrix()

        assert exc_info.value.code == 1

        # Cleanup
        config_module._config = None
        config_module._config_path = None


# ============================================================================
# version_sort_key Tests (imported from utils)
# ============================================================================

class TestVersionSortKeyImport:
    """Tests to verify generate_matrix uses utils.version_sort_key."""

    def test_version_sort_key_imported(self):
        """Should import version_sort_key from utils."""
        from scripts.generate_matrix import version_sort_key
        from src.utils import version_sort_key as utils_version_sort_key

        # Should be the same function
        assert version_sort_key is utils_version_sort_key

    def test_version_sorting(self):
        """Should sort versions correctly."""
        from scripts.generate_matrix import version_sort_key

        versions = ["v2.9.0", "v2.10.0", "v2.1.0", "v10.0.0"]
        sorted_versions = sorted(versions, key=version_sort_key)

        assert sorted_versions == ["v2.1.0", "v2.9.0", "v2.10.0", "v10.0.0"]
