"""Tests for runtime component validator."""

import pytest
from mindswarm.runtime import ComponentValidator, ValidationResult


class TestComponentValidator:
    """Test the component validator."""
    
    @pytest.fixture
    def validator(self):
        """Create a validator instance."""
        return ComponentValidator()
    
    def test_validate_valid_agent(self, validator):
        """Test validating a valid agent."""
        agent_data = {
            "id": "test-agent",
            "name": "Test Agent",
            "description": "A test agent",
            "system_prompt": "You are a helpful test agent that assists with various tasks.",
            "tools": ["read_file", "write_file"],
            "metadata": {
                "author": "Test Author",
                "version": "1.0.0"
            }
        }
        
        result = validator.validate_component(agent_data, "agent")
        
        assert result.valid
        assert len(result.errors) == 0
        assert len(result.warnings) == 0
        assert result.component_type == "agent"
        assert result.component_id == "test-agent"
    
    def test_validate_agent_missing_required(self, validator):
        """Test validating an agent missing required fields."""
        agent_data = {
            "id": "test-agent",
            "name": "Test Agent"
            # Missing description and system_prompt
        }
        
        result = validator.validate_component(agent_data, "agent")
        
        assert not result.valid
        assert len(result.errors) > 0
        assert "required" in result.errors[0].lower()
    
    def test_validate_agent_warnings(self, validator):
        """Test agent validation warnings."""
        agent_data = {
            "id": "test-agent",
            "name": "Test Agent",
            "description": "A test agent",
            "system_prompt": "Short prompt",  # Too short
            "tools": [],  # No tools
            "metadata": {}  # Missing author
        }
        
        result = validator.validate_component(agent_data, "agent")
        
        assert result.valid  # Still valid, just has warnings
        assert len(result.warnings) >= 3  # Short prompt, no tools, no author
    
    def test_validate_valid_tool(self, validator):
        """Test validating a valid tool."""
        tool_data = {
            "name": "read_file",
            "description": "Read contents of a file",
            "parameters": {
                "$schema": "http://json-schema.org/draft-07/schema#",
                "type": "object",
                "properties": {
                    "path": {"type": "string"}
                },
                "required": ["path"]
            },
            "category": "filesystem",
            "implementation": "mindswarm.tools.filesystem.read_file"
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
                "properties": {
                    "path": {"type": "string"}
                }
            }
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
                {"name": "place", "type": "string", "required": True}
            ]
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
                {"name": "unused", "type": "string", "required": False}
            ]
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
                "examples": {"hello_world": "print('Hello, World!')"}
            },
            "format": "json",
            "tags": ["python", "programming", "basics"]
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
            "format": "json"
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
                "id": "agent1",
                "name": "Agent 1",
                "description": "First agent",
                "system_prompt": "You are agent 1"
            },
            {
                "id": "agent2",
                "name": "Agent 2",
                "description": "Second agent",
                "system_prompt": "You are agent 2 with a longer and more detailed prompt"
            }
        ]
        
        results = validator.validate_batch(components, "agent")
        
        assert len(results) == 2
        assert "agent1" in results
        assert "agent2" in results
        assert results["agent1"].valid
        assert results["agent2"].valid
    
    def test_invalid_id_pattern(self, validator):
        """Test component with invalid ID pattern."""
        agent_data = {
            "id": "test agent!",  # Invalid characters
            "name": "Test Agent",
            "description": "A test agent",
            "system_prompt": "Test prompt"
        }
        
        result = validator.validate_component(agent_data, "agent")
        
        assert not result.valid
        # Check for validation error message
        assert len(result.errors) > 0
        # The error might mention "pattern" or "does not match" or "invalid"
        error_text = " ".join(result.errors).lower()
        assert any(keyword in error_text for keyword in ["pattern", "match", "invalid"])