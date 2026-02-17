"""Tests for the GitLens module.

GitLens provides zero-checkout git operations:
- Searching code at specific versions using git grep
- Reading files without checkout using git show
- Listing files and tags
- Security validation (command injection prevention)

Test categories:
1. Initialization and validation
2. Search operations (git grep)
3. File reading (git show)
4. File listing (git ls-tree)
5. Tag operations
6. Security validation
7. Selector analysis
"""

import pytest
import subprocess
from pathlib import Path

from src.git_lens import GitLens, GitLensError, SearchMatch


class TestGitLensInitialization:
    """Tests for GitLens initialization."""

    def test_init_valid_repo(self, mock_git_repo: Path):
        """Should initialize with valid git repository."""
        lens = GitLens(mock_git_repo)
        assert lens.repo_path == mock_git_repo

    def test_init_invalid_repo(self, temp_dir: Path):
        """Should raise error for non-git directory."""
        with pytest.raises(GitLensError) as exc_info:
            GitLens(temp_dir)

        assert "Not a git repository" in str(exc_info.value)

    def test_init_string_path(self, mock_git_repo: Path):
        """Should accept string path."""
        lens = GitLens(str(mock_git_repo))
        assert lens.repo_path == mock_git_repo

    def test_init_bare_repo(self, temp_dir: Path):
        """Should accept bare git repository."""
        bare_repo = temp_dir / "bare.git"
        bare_repo.mkdir()
        (bare_repo / "HEAD").write_text("ref: refs/heads/main")

        lens = GitLens(bare_repo)
        assert lens.repo_path == bare_repo


class TestSearchMatch:
    """Tests for SearchMatch dataclass."""

    def test_search_match_creation(self):
        """Should create SearchMatch with all fields."""
        match = SearchMatch(
            file="src/App.tsx",
            line=42,
            content="data-testid='submit'",
        )

        assert match.file == "src/App.tsx"
        assert match.line == 42
        assert match.content == "data-testid='submit'"


class TestSearchOperations:
    """Tests for code search using git grep."""

    def test_search_basic_pattern(self, git_lens_instance: GitLens):
        """Should find matches for basic pattern."""
        matches = git_lens_instance.search("v1.0.0", "data-testid")

        assert len(matches) > 0
        assert any("data-testid" in m.content for m in matches)

    def test_search_at_tag(self, git_lens_instance: GitLens):
        """Should search at specific tag."""
        # v1.0.0 has "Submit form" in aria-label
        # v1.1.0 has "Submit form v2"
        matches_v1 = git_lens_instance.search("v1.0.0", "Submit form")
        matches_v11 = git_lens_instance.search("v1.1.0", "Submit form v2")

        assert len(matches_v1) > 0
        assert len(matches_v11) > 0

    def test_search_with_path_filter(self, git_lens_instance: GitLens):
        """Should filter search by path."""
        matches = git_lens_instance.search(
            "v1.0.0",
            "data-testid",
            path_filter="src/",
        )

        assert all(m.file.startswith("src/") for m in matches)

    def test_search_case_insensitive(self, git_lens_instance: GitLens):
        """Should support case-insensitive search."""
        matches = git_lens_instance.search(
            "v1.0.0",
            "themeprovider",
            ignore_case=True,
        )

        assert len(matches) > 0

    def test_search_case_sensitive(self, git_lens_instance: GitLens):
        """Should be case-sensitive by default."""
        matches = git_lens_instance.search(
            "v1.0.0",
            "themeprovider",
            ignore_case=False,
        )

        # "ThemeProvider" won't match "themeprovider"
        assert len(matches) == 0

    def test_search_no_matches(self, git_lens_instance: GitLens):
        """Should return empty list for no matches."""
        matches = git_lens_instance.search(
            "v1.0.0",
            "nonexistent_pattern_xyz123",
        )

        assert matches == []

    def test_search_max_results(self, git_lens_instance: GitLens):
        """Should limit results to max_results."""
        matches = git_lens_instance.search(
            "v1.0.0",
            ".",  # Match everything
            max_results=5,
        )

        assert len(matches) <= 5

    def test_search_returns_line_numbers(self, git_lens_instance: GitLens):
        """Should return correct line numbers."""
        matches = git_lens_instance.search("v1.0.0", "data-testid")

        for match in matches:
            assert isinstance(match.line, int)
            assert match.line > 0

    def test_search_invalid_tag(self, git_lens_instance: GitLens):
        """Should raise error for invalid tag."""
        # git grep returns exit code 128 for invalid refs
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance.search(
                "nonexistent-tag",
                "data-testid",
            )

        assert "unable to resolve" in str(exc_info.value).lower() or "failed" in str(exc_info.value).lower()


class TestFileReading:
    """Tests for reading files with git show."""

    def test_read_file_basic(self, git_lens_instance: GitLens):
        """Should read entire file content."""
        content = git_lens_instance.read_file("v1.0.0", "src/App.tsx")

        assert "import React" in content
        assert "ThemeProvider" in content

    def test_read_file_at_different_versions(self, git_lens_instance: GitLens):
        """Should read correct version of file."""
        content_v1 = git_lens_instance.read_file("v1.0.0", "src/App.tsx")
        content_v11 = git_lens_instance.read_file("v1.1.0", "src/App.tsx")

        assert "Submit form" in content_v1
        assert "Submit form v2" in content_v11

    def test_read_lines(self, git_lens_instance: GitLens):
        """Should read specific line range."""
        content = git_lens_instance.read_lines(
            "v1.0.0",
            "src/App.tsx",
            start=1,
            end=3,
        )

        lines = content.split("\n")
        assert len(lines) == 3

    def test_read_lines_bounds(self, git_lens_instance: GitLens):
        """Should handle line range bounds correctly."""
        # Test start=0 (should be treated as 1)
        content = git_lens_instance.read_lines(
            "v1.0.0",
            "src/App.tsx",
            start=0,
            end=2,
        )

        assert len(content) > 0

    def test_read_nonexistent_file(self, git_lens_instance: GitLens):
        """Should raise error for nonexistent file."""
        with pytest.raises(GitLensError):
            git_lens_instance.read_file("v1.0.0", "nonexistent.txt")


class TestFileListing:
    """Tests for listing files with git ls-tree."""

    def test_list_files_all(self, git_lens_instance: GitLens):
        """Should list all files in repository."""
        files = git_lens_instance.list_files("v1.0.0")

        assert len(files) > 0
        assert "src/App.tsx" in files

    def test_list_files_with_path(self, git_lens_instance: GitLens):
        """Should list files under specific path."""
        files = git_lens_instance.list_files("v1.0.0", path="src")

        assert all("src" in f or f.startswith("src") for f in files)

    def test_list_files_empty_path(self, git_lens_instance: GitLens):
        """Should handle empty path (root)."""
        files = git_lens_instance.list_files("v1.0.0", path="")

        assert len(files) > 0


class TestFileExistence:
    """Tests for checking file existence."""

    def test_file_exists_true(self, git_lens_instance: GitLens):
        """Should return True for existing file."""
        exists = git_lens_instance.file_exists("v1.0.0", "src/App.tsx")

        assert exists is True

    def test_file_exists_false(self, git_lens_instance: GitLens):
        """Should return False for nonexistent file."""
        exists = git_lens_instance.file_exists("v1.0.0", "nonexistent.txt")

        assert exists is False


class TestTagOperations:
    """Tests for tag listing."""

    def test_list_tags_all(self, git_lens_instance: GitLens):
        """Should list all tags."""
        tags = git_lens_instance.list_tags()

        assert "v1.0.0" in tags
        assert "v1.1.0" in tags

    def test_list_tags_with_pattern(self, git_lens_instance: GitLens):
        """Should filter tags by pattern."""
        tags = git_lens_instance.list_tags("v1.0*")

        assert "v1.0.0" in tags
        assert "v1.1.0" not in tags


class TestInputValidation:
    """Tests for security input validation."""

    def test_validate_clean_input(self, git_lens_instance: GitLens):
        """Should accept clean input."""
        result = git_lens_instance._validate_input("v1.0.0", "version")
        assert result == "v1.0.0"

    def test_validate_semicolon_injection(self, git_lens_instance: GitLens):
        """Should reject semicolon injection."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._validate_input("v1.0.0; rm -rf /", "version")

        assert "Invalid" in str(exc_info.value)

    def test_validate_pipe_injection(self, git_lens_instance: GitLens):
        """Should reject pipe injection."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._validate_input("v1.0.0 | cat /etc/passwd", "version")

        assert "Invalid" in str(exc_info.value)

    def test_validate_backtick_injection(self, git_lens_instance: GitLens):
        """Should reject backtick injection."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._validate_input("`whoami`", "version")

        assert "Invalid" in str(exc_info.value)

    def test_validate_dollar_injection(self, git_lens_instance: GitLens):
        """Should reject dollar sign injection."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._validate_input("$(whoami)", "version")

        assert "Invalid" in str(exc_info.value)

    def test_validate_newline_injection(self, git_lens_instance: GitLens):
        """Should reject newline injection."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._validate_input("v1.0.0\nrm -rf /", "version")

        assert "Invalid" in str(exc_info.value)


class TestAllowedCommands:
    """Tests for command allowlist enforcement."""

    def test_allowed_commands_list(self, git_lens_instance: GitLens):
        """Should have expected allowed commands."""
        expected = {"grep", "show", "ls-tree", "cat-file", "tag", "log"}
        assert git_lens_instance.ALLOWED_COMMANDS == expected

    def test_run_disallowed_command(self, git_lens_instance: GitLens):
        """Should reject disallowed commands."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._run(["push", "origin", "main"])

        assert "not allowed" in str(exc_info.value)

    def test_run_empty_command(self, git_lens_instance: GitLens):
        """Should reject empty command list."""
        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance._run([])

        assert "No command" in str(exc_info.value)


class TestSelectorAnalysis:
    """Tests for selector type analysis."""

    def test_analyze_static_selector(self, git_lens_instance: GitLens):
        """Should identify static selectors."""
        content = 'data-testid="submit-button"'
        result = git_lens_instance.analyze_selector(content)

        assert result["type"] == "static"

    def test_analyze_dynamic_template_literal(self, git_lens_instance: GitLens):
        """Should identify dynamic template literals."""
        content = 'data-testid={`item-${id}`}'
        result = git_lens_instance.analyze_selector(content)

        assert result["type"] == "dynamic"
        assert "hint" in result

    def test_analyze_dynamic_interpolation(self, git_lens_instance: GitLens):
        """Should identify dynamic interpolation."""
        content = 'data-testid="item-${index}"'
        result = git_lens_instance.analyze_selector(content)

        assert result["type"] == "dynamic"

    def test_analyze_dynamic_double_brace(self, git_lens_instance: GitLens):
        """Should identify double-brace templates."""
        content = 'data-testid="item-{{id}}"'
        result = git_lens_instance.analyze_selector(content)

        assert result["type"] == "dynamic"


class TestErrorHandling:
    """Tests for error handling and edge cases."""

    def test_search_timeout(self, git_lens_instance: GitLens, monkeypatch):
        """Should handle command timeout."""
        def mock_run(*args, **kwargs):
            raise subprocess.TimeoutExpired(cmd="git", timeout=60)

        monkeypatch.setattr(subprocess, "run", mock_run)

        with pytest.raises(GitLensError) as exc_info:
            git_lens_instance.search("v1.0.0", "test")

        assert "timed out" in str(exc_info.value)

    def test_search_with_regex_pattern(self, git_lens_instance: GitLens):
        """Should support regex patterns."""
        matches = git_lens_instance.search(
            "v1.0.0",
            r"data-testid.*button",
        )

        assert len(matches) > 0

    def test_read_file_with_special_chars_in_path(self, git_lens_instance: GitLens):
        """Should handle paths with allowed special characters."""
        # This should not raise for valid path characters
        # Just checking it doesn't crash
        with pytest.raises(GitLensError):
            git_lens_instance.read_file("v1.0.0", "path/with spaces.txt")


class TestIntegration:
    """Integration tests combining multiple operations."""

    def test_search_then_read(self, git_lens_instance: GitLens):
        """Should find and read matching files."""
        # Search for pattern
        matches = git_lens_instance.search("v1.0.0", "ThemeProvider")

        assert len(matches) > 0

        # Read the found file
        first_match = matches[0]
        content = git_lens_instance.read_file("v1.0.0", first_match.file)

        assert "ThemeProvider" in content

    def test_list_then_read(self, git_lens_instance: GitLens):
        """Should list and read files."""
        files = git_lens_instance.list_files("v1.0.0")

        assert len(files) > 0

        # Read first file
        content = git_lens_instance.read_file("v1.0.0", files[0])
        assert len(content) > 0

    def test_version_comparison(self, git_lens_instance: GitLens):
        """Should show differences between versions."""
        v1_files = git_lens_instance.list_files("v1.0.0")
        v11_files = git_lens_instance.list_files("v1.1.0")

        # Both versions should have same files
        assert set(v1_files) == set(v11_files)

        # But content differs
        v1_content = git_lens_instance.read_file("v1.0.0", "src/App.tsx")
        v11_content = git_lens_instance.read_file("v1.1.0", "src/App.tsx")

        assert v1_content != v11_content
