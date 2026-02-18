"""Product configuration loader.

This module loads product-specific configuration from product.yaml,
enabling the Knowledge Hub to work with any product's repositories.

The configuration defines:
- Product metadata (name, description)
- Repositories to clone and search
- Version extraction rules for BOM generation
- Feature heuristics for capability checking
- UI/backend search paths

Example usage:
    from src.config import load_config, get_config

    config = load_config()  # Loads from default product.yaml
    repos = config.repositories
"""

__all__ = [
    "ProductConfig",
    "Repository",
    "FeatureHeuristic",
    "UISearchConfig",
    "BackendSearchConfig",
    "VersionConfig",
    "ConfigError",
    "load_config",
    "get_config",
    "reload_config",
]

import logging
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

logger = logging.getLogger(__name__)


@dataclass
class Repository:
    """Repository configuration."""

    name: str
    url: str
    description: str = ""
    # For version extraction in BOM generation
    version_paths: list[str] = field(default_factory=list)
    version_pattern: str = r"ref=\s*([v0-9a-z.-]+)"
    # Repository role (primary_operator extracts tags, others are components)
    is_primary_operator: bool = False
    # Aliases for this repo (e.g., "frontend" -> "my-frontend")
    aliases: list[str] = field(default_factory=list)


@dataclass
class FeatureHeuristic:
    """Feature capability check configuration."""

    name: str
    repo: str
    pattern: str
    description: str = ""


@dataclass
class UISearchConfig:
    """UI element search configuration."""

    # Default repository for UI searches
    default_repo: str = ""
    # Base paths to search for UI elements
    search_paths: list[str] = field(default_factory=list)
    # Patterns to search for (data-testid, aria-label, etc.)
    selector_patterns: list[str] = field(default_factory=list)


@dataclass
class BackendSearchConfig:
    """Backend API search configuration."""

    # Patterns for finding routes (per language)
    route_patterns: dict[str, str] = field(default_factory=dict)
    # Patterns for finding types/interfaces
    type_patterns: dict[str, str] = field(default_factory=dict)
    # Search paths by repository
    search_paths: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class VersionConfig:
    """Version extraction configuration for BOM generation."""

    # Tag prefixes to scan (e.g., ["v2*", "v3*"])
    tag_prefixes: list[str] = field(default_factory=list)
    # Component directories to extract versions from
    components: dict[str, str] = field(default_factory=dict)


@dataclass
class ProductConfig:
    """Complete product configuration."""

    # Product metadata
    name: str
    description: str = ""

    # Repositories
    repositories: dict[str, Repository] = field(default_factory=dict)

    # Version configuration
    version_config: VersionConfig = field(default_factory=VersionConfig)

    # Feature heuristics for capability checking
    feature_heuristics: dict[str, FeatureHeuristic] = field(default_factory=dict)

    # UI search configuration
    ui_search: UISearchConfig = field(default_factory=UISearchConfig)

    # Backend search configuration
    backend_search: BackendSearchConfig = field(default_factory=BackendSearchConfig)

    def get_repo_by_alias(self, name: str) -> Repository | None:
        """Get repository by name or alias."""
        # Direct match
        if name in self.repositories:
            return self.repositories[name]

        # Alias match
        for repo in self.repositories.values():
            if name in repo.aliases:
                return repo

        return None

    def get_primary_operator(self) -> Repository | None:
        """Get the primary operator repository (used for tag extraction)."""
        for repo in self.repositories.values():
            if repo.is_primary_operator:
                return repo
        return None

    def list_repos(self) -> list[str]:
        """List all repository names."""
        return list(self.repositories.keys())

    def get_component_aliases(self) -> dict[str, str]:
        """Get mapping of aliases to canonical repository names."""
        aliases = {}
        for name, repo in self.repositories.items():
            aliases[name] = name
            for alias in repo.aliases:
                aliases[alias] = name
        return aliases


class ConfigError(Exception):
    """Configuration loading error."""
    pass


# Global config instance (lazy loaded, thread-safe)
_config: ProductConfig | None = None
_config_path: Path | None = None
_config_lock = threading.Lock()


def _parse_repository(name: str, data: dict[str, Any]) -> Repository:
    """Parse a repository from YAML data."""
    return Repository(
        name=name,
        url=data.get("url", ""),
        description=data.get("description", ""),
        version_paths=data.get("version_paths", []),
        version_pattern=data.get("version_pattern", r"ref=\s*([v0-9a-z.-]+)"),
        is_primary_operator=data.get("is_primary_operator", False),
        aliases=data.get("aliases", []),
    )


def _parse_feature_heuristic(name: str, data: dict[str, Any]) -> FeatureHeuristic:
    """Parse a feature heuristic from YAML data."""
    return FeatureHeuristic(
        name=name,
        repo=data.get("repo", ""),
        pattern=data.get("pattern", ""),
        description=data.get("description", ""),
    )


def _parse_config(data: dict[str, Any]) -> ProductConfig:
    """Parse complete configuration from YAML data."""
    # Parse repositories
    repositories = {}
    repos_data = data.get("repositories") or {}
    for name, repo_data in repos_data.items():
        repositories[name] = _parse_repository(name, repo_data)

    # Parse version config
    version_data = data.get("version_config") or {}
    version_config = VersionConfig(
        tag_prefixes=version_data.get("tag_prefixes") or ["v*"],
        components=version_data.get("components") or {},
    )

    # Parse feature heuristics
    feature_heuristics = {}
    heuristics_data = data.get("feature_heuristics") or {}
    for name, heuristic_data in heuristics_data.items():
        feature_heuristics[name] = _parse_feature_heuristic(name, heuristic_data)

    # Parse UI search config
    ui_data = data.get("ui_search") or {}
    ui_search = UISearchConfig(
        default_repo=ui_data.get("default_repo") or "",
        search_paths=ui_data.get("search_paths") or [],
        selector_patterns=ui_data.get("selector_patterns") or [],
    )

    # Parse backend search config
    backend_data = data.get("backend_search") or {}
    backend_search = BackendSearchConfig(
        route_patterns=backend_data.get("route_patterns") or {},
        type_patterns=backend_data.get("type_patterns") or {},
        search_paths=backend_data.get("search_paths") or {},
    )

    return ProductConfig(
        name=data.get("name", "Product"),
        description=data.get("description", ""),
        repositories=repositories,
        version_config=version_config,
        feature_heuristics=feature_heuristics,
        ui_search=ui_search,
        backend_search=backend_search,
    )


def load_config(config_path: str | Path | None = None) -> ProductConfig:
    """Load product configuration from YAML file.

    This function is thread-safe and caches the configuration.

    Args:
        config_path: Path to product.yaml. If None, uses default location
                     or PRODUCT_CONFIG_PATH environment variable.

    Returns:
        ProductConfig instance.

    Raises:
        ConfigError: If configuration cannot be loaded.
    """
    global _config, _config_path

    # Determine config path
    if config_path is None:
        config_path = os.environ.get("PRODUCT_CONFIG_PATH")

    if config_path is None:
        # Default: product.yaml in project root
        config_path = Path(__file__).parent.parent / "product.yaml"
    else:
        config_path = Path(config_path)

    # Thread-safe configuration loading
    with _config_lock:
        # Return cached config if same path
        if _config is not None and _config_path == config_path:
            return _config

        # Load and parse
        if not config_path.exists():
            logger.error("Configuration file not found: %s", config_path)
            raise ConfigError(
                f"Configuration file not found: {config_path}\n"
                "Create a product.yaml file or set PRODUCT_CONFIG_PATH environment variable."
            )

        try:
            with open(config_path) as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            logger.error("Invalid YAML in %s: %s", config_path, e)
            raise ConfigError(f"Invalid YAML in {config_path}: {e}")

        if not data:
            logger.error("Empty configuration file: %s", config_path)
            raise ConfigError(f"Empty configuration file: {config_path}")

        _config = _parse_config(data)
        _config_path = config_path
        logger.info("Loaded configuration from %s", config_path)

        return _config


def get_config() -> ProductConfig:
    """Get the loaded configuration.

    Returns:
        ProductConfig instance.

    Raises:
        ConfigError: If configuration has not been loaded.
    """
    if _config is None:
        return load_config()
    return _config


def reload_config() -> ProductConfig:
    """Reload configuration from disk.

    This function is thread-safe. The entire reload operation is performed
    under lock to prevent race conditions where another thread might see
    a partially reloaded state.

    Returns:
        ProductConfig instance.
    """
    global _config, _config_path
    with _config_lock:
        current_path = _config_path
        # Clear cached config to force reload
        _config = None
        _config_path = None

    logger.info("Reloading configuration")
    return load_config(current_path)
