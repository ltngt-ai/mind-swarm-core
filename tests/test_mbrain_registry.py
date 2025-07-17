"""Tests for M-brain registry functionality."""

from pathlib import Path

from mind_swarm.agent.mbrain.mbrain_registry import MBrainConfig, MBrainRegistry


class TestMBrainRegistry:
    """Test M-brain registry functionality."""

    def test_registry_initialization(self):
        """Test registry can be initialized."""
        registry = MBrainRegistry()
        assert registry.list_configs() == {}

    def test_mbrain_config_creation(self):
        """Test creating an MBrainConfig from dictionary."""
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent",
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {"brain_role": "test"},
                }
            },
            "default_ai_config": {"model": "test/model", "provider": "test"},
        }

        config = MBrainConfig(config_dict, Path("test_source.yaml"))

        assert config.id == "test_agent"
        assert config.name == "Test Agent"
        assert config.starting_brain == "knowledge"
        assert "knowledge" in config.brains
        assert config.brains["knowledge"]["modules"] == [
            "mbrain_modules.knowledge_brain.KnowledgeBrainModule"
        ]

    def test_manual_config_registration(self):
        """Test manually registering a config."""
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
                    "static_memory": {},
                }
            },
            "default_ai_config": {"model": "test/model", "provider": "test"},
        }

        config = MBrainConfig(config_dict, Path("test.yaml"))
        registry._configs[config.id] = config

        assert "test_agent" in registry.list_configs()
        assert registry.list_configs()["test_agent"].name == "Test Agent"

    def test_get_config(self):
        """Test getting a config."""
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
                    "static_memory": {},
                }
            },
            "default_ai_config": {"model": "test/model", "provider": "test"},
        }

        config = MBrainConfig(config_dict, Path("test.yaml"))
        registry._configs[config.id] = config

        retrieved_config = registry.get_config("test_agent")
        assert retrieved_config is not None
        assert retrieved_config.name == "Test Agent"

        # Test non-existent agent type
        assert registry.get_config("nonexistent") is None

    def test_has_config(self):
        """Test checking if config exists."""
        registry = MBrainRegistry()

        # Initially empty
        assert not registry.has_config("test_agent")

        # Add a config
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent",
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {},
                }
            },
            "default_ai_config": {"model": "test/model", "provider": "test"},
        }

        config = MBrainConfig(config_dict, Path("test.yaml"))
        registry._configs[config.id] = config

        assert registry.has_config("test_agent")
        assert not registry.has_config("nonexistent")

    def test_list_configs(self):
        """Test listing configs."""
        registry = MBrainRegistry()

        # Initially empty
        assert registry.list_configs() == {}

        # Add a config
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent",
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {},
                }
            },
            "default_ai_config": {"model": "test/model", "provider": "test"},
        }

        config = MBrainConfig(config_dict, Path("test.yaml"))
        registry._configs[config.id] = config

        configs = registry.list_configs()
        assert len(configs) == 1
        assert "test_agent" in configs
        assert configs["test_agent"].name == "Test Agent"

    def test_get_brain_config(self):
        """Test getting brain configuration."""
        config_dict = {
            "id": "test_agent",
            "name": "Test Agent",
            "description": "A test agent",
            "starting_brain": "knowledge",
            "brains": {
                "knowledge": {
                    "modules": ["mbrain_modules.knowledge_brain.KnowledgeBrainModule"],
                    "tool_sets": ["knowledge"],
                    "static_memory": {"brain_role": "test"},
                }
            },
            "default_ai_config": {"model": "test/model", "provider": "test"},
        }

        config = MBrainConfig(config_dict, Path("test.yaml"))

        brain_config = config.get_brain_config("knowledge")
        assert brain_config["modules"] == [
            "mbrain_modules.knowledge_brain.KnowledgeBrainModule"
        ]
        assert brain_config["static_memory"]["brain_role"] == "test"

        # Test non-existent brain
        try:
            config.get_brain_config("nonexistent")
            assert False, "Should have raised ValueError"
        except ValueError as e:
            assert "Brain 'nonexistent' not found" in str(e)
