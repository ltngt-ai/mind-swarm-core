"""
Integration tests for runtime component loading.

Tests the full pipeline from runtime repository discovery to component validation
and loading using the actual mindswarm-runtime repository.
"""

import asyncio
from pathlib import Path

import pytest

from mind_swarm.runtime.loader import RuntimeLoader
from mind_swarm.runtime.registry import RuntimeRegistry
from mind_swarm.runtime.validator import ComponentValidator


class TestRuntimeIntegration:
    """Integration tests for runtime loading system."""

    @pytest.fixture
    def runtime_path(self):
        """Path to the test runtime repository."""
        # Use the actual mindswarm-runtime repository we created
        test_runtime = Path(__file__).parent.parent.parent.parent / "mindswarm-runtime"
        if not test_runtime.exists():
            pytest.skip("mindswarm-runtime repository not found")
        return test_runtime

    @pytest.fixture
    def runtime_loader(self, runtime_path):
        """Runtime loader configured with test paths."""
        return RuntimeLoader([runtime_path])

    def test_runtime_discovery(self, runtime_loader):
        """Test that runtime discovery finds all expected components."""
        discovered = runtime_loader.discover_runtime_data()

        # Should find the 3 system agent types
        assert discovered["summary"]["total"] >= 3
        assert discovered["summary"]["by_type"]["agent_types"] >= 3

        # Should find agent type files
        agent_types = discovered["agent_types"]
        agent_type_names = [agent.get("agent_type") for agent in agent_types]
        assert "auth" in agent_type_names
        assert "janitor" in agent_type_names
        assert "root" in agent_type_names

    def test_component_validator_with_runtime_schemas(self, runtime_path):
        """Test that validator loads schemas from runtime repository."""
        validator = ComponentValidator([runtime_path])

        # Should have loaded agent type schema from runtime
        assert "agent" in validator._schemas

        # Schema should have new fields (not old ones)
        agent_schema = validator._schemas["agent"]
        required_fields = agent_schema.get("required", [])

        # New schema should require these fields
        assert "agent_type" in required_fields
        assert "display_name" in required_fields
        assert "tool_sets" in required_fields

        # Old schema fields should not be required
        assert "id" not in required_fields
        assert "system_prompt" not in required_fields

    def test_agent_loading_and_validation(self, runtime_loader):
        """Test loading and validation of agent types with runtime schemas."""
        # Load all agent types
        agent_types = runtime_loader.load_agent_types()

        # Should have loaded at least 3 system agent types
        assert len(agent_types) >= 3
        assert "auth" in agent_types
        assert "janitor" in agent_types
        assert "root" in agent_types

        # Check each agent type is properly structured
        for agent_id, agent_comp in agent_types.items():
            assert agent_comp.id == agent_id
            assert agent_comp.type == "agent_type"
            assert agent_comp.validation is not None
            assert agent_comp.validation.valid is True

            # Check agent data structure
            agent_data = agent_comp.data
            assert agent_data.get("agent_type") == agent_id or agent_comp.id == agent_id
            assert "agent_type" in agent_data
            assert "display_name" in agent_data
            assert "static_template" in agent_data
            assert "tool_sets" in agent_data
            assert "shared_components" in agent_data

    def test_agent_template_references(self, runtime_loader):
        """Test that agent types have proper template references."""
        agent_types = runtime_loader.load_agent_types()

        for _, agent_comp in agent_types.items():
            agent_data = agent_comp.data

            # Should have static template reference
            assert "static_template" in agent_data
            static_template = agent_data["static_template"]
            assert static_template.startswith("static/agent_types/")
            assert static_template.endswith(".j2")

            # Should have shared components
            assert "shared_components" in agent_data
            shared_components = agent_data["shared_components"]
            assert isinstance(shared_components, list)
            assert len(shared_components) > 0

            # Should have common shared components
            assert "agent_operating_model" in shared_components
            assert "communication" in shared_components

    def test_agent_configuration_structure(self, runtime_loader):
        """Test that agent types have proper configuration structure."""
        agent_types = runtime_loader.load_agent_types()

        for _, agent_comp in agent_types.items():
            agent_data = agent_comp.data

            # Should have AI configuration
            assert "ai_config" in agent_data
            ai_config = agent_data["ai_config"]
            assert "temperature" in ai_config
            assert "model" in ai_config
            # Provider is optional

            # Should have tool sets
            assert "tool_sets" in agent_data
            tool_sets = agent_data["tool_sets"]
            assert isinstance(tool_sets, list)
            assert len(tool_sets) > 0

            # Capabilities are optional but if present should have expected structure
            if "capabilities" in agent_data:
                capabilities = agent_data["capabilities"]
                assert "can_spawn_agents" in capabilities
                assert "can_modify_runtime" in capabilities
                assert "can_access_secrets" in capabilities

            # Should have metadata
            assert "metadata" in agent_data
            metadata = agent_data["metadata"]
            assert "author" in metadata
            assert "version" in metadata
            assert "stability" in metadata

    def test_agent_specific_configurations(self, runtime_loader):
        """Test agent type-specific configuration details."""
        agent_types = runtime_loader.load_agent_types()

        # Test auth agent type specifics
        auth_agent = agent_types["auth"]
        auth_data = auth_agent.data
        assert auth_data["agent_type"] == "auth"
        assert auth_data["capabilities"]["can_access_secrets"] is True
        assert auth_data["capabilities"]["can_spawn_agents"] is False
        assert "security_standards" in auth_data["shared_components"]

        # Test janitor agent type specifics
        janitor_agent = agent_types["janitor"]
        janitor_data = janitor_agent.data
        assert janitor_data["agent_type"] == "janitor"
        assert janitor_data["capabilities"]["can_modify_runtime"] is True
        assert janitor_data["capabilities"]["can_access_secrets"] is False
        assert "filesystem" in janitor_data["tool_sets"]

        # Test root agent type specifics
        root_agent = agent_types["root"]
        root_data = root_agent.data
        assert root_data["agent_type"] == "root"
        assert root_data["capabilities"]["can_spawn_agents"] is True
        assert root_data["capabilities"]["can_modify_runtime"] is True
        assert root_data["capabilities"]["can_access_secrets"] is True
        assert "agent_management" in root_data["tool_sets"]

    def test_full_loading_pipeline(self, runtime_loader):
        """Test the complete loading pipeline."""
        # Load all component types
        result = runtime_loader.load_all()

        # Should have loaded agent types successfully
        assert "agent_types" in result
        assert len(result["agent_types"]) >= 3

        # Other component types should be empty but present
        assert "tools" in result
        assert "knowledge" in result
        assert "templates" in result

        # Check that components are LoadedComponent objects
        for _, agent_comp in result["agent_types"].items():
            assert hasattr(agent_comp, "id")
            assert hasattr(agent_comp, "type")
            assert hasattr(agent_comp, "data")
            assert hasattr(agent_comp, "validation")
            assert agent_comp.validation.valid is True

    def test_runtime_registry_integration(self, runtime_path):
        """Test integration with RuntimeRegistry."""
        # Load components
        loader = RuntimeLoader([runtime_path])
        loader.load_all()

        # Create registry
        registry = RuntimeRegistry()

        # Registry should be able to track loaded components
        assert registry is not None

        # Test that we can access the loaded components through loader
        # Should have loaded agent types and tools
        assert len(loader.loaded_components) >= 5  # At least 5 agent types

        # Check that agent type components have proper structure
        agent_type_components = [
            comp
            for comp in loader.loaded_components.values()
            if comp.type == "agent_type"
        ]
        assert len(agent_type_components) >= 3

        for comp in agent_type_components:
            assert comp.type == "agent_type"
            assert comp.validation is not None and comp.validation.valid is True

    def test_schema_validation_with_warnings(self, runtime_loader):
        """Test that validation produces expected warnings."""
        agent_types = runtime_loader.load_agent_types()

        for _, agent_comp in agent_types.items():
            validation = agent_comp.validation

            # Should be valid but have warnings
            assert validation.valid is True
            assert len(validation.errors) == 0
            assert len(validation.warnings) >= 2

            # Check for expected warnings
            warning_text = " ".join(validation.warnings)
            assert (
                "system prompt" in warning_text.lower()
                or "tools" in warning_text.lower()
            )

    def test_component_metadata_preservation(self, runtime_loader):
        """Test that component metadata is preserved during loading."""
        agent_types = runtime_loader.load_agent_types()

        for _, agent_comp in agent_types.items():
            # Should preserve source path
            assert "_source_path" in agent_comp.data
            source_path = agent_comp.data["_source_path"]
            assert "mindswarm-runtime/agent_types" in source_path
            assert agent_comp.path == Path(source_path)

            # Should preserve component type
            assert "_component_type" in agent_comp.data
            assert agent_comp.data["_component_type"] == "agent_type"


class TestRuntimeIntegrationErrors:
    """Test error handling in runtime integration."""

    def test_missing_runtime_path(self):
        """Test handling of missing runtime path."""
        nonexistent_path = Path("/nonexistent/runtime/path")
        loader = RuntimeLoader([nonexistent_path])

        # Should not crash, but should find no components
        discovered = loader.discover_runtime_data()
        assert discovered["summary"]["total"] == 0

    def test_runtime_loader_with_empty_paths(self):
        """Test runtime loader with empty paths list."""
        loader = RuntimeLoader([])

        # Should work but find nothing
        result = loader.load_all()
        assert result["agent_types"] == {}
        assert result["tools"] == {}
        assert result["knowledge"] == {}
        assert result["templates"] == {}

    def test_validator_with_no_schemas(self):
        """Test validator fallback when no runtime schemas found."""
        empty_path = Path("/tmp/empty_runtime")
        empty_path.mkdir(exist_ok=True)

        validator = ComponentValidator([empty_path])

        # Should fall back to default schemas
        # The fallback schemas use agent_type instead of agent
        assert "agent_type" in validator._schemas or "agent" in validator._schemas

        # Clean up
        empty_path.rmdir()


@pytest.mark.asyncio
class TestAsyncRuntimeIntegration:
    """Test async aspects of runtime integration."""

    @pytest.fixture
    def runtime_path(self):
        """Path to the test runtime repository."""
        test_runtime = Path(__file__).parent.parent.parent.parent / "mindswarm-runtime"
        if not test_runtime.exists():
            pytest.skip("mindswarm-runtime repository not found")
        return test_runtime

    async def test_concurrent_loading(self, runtime_path):
        """Test that multiple loaders can work concurrently."""
        # Create multiple loaders
        loaders = [RuntimeLoader([runtime_path]) for _ in range(3)]

        # Load concurrently
        tasks = [
            asyncio.create_task(asyncio.to_thread(loader.load_all))
            for loader in loaders
        ]
        results = await asyncio.gather(*tasks)

        # All should succeed and have same results
        assert len(results) == 3
        for result in results:
            assert len(result["agent_types"]) >= 3
            assert "auth" in result["agent_types"]
            assert "janitor" in result["agent_types"]
            assert "root" in result["agent_types"]
