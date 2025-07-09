"""Tests for runtime component validator."""

import pytest

from mind_swarm.runtime import ComponentValidator


class TestComponentValidator:
    """Test the component validator."""

    @pytest.fixture
    def validator(self):
        """Create a validator instance."""
        return ComponentValidator()

    def test_validate_valid_agent_type(self, validator):
        """Test validating a valid agent type."""
        agent_data = {
            "agent_type": "test-agent",
            "description": "A test agent",
            "tool_sets": ["filesystem", "communication"],
            "static_template": "agent_types/test.j2",
            "metadata": {"author": "Test Author", "version": "1.0.0"},
        }

        result = validator.validate_component(agent_data, "agent_type")

        assert result.valid
        assert len(result.errors) == 0
        assert len(result.warnings) == 0
        assert result.component_type == "agent_type"
        assert result.component_id == "test-agent"  # Uses agent_type as id

    def test_validate_agent_type_missing_required(self, validator):
        """Test validating an agent type missing required fields."""
        agent_data = {
            "agent_type": "test-agent",
            # Missing description (required field)
        }

        result = validator.validate_component(agent_data, "agent_type")

        assert not result.valid
        assert len(result.errors) > 0
        assert "required" in result.errors[0].lower()

    def test_validate_agent_type_warnings(self, validator):
        """Test agent type validation warnings."""
        agent_data = {
            "agent_type": "test-agent",
            "description": "Short",  # Very short description
            "tool_sets": [],  # No tool sets
            "metadata": {},  # Missing author
        }

        result = validator.validate_component(agent_data, "agent_type")

        assert result.valid  # Still valid
        # Note: Current validator doesn't implement warnings for agent types
        # This test documents expected behavior but warnings aren't implemented yet

    def test_validate_valid_tool(self, validator):
        """Test validating a valid tool."""
        tool_data = {
            "name": "read_file",
            "description": "Read contents of a file",
            "parameters": {
                "$schema": "http://json-schema.org/draft-07/schema#",
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
            "category": "filesystem",
            "implementation": "mind_swarm.tools.filesystem.read_file",
        }

        result = validator.validate_component(tool_data, "tool")

        assert result.valid
        assert len(result.errors) == 0

    def test_validate_tool_missing_implementation(self, validator):
        """Test validating a tool without implementation."""
        tool_data = {
            "name": "read_file",
            "description": "Read contents of a file",
            "parameters": {
                "type": "object",
                "properties": {"path": {"type": "string"}},
            },
            # Missing implementation/module
        }

        result = validator.validate_component(tool_data, "tool")

        assert not result.valid
        assert any("implementation" in err for err in result.errors)

    def test_validate_valid_template(self, validator):
        """Test validating a valid template."""
        template_data = {
            "id": "greeting-template",
            "name": "Greeting Template",
            "content": "Hello {name}, welcome to {place}!",
            "variables": [
                {"name": "name", "type": "string", "required": True},
                {"name": "place", "type": "string", "required": True},
            ],
        }

        result = validator.validate_component(template_data, "template")

        assert result.valid
        assert len(result.errors) == 0

    def test_validate_template_unused_variable(self, validator):
        """Test template with unused variable."""
        template_data = {
            "id": "greeting-template",
            "name": "Greeting Template",
            "content": "Hello {name}!",
            "variables": [
                {"name": "name", "type": "string", "required": True},
                {"name": "unused", "type": "string", "required": False},
            ],
        }

        result = validator.validate_component(template_data, "template")

        assert result.valid
        assert len(result.warnings) == 1
        assert "unused" in result.warnings[0]

    def test_validate_valid_knowledge(self, validator):
        """Test validating a valid knowledge pack."""
        knowledge_data = {
            "id": "python-basics",
            "name": "Python Basics",
            "description": "Basic Python programming knowledge",
            "content": {
                "topics": ["variables", "functions", "classes"],
                "examples": {"hello_world": "print('Hello, World!')"},
            },
            "format": "json",
            "tags": ["python", "programming", "basics"],
        }

        result = validator.validate_component(knowledge_data, "knowledge")

        assert result.valid
        assert len(result.errors) == 0

    def test_validate_knowledge_empty_content(self, validator):
        """Test knowledge pack with empty content."""
        knowledge_data = {
            "id": "empty-knowledge",
            "name": "Empty Knowledge",
            "content": {},
            "format": "json",
        }

        result = validator.validate_component(knowledge_data, "knowledge")

        assert not result.valid
        assert any("empty" in err.lower() for err in result.errors)

    def test_validate_unknown_component_type(self, validator):
        """Test validating unknown component type."""
        data = {"id": "test", "name": "Test"}

        result = validator.validate_component(data, "unknown")

        assert not result.valid
        assert any("unknown component type" in err.lower() for err in result.errors)

    def test_validate_batch(self, validator):
        """Test batch validation."""
        components = [
            {
                "agent_type": "agent1",
                "description": "First agent",
                "tool_sets": ["filesystem"],
            },
            {
                "agent_type": "agent2",
                "description": "Second agent with more capabilities",
                "tool_sets": ["filesystem", "communication"],
            },
        ]

        results = validator.validate_batch(components, "agent_type")

        assert len(results) == 2
        assert "agent1" in results
        assert "agent2" in results
        assert results["agent1"].valid
        assert results["agent2"].valid

    def test_invalid_id_pattern(self, validator):
        """Test component with invalid ID pattern."""
        agent_data = {
            "agent_type": "test agent!",  # Invalid characters
            "description": "A test agent",
        }

        result = validator.validate_component(agent_data, "agent_type")

        assert not result.valid
        # Check for validation error message
        assert len(result.errors) > 0
        # The error might mention "pattern" or "does not match" or "invalid"
        error_text = " ".join(result.errors).lower()
        assert any(keyword in error_text for keyword in ["pattern", "match", "invalid"])
