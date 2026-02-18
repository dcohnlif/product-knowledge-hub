"""Shared utilities for the Product Knowledge Hub.

This module provides common utility functions used across multiple modules,
eliminating code duplication and ensuring consistent behavior.

Functions:
    validate_git_url: Validate a git repository URL
    is_placeholder_url: Check if URL contains placeholder patterns
    get_product_name: Get the product name from configuration
    version_sort_key: Generate sort key for version strings
"""

import re
from typing import Any
from urllib.parse import urlparse

__all__ = [
    "ALLOWED_URL_SCHEMES",
    "PLACEHOLDER_PATTERNS",
    "validate_git_url",
    "is_placeholder_url",
    "get_product_name",
    "version_sort_key",
]

# Allowed URL schemes for git repositories
ALLOWED_URL_SCHEMES: tuple[str, ...] = ("https", "http", "git", "ssh", "")

# Placeholder patterns that indicate unconfigured URLs
PLACEHOLDER_PATTERNS: tuple[str, ...] = (
    "your-org",
    "example.com",
    "your-repo",
    "placeholder",
    "todo",
)


def validate_git_url(url: str) -> bool:
    """Validate a git repository URL.

    Checks that the URL uses an allowed scheme and has a valid structure.
    Empty scheme allows for scp-style URLs (git@github.com:user/repo.git).

    This function also rejects placeholder URLs that indicate the
    configuration hasn't been properly set up.

    Args:
        url: The repository URL to validate.

    Returns:
        True if the URL is valid and not a placeholder, False otherwise.

    Examples:
        >>> validate_git_url("https://github.com/org/repo.git")
        True
        >>> validate_git_url("git@github.com:org/repo.git")
        True
        >>> validate_git_url("https://example.com/your-org/repo.git")
        False  # Contains placeholder pattern
    """
    if not url or not isinstance(url, str):
        return False

    # Check for placeholder patterns first
    if is_placeholder_url(url):
        return False

    try:
        parsed = urlparse(url)

        # Check scheme is allowed
        if parsed.scheme not in ALLOWED_URL_SCHEMES:
            return False

        # For URLs with schemes, require netloc
        if parsed.scheme and not parsed.netloc:
            return False

        # For scp-style URLs (empty scheme), check for @ and : pattern
        if not parsed.scheme:
            if "@" not in url or ":" not in url:
                return False

        return True
    except (ValueError, AttributeError):
        # ValueError: malformed URL
        # AttributeError: URL is not a string-like object
        return False


def is_placeholder_url(url: str) -> bool:
    """Check if URL contains placeholder patterns indicating it needs configuration.

    Args:
        url: The repository URL to check.

    Returns:
        True if URL appears to be a placeholder, False otherwise.

    Examples:
        >>> is_placeholder_url("https://github.com/your-org/your-repo.git")
        True
        >>> is_placeholder_url("https://github.com/mycompany/myrepo.git")
        False
    """
    url_lower = url.lower()
    return any(pattern in url_lower for pattern in PLACEHOLDER_PATTERNS)


def get_product_name() -> str:
    """Get the product name from configuration.

    Returns the configured product name, or "Product" as a fallback
    if configuration is not available.

    Returns:
        The product name string.

    Examples:
        >>> get_product_name()
        'MyProduct'  # If configured
        >>> get_product_name()
        'Product'  # If not configured
    """
    try:
        from .config import get_config, ConfigError

        return get_config().name
    except (ImportError, ConfigError, AttributeError):
        # ImportError: config module not available
        # ConfigError: configuration not loaded or invalid
        # AttributeError: config object missing name attribute
        return "Product"


def version_sort_key(version: str) -> list[int]:
    """Generate a sort key for version strings.

    Extracts numeric parts from version strings for natural sorting.
    This ensures that "v2.10.0" sorts after "v2.9.0" rather than before.

    Args:
        version: Version string (e.g., "v2.16.0", "1.0.0").

    Returns:
        List of integers for sorting comparison.

    Examples:
        >>> version_sort_key("v2.16.0")
        [2, 16, 0]
        >>> version_sort_key("v10.1.0")
        [10, 1, 0]
        >>> sorted(["v2.9", "v2.10", "v2.1"], key=version_sort_key)
        ['v2.1', 'v2.9', 'v2.10']
    """
    nums = re.findall(r"\d+", version)
    return [int(n) for n in nums] if nums else [0]
