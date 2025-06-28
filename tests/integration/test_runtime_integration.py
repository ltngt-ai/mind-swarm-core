"""
Integration tests for runtime component loading.

Tests the full pipeline from runtime repository discovery to component validation
and loading using the actual mindswarm-runtime repository.
"""

import asyncio
from pathlib import Path

import pytest

from mindswarm.runtime.loader import RuntimeLoader
from mindswarm.runtime.registry import RuntimeRegistry
from mindswarm.runtime.validator import ComponentValidator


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

        # Should find the 3 system agents
        assert discovered["summary"]["total"] >= 3
        assert discovered["summary"]["by_type"]["agents"] >= 3

        # Should find agent files
        agents = discovered["agents"]
        agent_ids = [agent.get("id") for agent in agents]
        assert "auth-agent" in agent_ids
        assert "janitor-agent" in agent_ids
        assert "root-agent" in agent_ids

    def test_component_validator_with_runtime_schemas(self, runtime_path):
        """Test that validator loads schemas from runtime repository."""
        validator = ComponentValidator([runtime_path])

        # Should have loaded agent schema from runtime
        assert "agent" in validator._schemas

        # Schema should have new fields (not old ones)
        agent_schema = validator._schemas["agent"]
        required_fields = agent_schema.get("required", [])

        # New schema should require these fields
        assert "id" in required_fields
        assert "agent_type" in required_fields
        assert "display_name" in required_fields
        assert "tool_sets" in required_fields

        # Old schema fields should not be required
        assert "system_prompt" not in required_fields

    def test_agent_loading_and_validation(self, runtime_loader):
        """Test loading and validation of agents with runtime schemas."""
        # Load all agents
        agents = runtime_loader.load_agents()

        # Should have loaded all 3 system agents
        assert len(agents) == 3
        assert "auth-agent" in agents
        assert "janitor-agent" in agents
        assert "root-agent" in agents

        # Check each agent is properly structured
        for agent_id, agent_comp in agents.items():
            assert agent_comp.id == agent_id
            assert agent_comp.type == "agent"
            assert agent_comp.validation is not None
            assert agent_comp.validation.valid is True

            # Check agent data structure
            agent_data = agent_comp.data
            assert agent_data["id"] == agent_id
            assert "agent_type" in agent_data
            assert "display_name" in agent_data
            assert "static_template" in agent_data
            assert "tool_sets" in agent_data
            assert "shared_components" in agent_data

    def test_agent_template_references(self, runtime_loader):
        """Test that agents have proper template references."""
        agents = runtime_loader.load_agents()

        for agent_id, agent_comp in agents.items():
            agent_data = agent_comp.data

            # Should have static template reference
            assert "static_template" in agent_data
            static_template = agent_data["static_template"]
            assert static_template.startswith("static/agents/")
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
        """Test that agents have proper configuration structure."""
        agents = runtime_loader.load_agents()

        for agent_id, agent_comp in agents.items():
            agent_data = agent_comp.data

            # Should have AI configuration
            assert "ai_config" in agent_data
            ai_config = agent_data["ai_config"]
            assert "temperature" in ai_config
            assert "model" in ai_config
            assert "provider" in ai_config

            # Should have tool sets
            assert "tool_sets" in agent_data
            tool_sets = agent_data["tool_sets"]
            assert isinstance(tool_sets, list)
            assert len(tool_sets) > 0

            # Should have capabilities
            assert "capabilities" in agent_data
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
        """Test agent-specific configuration details."""
        agents = runtime_loader.load_agents()

        # Test auth agent specifics
        auth_agent = agents["auth-agent"]
        auth_data = auth_agent.data
        assert auth_data["agent_type"] == "auth"
        assert auth_data["capabilities"]["can_access_secrets"] is True
        assert auth_data["capabilities"]["can_spawn_agents"] is False
        assert "security_standards" in auth_data["shared_components"]

        # Test janitor agent specifics
        janitor_agent = agents["janitor-agent"]
        janitor_data = janitor_agent.data
        assert janitor_data["agent_type"] == "janitor"
        assert janitor_data["capabilities"]["can_modify_runtime"] is True
        assert janitor_data["capabilities"]["can_access_secrets"] is False
        assert "filesystem" in janitor_data["tool_sets"]

        # Test root agent specifics
        root_agent = agents["root-agent"]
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

        # Should have loaded agents successfully
        assert "agents" in result
        assert len(result["agents"]) == 3

        # Other component types should be empty but present
        assert "tools" in result
        assert "knowledge" in result
        assert "templates" in result

        # Check that components are LoadedComponent objects
        for agent_id, agent_comp in result["agents"].items():
            assert hasattr(agent_comp, "id")
            assert hasattr(agent_comp, "type")
            assert hasattr(agent_comp, "data")
            assert hasattr(agent_comp, "validation")
            assert agent_comp.validation.valid is True

    def test_runtime_registry_integration(self, runtime_path):
        """Test integration with RuntimeRegistry."""
        # Load components
        loader = RuntimeLoader([runtime_path])
        result = loader.load_all()

        # Create registry
        registry = RuntimeRegistry()

        # Registry should be able to track loaded components
        assert registry is not None

        # Test that we can access the loaded components through loader
        assert len(loader.loaded_components) == 3

        # All loaded components should have proper structure
        for comp_id, comp in loader.loaded_components.items():
            assert comp.type == "agent"
            assert comp.validation.valid is True

    def test_schema_validation_with_warnings(self, runtime_loader):
        """Test that validation produces expected warnings."""
        agents = runtime_loader.load_agents()

        for agent_id, agent_comp in agents.items():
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
        agents = runtime_loader.load_agents()

        for agent_id, agent_comp in agents.items():
            # Should preserve source path
            assert "_source_path" in agent_comp.data
            source_path = agent_comp.data["_source_path"]
            assert "mindswarm-runtime/agents/system" in source_path
            assert agent_comp.path == Path(source_path)

            # Should preserve component type
            assert "_component_type" in agent_comp.data
            assert agent_comp.data["_component_type"] == "agent"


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
        assert result["agents"] == {}
        assert result["tools"] == {}
        assert result["knowledge"] == {}
        assert result["templates"] == {}

    def test_validator_with_no_schemas(self):
        """Test validator fallback when no runtime schemas found."""
        empty_path = Path("/tmp/empty_runtime")
        empty_path.mkdir(exist_ok=True)

        validator = ComponentValidator([empty_path])

        # Should fall back to default schemas
        assert "agent" in validator._schemas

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
            assert len(result["agents"]) == 3
            assert "auth-agent" in result["agents"]
            assert "janitor-agent" in result["agents"]
            assert "root-agent" in result["agents"]
