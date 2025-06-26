"""Tests for runtime registry."""

import pytest
from mindswarm.runtime import RuntimeRegistry
from mindswarm.core.exceptions import ComponentError


class TestRuntimeRegistry:
    """Test the runtime registry."""
    
    @pytest.fixture
    def registry(self):
        """Create a registry instance."""
        return RuntimeRegistry()
    
    def test_register_component(self, registry):
        """Test registering a component."""
        component_id = registry.register_component(
            component_type="agent",
            component_id="test-agent",
            component_data={"name": "Test Agent", "config": {}},
            version="1.0.0",
            metadata={"author": "test"}
        )
        
        assert component_id == "agent:test-agent"
        assert registry.get_component(component_id) is not None
    
    def test_register_duplicate_component(self, registry):
        """Test registering duplicate component."""
        registry.register_component(
            component_type="agent",
            component_id="test-agent",
            component_data={"name": "Test Agent"}
        )
        
        with pytest.raises(ComponentError) as exc_info:
            registry.register_component(
                component_type="agent",
                component_id="test-agent",
                component_data={"name": "Test Agent 2"}
            )
        
        assert "already registered" in str(exc_info.value).lower()
    
    def test_register_with_dependencies(self, registry):
        """Test registering component with dependencies."""
        # Register dependency first
        dep_id = registry.register_component(
            component_type="tool",
            component_id="file-reader",
            component_data={"name": "File Reader"}
        )
        
        # Register component with dependency
        comp_id = registry.register_component(
            component_type="agent",
            component_id="reader-agent",
            component_data={"name": "Reader Agent"},
            dependencies=[dep_id]
        )
        
        assert comp_id == "agent:reader-agent"
        deps = registry.get_component_dependencies(comp_id)
        assert dep_id in deps
    
    def test_register_missing_dependency(self, registry):
        """Test registering with missing dependency."""
        with pytest.raises(ComponentError) as exc_info:
            registry.register_component(
                component_type="agent",
                component_id="test-agent",
                component_data={"name": "Test Agent"},
                dependencies=["tool:nonexistent"]
            )
        
        assert "dependency not found" in str(exc_info.value).lower()
    
    def test_unregister_component(self, registry):
        """Test unregistering a component."""
        comp_id = registry.register_component(
            component_type="agent",
            component_id="test-agent",
            component_data={"name": "Test Agent"}
        )
        
        assert registry.unregister_component(comp_id)
        assert registry.get_component(comp_id) is None
    
    def test_unregister_nonexistent(self, registry):
        """Test unregistering nonexistent component."""
        assert not registry.unregister_component("agent:nonexistent")
    
    def test_unregister_with_dependents(self, registry):
        """Test unregistering component with dependents."""
        # Register base component
        base_id = registry.register_component(
            component_type="tool",
            component_id="base-tool",
            component_data={"name": "Base Tool"}
        )
        
        # Register dependent
        registry.register_component(
            component_type="agent",
            component_id="dependent-agent",
            component_data={"name": "Dependent Agent"},
            dependencies=[base_id]
        )
        
        # Try to unregister base (should fail)
        with pytest.raises(ComponentError) as exc_info:
            registry.unregister_component(base_id)
        
        # Check that the error mentions dependents
        error_msg = str(exc_info.value).lower()
        assert "dependent" in error_msg  # Will match "dependents" or "dependent"
    
    def test_get_component_data(self, registry):
        """Test getting component data."""
        data = {"name": "Test Agent", "config": {"key": "value"}}
        comp_id = registry.register_component(
            component_type="agent",
            component_id="test-agent",
            component_data=data
        )
        
        retrieved = registry.get_component_data(comp_id)
        assert retrieved == data
        assert registry.get_component_data("nonexistent") is None
    
    def test_get_component_module(self, registry):
        """Test getting component module."""
        module = object()  # Mock module
        comp_id = registry.register_component(
            component_type="tool",
            component_id="test-tool",
            component_data={"name": "Test Tool"},
            module=module
        )
        
        assert registry.get_component_module(comp_id) is module
        assert registry.get_component_module("nonexistent") is None
    
    def test_list_components(self, registry):
        """Test listing components."""
        # Register multiple components
        registry.register_component("agent", "agent1", {"name": "Agent 1"})
        registry.register_component("agent", "agent2", {"name": "Agent 2"})
        registry.register_component("tool", "tool1", {"name": "Tool 1"})
        
        # List all
        all_components = registry.list_components()
        assert len(all_components) == 3
        
        # List by type
        agents = registry.list_components(component_type="agent")
        assert len(agents) == 2
        assert all(c.type == "agent" for c in agents)
        
        tools = registry.list_components(component_type="tool")
        assert len(tools) == 1
        assert tools[0].type == "tool"
    
    def test_list_components_with_pattern(self, registry):
        """Test listing components with name pattern."""
        registry.register_component("agent", "reader-agent", {"name": "Reader"})
        registry.register_component("agent", "writer-agent", {"name": "Writer"})
        registry.register_component("agent", "processor", {"name": "Processor"})
        
        # Search by pattern
        reader_components = registry.list_components(name_pattern="reader")
        assert len(reader_components) == 1
        assert reader_components[0].name == "reader-agent"
        
        agent_components = registry.list_components(name_pattern="agent")
        assert len(agent_components) == 2
    
    def test_get_dependencies_recursive(self, registry):
        """Test getting recursive dependencies."""
        # Create dependency chain: A -> B -> C
        c_id = registry.register_component("tool", "tool-c", {"name": "C"})
        b_id = registry.register_component("tool", "tool-b", {"name": "B"}, dependencies=[c_id])
        a_id = registry.register_component("agent", "agent-a", {"name": "A"}, dependencies=[b_id])
        
        # Non-recursive
        direct_deps = registry.get_component_dependencies(a_id, recursive=False)
        assert direct_deps == [b_id]
        
        # Recursive
        all_deps = registry.get_component_dependencies(a_id, recursive=True)
        assert set(all_deps) == {b_id, c_id}
    
    def test_get_dependents_recursive(self, registry):
        """Test getting recursive dependents."""
        # Create dependency chain: A -> B -> C
        c_id = registry.register_component("tool", "tool-c", {"name": "C"})
        b_id = registry.register_component("tool", "tool-b", {"name": "B"}, dependencies=[c_id])
        a_id = registry.register_component("agent", "agent-a", {"name": "A"}, dependencies=[b_id])
        
        # Non-recursive dependents of C
        direct_deps = registry.get_component_dependents(c_id, recursive=False)
        assert direct_deps == [b_id]
        
        # Recursive dependents of C
        all_deps = registry.get_component_dependents(c_id, recursive=True)
        assert set(all_deps) == {a_id, b_id}
    
    def test_validate_dependencies(self, registry):
        """Test dependency validation."""
        # Register component with non-existent dependency
        # (This would normally fail, but we're testing validation)
        from mindswarm.runtime.registry import ComponentRegistration
        registration = ComponentRegistration(
            id="agent:test",
            type="agent",
            name="test",
            version="1.0.0",
            data={},
            dependencies=["tool:missing"]
        )
        registry._components["agent:test"] = registration
        
        missing = registry.validate_dependencies()
        assert "agent:test" in missing
        assert "tool:missing" in missing["agent:test"]
    
    def test_get_load_order(self, registry):
        """Test topological sort for load order."""
        # Create components with dependencies
        a_id = registry.register_component("tool", "a", {"name": "A"})
        b_id = registry.register_component("tool", "b", {"name": "B"}, dependencies=[a_id])
        c_id = registry.register_component("tool", "c", {"name": "C"}, dependencies=[a_id])
        d_id = registry.register_component("agent", "d", {"name": "D"}, dependencies=[b_id, c_id])
        
        # Get load order
        order = registry.get_load_order([d_id, b_id])
        
        # A must come before B and D
        assert order.index(a_id) < order.index(b_id)
        assert order.index(a_id) < order.index(d_id)
        assert order.index(b_id) < order.index(d_id)
    
    def test_circular_dependency_detection(self, registry):
        """Test circular dependency detection."""
        # Create A and B
        a_id = registry.register_component("tool", "a", {"name": "A"})
        b_id = registry.register_component("tool", "b", {"name": "B"}, dependencies=[a_id])
        
        # Manually add circular dependency (normally prevented)
        registry._components[a_id].dependencies.append(b_id)
        
        with pytest.raises(ComponentError) as exc_info:
            registry.get_load_order([a_id, b_id])
        
        assert "circular dependency" in str(exc_info.value).lower()
    
    def test_get_statistics(self, registry):
        """Test getting registry statistics."""
        # Register some components
        registry.register_component("agent", "agent1", {"name": "Agent 1"})
        registry.register_component("agent", "agent2", {"name": "Agent 2"})
        registry.register_component("tool", "tool1", {"name": "Tool 1"})
        
        # Unregister one
        registry.unregister_component("agent:agent1")
        
        # Get stats
        stats = registry.get_statistics()
        
        assert stats["registered"] == 3
        assert stats["unregistered"] == 1
        assert stats["total_components"] == 2
        assert stats["by_type"]["agent"] == 1
        assert stats["by_type"]["tool"] == 1
    
    def test_clear_registry(self, registry):
        """Test clearing the registry."""
        # Add components
        registry.register_component("agent", "test", {"name": "Test"})
        assert len(registry.list_components()) > 0
        
        # Clear
        registry.clear()
        assert len(registry.list_components()) == 0
        assert registry.get_component("agent:test") is None