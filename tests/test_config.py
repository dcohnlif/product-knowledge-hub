"""Tests for the configuration module.

The config module handles loading and parsing product.yaml:
- Repository definitions with aliases
- Version extraction configuration
- Feature heuristics for capability checking
- UI and backend search configuration

Test categories:
1. Configuration loading
2. Repository configuration
3. Feature heuristics
4. UI search configuration
5. Backend search configuration
6. Error handling
"""

import os
import pytest
import yaml
from pathlib import Path

from src.config import (
    ProductConfig,
    Repository,
    FeatureHeuristic,
    UISearchConfig,
    BackendSearchConfig,
    VersionConfig,
    ConfigError,
    load_config,
    get_config,
    reload_config,
    _parse_repository,
    _parse_feature_heuristic,
    _parse_config,
)


class TestConfigLoading:
    """Tests for configuration loading."""

    def test_load_valid_config(self, temp_config_file: Path, reset_config_state):
        """Should load a valid configuration file."""
        config = load_config(temp_config_file)

        assert config is not None
        assert config.name == "TestProduct"
        assert config.description == "Test product for unit tests"

    def test_load_config_from_env(self, temp_config_file: Path, reset_config_state):
        """Should load config from PRODUCT_CONFIG_PATH environment variable."""
        original = os.environ.get("PRODUCT_CONFIG_PATH")
        try:
            os.environ["PRODUCT_CONFIG_PATH"] = str(temp_config_file)
            config = load_config()
            assert config.name == "TestProduct"
        finally:
            if original:
                os.environ["PRODUCT_CONFIG_PATH"] = original
            elif "PRODUCT_CONFIG_PATH" in os.environ:
                del os.environ["PRODUCT_CONFIG_PATH"]

    def test_load_nonexistent_config(self, temp_dir: Path, reset_config_state):
        """Should raise ConfigError for missing file."""
        with pytest.raises(ConfigError) as exc_info:
            load_config(temp_dir / "nonexistent.yaml")

        assert "not found" in str(exc_info.value)

    def test_load_invalid_yaml(self, temp_dir: Path, reset_config_state):
        """Should raise ConfigError for invalid YAML."""
        bad_yaml = temp_dir / "bad.yaml"
        bad_yaml.write_text("invalid: yaml: content: [")

        with pytest.raises(ConfigError) as exc_info:
            load_config(bad_yaml)

        assert "Invalid YAML" in str(exc_info.value)

    def test_load_empty_config(self, temp_dir: Path, reset_config_state):
        """Should raise ConfigError for empty file."""
        empty_file = temp_dir / "empty.yaml"
        empty_file.write_text("")

        with pytest.raises(ConfigError) as exc_info:
            load_config(empty_file)

        assert "Empty configuration" in str(exc_info.value)

    def test_get_config_returns_cached(self, temp_config_file: Path, reset_config_state):
        """get_config should return cached instance."""
        config1 = load_config(temp_config_file)
        config2 = get_config()

        assert config1 is config2

    def test_reload_config(self, temp_config_file: Path, reset_config_state):
        """reload_config should refresh from disk."""
        config1 = load_config(temp_config_file)

        # Modify config file
        with open(temp_config_file) as f:
            data = yaml.safe_load(f)
        data["name"] = "ModifiedProduct"
        with open(temp_config_file, "w") as f:
            yaml.dump(data, f)

        config2 = reload_config()

        assert config2.name == "ModifiedProduct"


class TestRepositoryParsing:
    """Tests for repository configuration parsing."""

    def test_parse_repository_complete(self):
        """Should parse all repository fields."""
        data = {
            "url": "https://github.com/org/repo.git",
            "description": "Test repo",
            "is_primary_operator": True,
            "aliases": ["test", "repo"],
            "version_paths": ["config/version.txt"],
            "version_pattern": r"VERSION=(.+)",
        }

        repo = _parse_repository("test-repo", data)

        assert repo.name == "test-repo"
        assert repo.url == "https://github.com/org/repo.git"
        assert repo.description == "Test repo"
        assert repo.is_primary_operator is True
        assert repo.aliases == ["test", "repo"]
        assert repo.version_paths == ["config/version.txt"]

    def test_parse_repository_minimal(self):
        """Should parse repository with minimal fields."""
        data = {"url": "https://github.com/org/repo.git"}

        repo = _parse_repository("test-repo", data)

        assert repo.name == "test-repo"
        assert repo.url == "https://github.com/org/repo.git"
        assert repo.is_primary_operator is False
        assert repo.aliases == []

    def test_parse_repository_defaults(self):
        """Should use default values for missing fields."""
        data = {}

        repo = _parse_repository("test-repo", data)

        assert repo.name == "test-repo"
        assert repo.url == ""
        assert repo.description == ""
        assert repo.is_primary_operator is False


class TestRepositoryDataclass:
    """Tests for Repository dataclass."""

    def test_repository_creation(self):
        """Should create Repository with all fields."""
        repo = Repository(
            name="my-repo",
            url="https://github.com/org/repo.git",
            description="Test",
            is_primary_operator=True,
            aliases=["repo"],
        )

        assert repo.name == "my-repo"
        assert repo.is_primary_operator is True

    def test_repository_default_values(self):
        """Should use default values."""
        repo = Repository(name="test", url="http://example.com")

        assert repo.description == ""
        assert repo.is_primary_operator is False
        assert repo.aliases == []
        assert repo.version_paths == []


class TestProductConfig:
    """Tests for ProductConfig dataclass."""

    def test_get_repo_by_alias(self, config_instance: ProductConfig):
        """Should find repository by alias."""
        repo = config_instance.get_repo_by_alias("frontend")

        assert repo is not None
        assert repo.name == "my-frontend"

    def test_get_repo_by_name(self, config_instance: ProductConfig):
        """Should find repository by direct name."""
        repo = config_instance.get_repo_by_alias("my-frontend")

        assert repo is not None
        assert repo.name == "my-frontend"

    def test_get_repo_nonexistent(self, config_instance: ProductConfig):
        """Should return None for unknown repo."""
        repo = config_instance.get_repo_by_alias("nonexistent")

        assert repo is None

    def test_get_primary_operator(self, config_instance: ProductConfig):
        """Should find the primary operator repository."""
        primary = config_instance.get_primary_operator()

        assert primary is not None
        assert primary.name == "my-backend"
        assert primary.is_primary_operator is True

    def test_list_repos(self, config_instance: ProductConfig):
        """Should list all repository names."""
        repos = config_instance.list_repos()

        assert "my-frontend" in repos
        assert "my-backend" in repos

    def test_get_component_aliases(self, config_instance: ProductConfig):
        """Should build alias mapping."""
        aliases = config_instance.get_component_aliases()

        assert aliases["my-frontend"] == "my-frontend"
        assert aliases["frontend"] == "my-frontend"
        assert aliases["ui"] == "my-frontend"
        assert aliases["backend"] == "my-backend"


class TestFeatureHeuristics:
    """Tests for feature heuristic configuration."""

    def test_parse_feature_heuristic(self):
        """Should parse feature heuristic data."""
        data = {
            "repo": "my-frontend",
            "pattern": "FeatureComponent",
            "description": "Test feature",
        }

        heuristic = _parse_feature_heuristic("test_feature", data)

        assert heuristic.name == "test_feature"
        assert heuristic.repo == "my-frontend"
        assert heuristic.pattern == "FeatureComponent"
        assert heuristic.description == "Test feature"

    def test_feature_heuristic_defaults(self):
        """Should use default values for missing fields."""
        data = {}
        heuristic = _parse_feature_heuristic("test", data)

        assert heuristic.repo == ""
        assert heuristic.pattern == ""
        assert heuristic.description == ""

    def test_config_has_feature_heuristics(self, config_instance: ProductConfig):
        """Config should contain feature heuristics."""
        assert "dark_mode" in config_instance.feature_heuristics
        assert "api_v2" in config_instance.feature_heuristics

        dark_mode = config_instance.feature_heuristics["dark_mode"]
        assert dark_mode.repo == "my-frontend"
        assert dark_mode.pattern == "ThemeProvider"


class TestUISearchConfig:
    """Tests for UI search configuration."""

    def test_ui_search_config_defaults(self):
        """Should use default values."""
        config = UISearchConfig()

        assert config.default_repo == ""
        assert config.search_paths == []
        assert config.selector_patterns == []

    def test_config_has_ui_search(self, config_instance: ProductConfig):
        """Config should contain UI search configuration."""
        ui_config = config_instance.ui_search

        assert ui_config.default_repo == "my-frontend"
        assert "src/components" in ui_config.search_paths
        assert len(ui_config.selector_patterns) > 0


class TestBackendSearchConfig:
    """Tests for backend search configuration."""

    def test_backend_search_config_defaults(self):
        """Should use default values."""
        config = BackendSearchConfig()

        assert config.route_patterns == {}
        assert config.type_patterns == {}
        assert config.search_paths == {}

    def test_config_has_backend_search(self, config_instance: ProductConfig):
        """Config should contain backend search configuration."""
        backend_config = config_instance.backend_search

        assert "typescript" in backend_config.route_patterns
        assert "typescript" in backend_config.type_patterns


class TestVersionConfig:
    """Tests for version extraction configuration."""

    def test_version_config_defaults(self):
        """Should use default values."""
        config = VersionConfig()

        assert config.tag_prefixes == []
        assert config.components == {}

    def test_config_has_version_config(self, config_instance: ProductConfig):
        """Config should contain version configuration."""
        version_config = config_instance.version_config

        assert "v*" in version_config.tag_prefixes
        assert "frontend" in version_config.components


class TestConfigParsing:
    """Tests for full configuration parsing."""

    def test_parse_config_minimal(self):
        """Should parse minimal configuration."""
        data = {"name": "MinimalProduct"}

        config = _parse_config(data)

        assert config.name == "MinimalProduct"
        assert config.description == ""
        assert config.repositories == {}

    def test_parse_config_with_null_values(self):
        """Should handle null/None values."""
        data = {
            "name": "TestProduct",
            "repositories": None,
            "feature_heuristics": None,
        }

        config = _parse_config(data)

        assert config.name == "TestProduct"
        assert config.repositories == {}
        assert config.feature_heuristics == {}

    def test_parse_config_complete(self, temp_config_file: Path):
        """Should parse complete configuration."""
        with open(temp_config_file) as f:
            data = yaml.safe_load(f)

        config = _parse_config(data)

        assert config.name == "TestProduct"
        assert len(config.repositories) == 2
        assert len(config.feature_heuristics) == 2


class TestConfigEdgeCases:
    """Tests for edge cases in configuration handling."""

    def test_config_with_empty_repositories(self, temp_dir: Path, reset_config_state):
        """Should handle config with empty repositories section."""
        config_data = {
            "name": "EmptyRepos",
            "repositories": {},
        }
        config_path = temp_dir / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        config = load_config(config_path)

        assert config.repositories == {}
        assert config.list_repos() == []

    def test_no_primary_operator(self, temp_dir: Path, reset_config_state):
        """Should handle config with no primary operator."""
        config_data = {
            "name": "NoPrimary",
            "repositories": {
                "repo1": {"url": "http://example.com"},
            },
        }
        config_path = temp_dir / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        config = load_config(config_path)

        assert config.get_primary_operator() is None

    def test_multiple_primary_operators(self, temp_dir: Path, reset_config_state):
        """Should return first primary operator when multiple defined."""
        config_data = {
            "name": "MultiplePrimary",
            "repositories": {
                "repo1": {"url": "http://example.com", "is_primary_operator": True},
                "repo2": {"url": "http://example.com", "is_primary_operator": True},
            },
        }
        config_path = temp_dir / "config.yaml"
        with open(config_path, "w") as f:
            yaml.dump(config_data, f)

        config = load_config(config_path)

        # Should return one of them (first found)
        primary = config.get_primary_operator()
        assert primary is not None
        assert primary.is_primary_operator is True


class TestDataclasses:
    """Tests for dataclass behavior."""

    def test_feature_heuristic_dataclass(self):
        """FeatureHeuristic should be a proper dataclass."""
        heuristic = FeatureHeuristic(
            name="test",
            repo="my-repo",
            pattern="TestPattern",
            description="Test description",
        )

        assert heuristic.name == "test"
        assert heuristic.repo == "my-repo"
        assert heuristic.pattern == "TestPattern"
        assert heuristic.description == "Test description"

    def test_product_config_dataclass(self):
        """ProductConfig should be a proper dataclass."""
        config = ProductConfig(
            name="Test",
            description="Test description",
        )

        assert config.name == "Test"
        assert config.description == "Test description"
        assert config.repositories == {}
        assert config.feature_heuristics == {}
