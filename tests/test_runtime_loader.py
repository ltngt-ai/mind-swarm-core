"""Tests for runtime loader."""

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
import yaml

from mind_swarm.runtime import LoadedComponent, RuntimeLoader


class TestRuntimeLoader:
    """Test the runtime loader."""

    @pytest.fixture
    def temp_runtime_dir(self):
        """Create a temporary runtime directory structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            runtime_path = Path(tmpdir) / "test-runtime"
            runtime_path.mkdir()

            # Create component directories
            (runtime_path / "agents").mkdir()
            (runtime_path / "tools").mkdir()
            (runtime_path / "knowledge").mkdir()
            (runtime_path / "templates").mkdir()

            yield runtime_path

    @pytest.fixture
    def loader(self, temp_runtime_dir):
        """Create a loader instance with temp directory."""
        return RuntimeLoader([temp_runtime_dir])

    def create_test_agent_type(
        self, runtime_path: Path, agent_type_id: str
    ) -> dict[str, Any]:
        """Create a test agent type file."""
        agent_type_data = {
            "agent_type": agent_type_id,
            "name": f"Test {agent_type_id}",
            "description": f"A test agent type {agent_type_id}",
            "system_prompt": f"You are test agent {agent_type_id}. Help users with their tasks.",
            "tools": ["read_file", "write_file"],
            "metadata": {"author": "Test Suite", "version": "1.0.0"},
        }

        # Create in agent_types directory with YAML extension
        agent_type_file = runtime_path / "agent_types" / f"{agent_type_id}.yaml"
        agent_type_file.parent.mkdir(parents=True, exist_ok=True)
        with open(agent_type_file, "w") as f:
            yaml.dump(agent_type_data, f, default_flow_style=False)

        return agent_type_data

    def create_test_tool(self, runtime_path: Path, tool_name: str) -> dict[str, Any]:
        """Create a test tool file."""
        tool_data = {
            "name": tool_name,
            "description": f"Test tool {tool_name}",
            "parameters": {
                "$schema": "http://json-schema.org/draft-07/schema#",
                "type": "object",
                "properties": {"input": {"type": "string"}},
            },
            "category": "test",
            "implementation": f"test.tools.{tool_name}",
            "schema_version": "1.0.0",  # Add schema version
        }

        # Create in tools directory with YAML extension
        tool_file = runtime_path / "tools" / f"{tool_name}.yaml"
        tool_file.parent.mkdir(parents=True, exist_ok=True)
        with open(tool_file, "w") as f:
            yaml.dump(tool_data, f, default_flow_style=False)

        # Also create the Python implementation file to satisfy new tool requirements
        tool_py_file = runtime_path / "tools" / f"{tool_name}.py"
        tool_py_file.write_text(
            f'''
async def execute_async(input: str) -> str:
    """Test implementation for {tool_name}."""
    return f"{tool_name} processed: {{input}}"
'''
        )

        return tool_data

    def test_discover_runtime_data(self, loader, temp_runtime_dir):
        """Test discovering runtime components."""
        # Create test components
        self.create_test_agent_type(temp_runtime_dir, "agent1")
        self.create_test_agent_type(temp_runtime_dir, "agent2")
        self.create_test_tool(temp_runtime_dir, "tool1")

        # Discover
        discovered = loader.discover_runtime_data()

        assert discovered["summary"]["total"] == 3
        assert len(discovered["agent_types"]) == 2
        assert len(discovered["tools"]) == 1
        assert discovered["summary"]["by_type"]["agent_types"] == 2
        assert discovered["summary"]["by_type"]["tools"] == 1

    @pytest.mark.skip(
        reason="Python-only tool discovery not yet implemented (needs YAML config)"
    )
    def test_discover_python_modules(self, loader, temp_runtime_dir):
        """Test discovering Python module components."""
        # Create a Python tool file
        tool_file = temp_runtime_dir / "tools" / "python_tool.py"
        tool_file.write_text(
            """
class PythonTool:
    '''A Python-based tool.'''

    def execute(self, **kwargs):
        return "Python tool executed"
"""
        )

        discovered = loader.discover_runtime_data()

        # Should find the Python file
        python_tools = [t for t in discovered["tools"] if t.get("_is_python")]
        assert len(python_tools) == 1
        assert python_tools[0]["name"] == "python_tool"

    def test_load_agent_types(self, loader, temp_runtime_dir):
        """Test loading agent types."""
        # Create test agent types
        self.create_test_agent_type(temp_runtime_dir, "assistant")
        self.create_test_agent_type(temp_runtime_dir, "analyzer")

        # Load
        agent_types = loader.load_agent_types()

        assert len(agent_types) == 2
        assert "assistant" in agent_types
        assert "analyzer" in agent_types

        # Check loaded component
        assistant = agent_types["assistant"]
        assert isinstance(assistant, LoadedComponent)
        assert assistant.id == "assistant"
        assert assistant.type == "agent_type"
        assert assistant.validation is not None and assistant.validation.valid

    def test_load_invalid_agent_type(self, loader, temp_runtime_dir):
        """Test loading invalid agent type."""
        # Create invalid agent type (missing required fields)
        agent_type_file = temp_runtime_dir / "agent_types" / "invalid.yaml"
        agent_type_file.parent.mkdir(parents=True, exist_ok=True)
        with open(agent_type_file, "w") as f:
            yaml.dump({"name": "Invalid"}, f)

        # Load
        agent_types = loader.load_agent_types()

        # Invalid agent type should not be loaded
        assert "invalid" not in agent_types

    @pytest.mark.skip(
        reason="Tool loading requires runtime schema files - should be tested in runtime repo"
    )
    def test_load_tools(self, loader, temp_runtime_dir):
        """Test loading tools."""
        # Create test tools
        self.create_test_tool(temp_runtime_dir, "reader")
        self.create_test_tool(temp_runtime_dir, "writer")

        # Load
        tools = loader.load_tools()

        assert len(tools) == 2
        assert "reader" in tools
        assert "writer" in tools

        # Check loaded component
        reader = tools["reader"]
        assert reader.name == "reader"
        assert reader.type == "tool"
        assert reader.validation.valid

    @pytest.mark.skip(
        reason="Python-only tool loading not yet implemented (needs YAML config)"
    )
    def test_load_python_tool(self, loader, temp_runtime_dir):
        """Test loading Python tool module."""
        # Create Python tool
        tool_file = temp_runtime_dir / "tools" / "example_tool.py"
        tool_file.write_text(
            """
def execute(**kwargs):
    return {"result": "success"}
"""
        )

        # Load
        tools = loader.load_tools()

        # Should find and load the Python tool
        assert "example_tool" in tools
        example = tools["example_tool"]
        assert example.module is not None
        assert hasattr(example.module, "execute")

    @pytest.mark.skip(
        reason="Knowledge pack discovery not yet implemented (returns empty list)"
    )
    def test_load_knowledge(self, loader, temp_runtime_dir):
        """Test loading knowledge packs."""
        # Create knowledge pack
        knowledge_data = {
            "id": "test-knowledge",
            "name": "Test Knowledge",
            "content": {"facts": ["Fact 1", "Fact 2"], "rules": {"rule1": "Do this"}},
            "format": "json",
        }

        knowledge_file = temp_runtime_dir / "knowledge" / "test-knowledge.json"
        with open(knowledge_file, "w") as f:
            json.dump(knowledge_data, f)

        # Load
        knowledge = loader.load_knowledge()

        assert len(knowledge) == 1
        assert "test-knowledge" in knowledge
        assert knowledge["test-knowledge"].validation.valid

    @pytest.mark.skip(
        reason="Template discovery not yet implemented (returns empty list)"
    )
    def test_load_templates(self, loader, temp_runtime_dir):
        """Test loading templates."""
        # Create template
        template_data = {
            "id": "greeting",
            "name": "Greeting Template",
            "content": "Hello {name}!",
        }

        template_file = temp_runtime_dir / "templates" / "greeting.json"
        with open(template_file, "w") as f:
            json.dump(template_data, f)

        # Load
        templates = loader.load_templates()

        assert len(templates) == 1
        assert "greeting" in templates
        assert templates["greeting"].validation.valid

    def test_validate_runtime_data(self, loader, temp_runtime_dir):
        """Test validating all loaded data."""
        # Create mix of valid and invalid components
        self.create_test_agent_type(temp_runtime_dir, "valid-agent")

        # Invalid agent type
        invalid_file = temp_runtime_dir / "agent_types" / "invalid.yaml"
        invalid_file.parent.mkdir(parents=True, exist_ok=True)
        with open(invalid_file, "w") as f:
            yaml.dump({"name": "Invalid"}, f)

        # Load all
        loader.load_all()

        # Validate
        validation = loader.validate_runtime_data()

        assert validation["total_components"] >= 1
        assert validation["summary"]["valid"] >= 1
        assert "agent_type:valid-agent" in validation["validation_results"]

    def test_load_all(self, loader, temp_runtime_dir):
        """Test loading all components."""
        # Create various components
        self.create_test_agent_type(temp_runtime_dir, "agent1")
        self.create_test_tool(temp_runtime_dir, "tool1")

        template_file = temp_runtime_dir / "templates" / "template1.j2"
        template_file.parent.mkdir(parents=True, exist_ok=True)
        with open(template_file, "w") as f:
            f.write("Hello {{ name }}! This is template1.")

        # Load all
        results = loader.load_all()

        assert len(results) == 4  # agent_types, tools, knowledge, templates
        assert len(results["agent_types"]) == 1
        assert (
            len(results["tools"]) == 0
        )  # Tools require runtime schema, won't load in tests
        assert len(results["templates"]) == 1
        assert len(results["knowledge"]) == 0

    def test_get_component(self, loader, temp_runtime_dir):
        """Test getting specific component."""
        # Create and load
        self.create_test_agent_type(temp_runtime_dir, "test-agent")
        loader.load_agent_types()

        # Get component
        component = loader.get_component("agent_type:test-agent")
        assert component is not None
        assert component.id == "test-agent"

        # Get non-existent
        assert loader.get_component("agent_type:nonexistent") is None

    def test_multiple_runtime_paths(self):
        """Test loader with multiple runtime paths."""
        with (
            tempfile.TemporaryDirectory() as tmpdir1,
            tempfile.TemporaryDirectory() as tmpdir2,
        ):
            # Create two runtime directories
            runtime1 = Path(tmpdir1) / "runtime1"
            runtime2 = Path(tmpdir2) / "runtime2"

            for path in [runtime1, runtime2]:
                path.mkdir()
                (path / "agent_types").mkdir()

            # Create agent type in each
            for i, path in enumerate([runtime1, runtime2], 1):
                agent_type_file = path / "agent_types" / f"agent{i}.yaml"
                with open(agent_type_file, "w") as f:
                    yaml.dump(
                        {
                            "agent_type": f"agent{i}",
                            "name": f"Agent {i}",
                            "description": f"From runtime {i}",
                            "system_prompt": f"You are agent {i}",
                        },
                        f,
                    )

            # Load from both paths
            loader = RuntimeLoader([runtime1, runtime2])
            discovered = loader.discover_runtime_data()

            assert discovered["summary"]["total"] == 2
            assert discovered["summary"]["by_repository"]["runtime1"] == 1
            assert discovered["summary"]["by_repository"]["runtime2"] == 1
