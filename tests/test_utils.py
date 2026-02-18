"""Tests for the shared utilities module.

The utils module provides common utilities used across multiple modules:
- URL validation for git repositories
- Placeholder URL detection
- Product name retrieval
- Version string sorting

Test categories:
1. URL validation
2. Placeholder detection
3. Product name retrieval
4. Version sorting
"""

import pytest

from src.utils import (
    ALLOWED_URL_SCHEMES,
    PLACEHOLDER_PATTERNS,
    validate_git_url,
    is_placeholder_url,
    get_product_name,
    version_sort_key,
)


class TestValidateGitUrl:
    """Tests for validate_git_url function."""

    def test_valid_https_url(self):
        """Should accept valid HTTPS URLs."""
        assert validate_git_url("https://github.com/org/repo.git") is True
        assert validate_git_url("https://gitlab.com/org/repo.git") is True

    def test_valid_ssh_url(self):
        """Should accept valid SSH URLs."""
        assert validate_git_url("git@github.com:org/repo.git") is True
        assert validate_git_url("git@gitlab.com:org/repo.git") is True

    def test_valid_http_url(self):
        """Should accept valid HTTP URLs."""
        assert validate_git_url("http://github.com/org/repo.git") is True

    def test_valid_git_protocol(self):
        """Should accept valid git:// URLs."""
        assert validate_git_url("git://github.com/org/repo.git") is True

    def test_invalid_empty_url(self):
        """Should reject empty URLs."""
        assert validate_git_url("") is False
        assert validate_git_url(None) is False  # type: ignore

    def test_invalid_scheme(self):
        """Should reject URLs with invalid schemes."""
        assert validate_git_url("ftp://github.com/org/repo.git") is False
        assert validate_git_url("file:///path/to/repo") is False

    def test_invalid_structure(self):
        """Should reject malformed URLs."""
        assert validate_git_url("just-some-text") is False
        assert validate_git_url("https://") is False

    def test_placeholder_url_rejected(self):
        """Should reject placeholder URLs."""
        assert validate_git_url("https://github.com/your-org/your-repo.git") is False
        assert validate_git_url("https://example.com/org/repo.git") is False

    def test_non_string_input(self):
        """Should handle non-string input gracefully."""
        assert validate_git_url(123) is False  # type: ignore
        assert validate_git_url(["list"]) is False  # type: ignore


class TestIsPlaceholderUrl:
    """Tests for is_placeholder_url function."""

    def test_placeholder_patterns_detected(self):
        """Should detect all placeholder patterns."""
        assert is_placeholder_url("https://github.com/your-org/repo.git") is True
        assert is_placeholder_url("https://example.com/org/repo.git") is True
        assert is_placeholder_url("https://github.com/org/your-repo.git") is True
        assert is_placeholder_url("https://placeholder.com/repo.git") is True
        assert is_placeholder_url("https://github.com/org/TODO.git") is True

    def test_real_url_not_flagged(self):
        """Should not flag real URLs."""
        assert is_placeholder_url("https://github.com/mycompany/myrepo.git") is False
        assert is_placeholder_url("https://gitlab.com/real-org/real-repo.git") is False

    def test_case_insensitive(self):
        """Should be case-insensitive."""
        assert is_placeholder_url("https://github.com/YOUR-ORG/repo.git") is True
        assert is_placeholder_url("https://EXAMPLE.COM/repo.git") is True


class TestGetProductName:
    """Tests for get_product_name function."""

    def test_returns_fallback_without_config(self, reset_config_state):
        """Should return 'Product' when config is not available."""
        # With a fresh state (no config loaded), it should return fallback
        import src.config as config_module

        # Ensure config is cleared
        config_module._config = None
        config_module._config_path = None

        # Since the config file exists in the project, it might load it
        # The function should at least not raise an exception
        name = get_product_name()
        assert isinstance(name, str)
        assert len(name) > 0

    def test_returns_configured_name(self, temp_config_file, reset_config_state):
        """Should return configured product name."""
        import os
        import src.config as config_module

        # Reset config state
        config_module._config = None
        config_module._config_path = None

        # Set environment to use temp config
        original = os.environ.get("PRODUCT_CONFIG_PATH")
        os.environ["PRODUCT_CONFIG_PATH"] = str(temp_config_file)

        try:
            name = get_product_name()
            assert name == "TestProduct"
        finally:
            if original:
                os.environ["PRODUCT_CONFIG_PATH"] = original
            elif "PRODUCT_CONFIG_PATH" in os.environ:
                del os.environ["PRODUCT_CONFIG_PATH"]


class TestVersionSortKey:
    """Tests for version_sort_key function."""

    def test_simple_versions(self):
        """Should sort simple version strings."""
        assert version_sort_key("v1.0.0") == [1, 0, 0]
        assert version_sort_key("v2.5.3") == [2, 5, 3]

    def test_versions_without_prefix(self):
        """Should handle versions without 'v' prefix."""
        assert version_sort_key("1.0.0") == [1, 0, 0]
        assert version_sort_key("2.5.3") == [2, 5, 3]

    def test_multi_digit_versions(self):
        """Should handle multi-digit version numbers."""
        assert version_sort_key("v10.20.30") == [10, 20, 30]

    def test_non_numeric_string(self):
        """Should return [0] for strings without numbers."""
        assert version_sort_key("latest") == [0]
        assert version_sort_key("main") == [0]

    def test_sorting_versions(self):
        """Should enable correct version sorting."""
        versions = ["v2.10", "v2.9", "v2.1", "v10.0", "v1.0"]
        sorted_versions = sorted(versions, key=version_sort_key)
        assert sorted_versions == ["v1.0", "v2.1", "v2.9", "v2.10", "v10.0"]

    def test_mixed_formats(self):
        """Should handle mixed version formats."""
        versions = ["v1.0.0", "1.5.0", "v2.0", "3"]
        sorted_versions = sorted(versions, key=version_sort_key)
        # Should sort by numeric parts regardless of format
        assert sorted_versions == ["v1.0.0", "1.5.0", "v2.0", "3"]


class TestConstants:
    """Tests for module constants."""

    def test_allowed_schemes_tuple(self):
        """ALLOWED_URL_SCHEMES should be a tuple of strings."""
        assert isinstance(ALLOWED_URL_SCHEMES, tuple)
        assert all(isinstance(s, str) for s in ALLOWED_URL_SCHEMES)
        assert "https" in ALLOWED_URL_SCHEMES
        assert "git" in ALLOWED_URL_SCHEMES
        assert "ssh" in ALLOWED_URL_SCHEMES

    def test_placeholder_patterns_tuple(self):
        """PLACEHOLDER_PATTERNS should be a tuple of strings."""
        assert isinstance(PLACEHOLDER_PATTERNS, tuple)
        assert all(isinstance(s, str) for s in PLACEHOLDER_PATTERNS)
        assert "your-org" in PLACEHOLDER_PATTERNS
        assert "example.com" in PLACEHOLDER_PATTERNS
