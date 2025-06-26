"""
Pytest configuration and shared fixtures for MindSwarm Core tests.
"""

import pytest
from pathlib import Path
from typing import Generator, Dict, Any

from mindswarm.core.logging import setup_logging
from mindswarm.runtime import RuntimeLoader, RuntimeRegistry


@pytest.fixture(scope="session", autouse=True)
def setup_test_logging() -> None:
    """Set up logging for tests."""
    setup_logging(level="DEBUG", structured=False)


@pytest.fixture
def temp_runtime_dir(tmp_path: Path) -> Generator[Path, None, None]:
    """Create a temporary runtime directory for testing."""
    runtime_dir = tmp_path / "runtime"
    runtime_dir.mkdir()
    
    # Create basic structure
    (runtime_dir / "agents").mkdir()
    (runtime_dir / "tools").mkdir()
    (runtime_dir / "knowledge").mkdir()
    (runtime_dir / "templates").mkdir()
    (runtime_dir / "configs").mkdir()
    
    yield runtime_dir


@pytest.fixture
def runtime_loader(temp_runtime_dir: Path) -> RuntimeLoader:
    """Create a runtime loader for testing."""
    return RuntimeLoader([temp_runtime_dir])


@pytest.fixture
def runtime_registry() -> RuntimeRegistry:
    """Create a runtime registry for testing."""
    return RuntimeRegistry()


@pytest.fixture
def sample_agent_config() -> Dict[str, Any]:
    """Sample agent configuration for testing."""
    return {
        "id": "test-agent",
        "name": "Test Agent",
        "type": "system",
        "description": "A test agent",
        "tools": ["test-tool"],
        "prompts": {
            "system": "You are a test agent."
        }
    }


@pytest.fixture
def sample_tool_config() -> Dict[str, Any]:
    """Sample tool configuration for testing."""
    return {
        "id": "test-tool", 
        "name": "Test Tool",
        "category": "testing",
        "description": "A test tool",
        "implementation": "test_tool.py"
    }