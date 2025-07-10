"""Tests for M-brain registry functionality."""

import pytest
from pathlib import Path
from mind_swarm.agent.mbrain.mbrain_registry import MBrainRegistry


class TestMBrainRegistry:
    """Test M-brain registry functionality."""

    def test_registry_initialization(self):
        """Test registry can be initialized."""
        registry = MBrainRegistry()
        assert registry.agent_types == {}

    def test_load_agent_type_from_dict(self):
        """Test loading agent type from dictionary."""
        registry = MBrainRegistry()
        
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent",
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {"brain_role": "test"}
                }
            },
            "default_ai_config": {
                "model": "test/model",
                "provider": "test"
            }
        }
        
        config = registry._load_agent_type_from_dict(config_dict, "test_source")
        
        assert config.id == "test_agent"
        assert config.name == "Test Agent"
        assert config.starting_brain == "knowledge"
        assert "knowledge" in config.brains
        assert config.brains["knowledge"]["modules"] == ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"]

    def test_register_agent_type(self):
        """Test registering an agent type."""
        registry = MBrainRegistry()
        
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent", 
            "description": "A test agent",
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {}
                }
            },
            "default_ai_config": {
                "model": "test/model",
                "provider": "test"
            }
        }
        
        config = registry._load_agent_type_from_dict(config_dict, "test")
        registry.register_agent_type("test_agent", config)
        
        assert "test_agent" in registry.agent_types
        assert registry.agent_types["test_agent"].name == "Test Agent"

    def test_get_agent_type(self):
        """Test getting an agent type."""
        registry = MBrainRegistry()
        
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent", 
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {}
                }
            },
            "default_ai_config": {
                "model": "test/model",
                "provider": "test"
            }
        }
        
        config = registry._load_agent_type_from_dict(config_dict, "test")
        registry.register_agent_type("test_agent", config)
        
        retrieved_config = registry.get_agent_type("test_agent")
        assert retrieved_config is not None
        assert retrieved_config.name == "Test Agent"
        
        # Test non-existent agent type
        assert registry.get_agent_type("nonexistent") is None

    def test_list_agent_types(self):
        """Test listing agent types."""
        registry = MBrainRegistry()
        
        # Initially empty
        assert registry.list_agent_types() == []
        
        # Add a type
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent",
            "starting_brain": "knowledge", 
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {}
                }
            },
            "default_ai_config": {
                "model": "test/model",
                "provider": "test"
            }
        }
        
        config = registry._load_agent_type_from_dict(config_dict, "test")
        registry.register_agent_type("test_agent", config)
        
        types = registry.list_agent_types()
        assert len(types) == 1
        assert types[0] == "test_agent"