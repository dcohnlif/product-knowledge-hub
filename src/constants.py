"""Configuration constants for the Product Knowledge Hub.

This module centralizes magic numbers and configuration values,
making them easy to find, understand, and modify.

Constants are grouped by category:
- Timeouts: For subprocess and network operations
- Limits: For search results and display truncation
- Cache sizes: For LRU cache configurations
"""

__all__ = [
    # Timeouts
    "GIT_COMMAND_TIMEOUT",
    "REFRESH_TIMEOUT",
    # Limits
    "MAX_SEARCH_RESULTS",
    "MAX_DISPLAYED_RESULTS",
    "MAX_UI_MATCHES",
    "MAX_CLI_RESULTS",
    "MAX_CROSS_REF_DOCS",
    "MAX_CROSS_REF_IMPL",
    "MAX_KEYWORD_SEARCHES",
    "MAX_KEYWORDS_PER_SEARCH",
    "MAX_CONTENT_PREVIEW_LENGTH",
    "MAX_SAMPLE_LOCATIONS",
    # Cache sizes
    "BOM_CACHE_SIZE",
]

# =============================================================================
# TIMEOUTS (in seconds)
# =============================================================================

# Timeout for individual git commands (grep, show, etc.)
GIT_COMMAND_TIMEOUT: int = 60

# Timeout for refresh operations (fetch + matrix regeneration)
REFRESH_TIMEOUT: int = 300

# =============================================================================
# LIMITS
# =============================================================================

# Maximum results returned by GitLens.search()
MAX_SEARCH_RESULTS: int = 100

# Maximum results included in MCP tool responses
MAX_DISPLAYED_RESULTS: int = 50

# Maximum UI element matches returned
MAX_UI_MATCHES: int = 20

# Maximum results shown in CLI output
MAX_CLI_RESULTS: int = 30

# Maximum documentation matches in cross_reference
MAX_CROSS_REF_DOCS: int = 5

# Maximum implementation matches in cross_reference
MAX_CROSS_REF_IMPL: int = 10

# Maximum keywords to use in multi-keyword searches (UI element location)
MAX_KEYWORD_SEARCHES: int = 3

# Maximum keywords per individual search query (backend/cross-reference)
MAX_KEYWORDS_PER_SEARCH: int = 2

# Maximum length for content preview in search results
MAX_CONTENT_PREVIEW_LENGTH: int = 100

# Maximum sample locations to include in capability check results
MAX_SAMPLE_LOCATIONS: int = 3

# =============================================================================
# CACHE SIZES
# =============================================================================

# LRU cache size for BOM version lookups
BOM_CACHE_SIZE: int = 128
