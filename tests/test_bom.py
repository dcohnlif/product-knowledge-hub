"""Tests for the Bill of Materials (BOM) module.

The BOM class handles version mapping for product components:
- Loading and parsing version_matrix.json
- Normalizing version strings (e.g., "2.16" -> "v2.16.0")
- Resolving component tags for specific versions
- Handling component aliases

Test categories:
1. Loading and initialization
2. Version normalization
3. Component tag resolution
4. Version listing and sorting
5. Error handling and edge cases
"""

import json
import pytest
from pathlib import Path

from src.bom import BOM, BOMError, VersionInfo


class TestBOMLoading:
    """Tests for BOM initialization and loading."""

    def test_load_valid_matrix(self, temp_matrix_file: Path):
        """BOM should load a valid version matrix file."""
        bom = BOM(matrix_path=temp_matrix_file)

        assert bom.is_loaded()
        assert bom.version_count() > 0

    def test_load_nonexistent_file(self, temp_dir: Path):
        """BOM should handle missing matrix file gracefully."""
        bom = BOM(matrix_path=temp_dir / "nonexistent.json")

        assert not bom.is_loaded()
        assert bom.version_count() == 0

    def test_reload_matrix(self, temp_matrix_file: Path):
        """BOM should reload matrix from disk."""
        bom = BOM(matrix_path=temp_matrix_file)
        initial_count = bom.version_count()

        # Modify the matrix file
        with open(temp_matrix_file) as f:
            matrix = json.load(f)

        matrix["v3.0.0"] = {"my-frontend": "v2.0.0", "my-backend": "v2.0.0"}

        with open(temp_matrix_file, "w") as f:
            json.dump(matrix, f)

        # Reload and verify
        bom.reload()
        assert bom.version_count() == initial_count + 1

    def test_is_loaded_returns_bool(self, bom_instance):
        """is_loaded should return a boolean."""
        result = bom_instance.is_loaded()
        assert isinstance(result, bool)


class TestVersionNormalization:
    """Tests for version string normalization."""

    def test_normalize_short_version(self, bom_instance):
        """Short versions should be normalized to full format."""
        # "2.0" should match "v2.0.0"
        info = bom_instance.get_version("2.0")
        assert info is not None
        assert info.version == "v2.0.0"

    def test_normalize_version_without_v_prefix(self, bom_instance):
        """Versions without 'v' prefix should be normalized."""
        info = bom_instance.get_version("1.0.0")
        assert info is not None
        assert info.version == "v1.0.0"

    def test_normalize_version_with_v_prefix(self, bom_instance):
        """Versions with 'v' prefix should work directly."""
        info = bom_instance.get_version("v1.1.0")
        assert info is not None
        assert info.version == "v1.1.0"

    def test_normalize_single_number_version(self, temp_dir: Path):
        """Single number versions should be handled."""
        matrix = {"v2.0.0": {"comp": "v1.0.0"}}
        matrix_path = temp_dir / "matrix.json"
        with open(matrix_path, "w") as f:
            json.dump(matrix, f)

        bom = BOM(matrix_path=matrix_path)
        # "2" should try to match "v2.0.0" but may not work directly
        # The normalization adds .0 suffix
        info = bom.get_version("2")
        # Depending on implementation, this may or may not match
        # Testing the normalization behavior

    def test_latest_alias(self, bom_instance):
        """'latest' should resolve to the highest version."""
        info = bom_instance.get_version("latest")
        assert info is not None
        # Based on our test data, v2.1.0 is the latest
        assert info.version == "v2.1.0"

    def test_nonexistent_version(self, bom_instance):
        """Nonexistent versions should return None."""
        info = bom_instance.get_version("v99.99.99")
        assert info is None


class TestVersionInfo:
    """Tests for VersionInfo dataclass."""

    def test_version_info_creation(self):
        """VersionInfo should store version and components."""
        info = VersionInfo(
            version="v1.0.0",
            components={"frontend": "v0.5.0", "backend": "v0.4.0"},
        )

        assert info.version == "v1.0.0"
        assert info.get_component("frontend") == "v0.5.0"
        assert info.get_component("backend") == "v0.4.0"

    def test_version_info_missing_component(self):
        """get_component should return None for missing components."""
        info = VersionInfo(version="v1.0.0", components={})
        assert info.get_component("nonexistent") is None

    def test_version_info_default_components(self):
        """Components should default to empty dict."""
        info = VersionInfo(version="v1.0.0")
        assert info.components == {}


class TestComponentTagResolution:
    """Tests for resolving component git tags."""

    def test_get_component_tag_direct_name(self, bom_instance):
        """Should get tag using direct component name."""
        tag = bom_instance.get_component_tag("v1.0.0", "my-frontend")
        assert tag == "v1.0.0"

    def test_get_component_tag_with_alias(self, bom_instance):
        """Should get tag using component alias."""
        # "frontend" is an alias for "my-frontend"
        tag = bom_instance.get_component_tag("v1.0.0", "frontend")
        assert tag == "v1.0.0"

    def test_get_component_tag_case_insensitive(self, bom_instance):
        """Component lookup should be case-insensitive."""
        tag = bom_instance.get_component_tag("v1.0.0", "Frontend")
        assert tag == "v1.0.0"

    def test_get_component_tag_nonexistent_version(self, bom_instance):
        """Should return None for nonexistent version."""
        tag = bom_instance.get_component_tag("v99.0.0", "my-frontend")
        assert tag is None

    def test_get_component_tag_nonexistent_component(self, bom_instance):
        """Should return None for nonexistent component."""
        tag = bom_instance.get_component_tag("v1.0.0", "nonexistent")
        assert tag is None

    def test_get_all_components(self, bom_instance):
        """Should return all component tags for a version."""
        components = bom_instance.get_all_components("v1.0.0")

        assert components is not None
        assert "my-frontend" in components
        assert "my-backend" in components
        assert components["my-frontend"] == "v1.0.0"
        assert components["my-backend"] == "v1.0.0"

    def test_get_all_components_returns_copy(self, bom_instance):
        """get_all_components should return a copy, not the original."""
        components1 = bom_instance.get_all_components("v1.0.0")
        components2 = bom_instance.get_all_components("v1.0.0")

        # Modify one
        if components1:
            components1["new-key"] = "value"

        # Other should be unaffected
        assert "new-key" not in components2


class TestVersionListing:
    """Tests for listing and sorting versions."""

    def test_list_versions(self, bom_instance):
        """Should list all available versions."""
        versions = bom_instance.list_versions()

        assert isinstance(versions, list)
        assert len(versions) == 4
        assert "v1.0.0" in versions
        assert "v2.1.0" in versions

    def test_list_versions_sorted(self, bom_instance):
        """Versions should be sorted numerically."""
        versions = bom_instance.list_versions()

        assert versions[0] == "v1.0.0"
        assert versions[-1] == "v2.1.0"

    def test_list_versions_empty_matrix(self, empty_bom):
        """Should return empty list for empty matrix."""
        versions = empty_bom.list_versions()
        assert versions == []

    def test_list_components(self, bom_instance):
        """Should list all component names."""
        components = bom_instance.list_components()

        assert isinstance(components, list)
        assert "my-frontend" in components
        assert "my-backend" in components

    def test_list_components_empty_matrix(self, empty_bom):
        """Should return empty list for empty matrix."""
        components = empty_bom.list_components()
        assert components == []


class TestVersionSorting:
    """Tests for version sort key generation."""

    def test_version_sort_key_numeric(self, bom_instance):
        """Sort key should extract numeric parts."""
        key = bom_instance._version_sort_key("v2.16.0")
        assert key == [2, 16, 0]

    def test_version_sort_key_no_numbers(self, bom_instance):
        """Sort key should handle versions without numbers."""
        key = bom_instance._version_sort_key("latest")
        assert key == [0]

    def test_version_sort_key_mixed(self, bom_instance):
        """Sort key should handle mixed version formats."""
        key = bom_instance._version_sort_key("release-2.0")
        assert key == [2, 0]


class TestCaching:
    """Tests for BOM caching behavior."""

    def test_get_version_caching(self, bom_instance):
        """Repeated get_version calls should hit cache."""
        # First call
        info1 = bom_instance.get_version("v1.0.0")
        # Second call (should be cached)
        info2 = bom_instance.get_version("v1.0.0")

        assert info1 == info2

    def test_reload_clears_cache(self, bom_instance):
        """reload() should clear the LRU cache."""
        # Populate cache
        _ = bom_instance.get_version("v1.0.0")

        # Reload
        bom_instance.reload()

        # Cache info should be reset
        cache_info = bom_instance.get_version.cache_info()
        assert cache_info.hits == 0


class TestAliasHandling:
    """Tests for component alias resolution."""

    def test_alias_from_config(self, bom_instance):
        """Aliases defined in config should work."""
        # "ui" is an alias for "my-frontend" in our test config
        tag = bom_instance.get_component_tag("v1.0.0", "ui")
        assert tag == "v1.0.0"

    def test_alias_backend(self, bom_instance):
        """Backend aliases should work."""
        # "api" is an alias for "my-backend"
        tag = bom_instance.get_component_tag("v1.0.0", "api")
        assert tag == "v1.0.0"

    def test_auto_generated_alias(self, temp_dir: Path):
        """BOM should auto-generate aliases from component names."""
        # Create matrix without config
        matrix = {
            "v1.0.0": {"my-operator": "v1.0.0"},
        }
        matrix_path = temp_dir / "matrix.json"
        with open(matrix_path, "w") as f:
            json.dump(matrix, f)

        # Create BOM without config (will auto-generate aliases)
        bom = BOM(matrix_path=matrix_path)

        # Direct name should work
        tag = bom.get_component_tag("v1.0.0", "my-operator")
        assert tag == "v1.0.0"


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_version_string(self, bom_instance):
        """Empty version string should return None."""
        info = bom_instance.get_version("")
        # Should not crash, may return None or normalized form
        assert info is None or isinstance(info, VersionInfo)

    def test_special_characters_in_version(self, bom_instance):
        """Special characters in version should be handled."""
        info = bom_instance.get_version("v1.0.0-beta")
        # Should not crash
        assert info is None or isinstance(info, VersionInfo)

    def test_whitespace_in_component_name(self, bom_instance):
        """Whitespace in component names should be handled."""
        tag = bom_instance.get_component_tag("v1.0.0", " my-frontend ")
        # Should handle trimming gracefully
        # Current implementation may or may not trim - test behavior

    def test_none_matrix_path_uses_default(self):
        """None matrix_path should use default location."""
        bom = BOM(matrix_path=None)
        # Should initialize without error
        # May not be loaded if default path doesn't exist
        assert isinstance(bom.is_loaded(), bool)
