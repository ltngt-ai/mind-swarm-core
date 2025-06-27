"""
Component discovery infrastructure.

This module will implement the component discovery system
as defined in Phase 3.1 (Issue #322).
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List

import yaml

from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class ComponentDiscovery:
    """
    Component discovery system for runtime repositories.

    This is a placeholder implementation that will be completed
    in Phase 3.1 - Implement Runtime Component Discovery.
    """

    def __init__(self, runtime_paths: List[Path]) -> None:
        """Initialize component discovery with runtime paths."""
        self.runtime_paths = [Path(p) for p in runtime_paths]
        logger.info(
            "Component discovery initialized",
            runtime_paths=[str(p) for p in self.runtime_paths]
        )

    def discover_all_components(self) -> Dict[str, Any]:
        """Discover all components across all runtime repositories."""
        # Placeholder - will be implemented in Issue #322
        logger.info("Starting component discovery")
        return {
            "agents": self.discover_agents(),
            "tools": self.discover_tools(),
            "knowledge": self.discover_knowledge(),
            "templates": self.discover_templates()
        }

    def discover_agents(self) -> List[Dict[str, Any]]:
        """Discover agent type definitions."""
        agents = []
        for runtime_path in self.runtime_paths:
            agent_types_dir = runtime_path / "agent_types"
            if agent_types_dir.exists():
                for yaml_file in agent_types_dir.glob("**/*.yaml"):
                    # Skip schema files
                    if yaml_file.name == "schema.yaml":
                        continue
                        
                    try:
                        with open(yaml_file, 'r', encoding='utf-8') as f:
                            agent_data = yaml.safe_load(f)
                        
                        # Add metadata about the source
                        agent_data['_source_path'] = str(yaml_file)
                        agent_data['_component_type'] = 'agent'
                        agents.append(agent_data)
                        
                    except Exception as e:
                        logger.warning(f"Failed to load agent from {yaml_file}: {e}")
        
        return agents

    def discover_tools(self) -> List[Dict[str, Any]]:
        """Discover tool implementations."""
        tools = []
        for runtime_path in self.runtime_paths:
            tools_dir = runtime_path / "tools"
            if tools_dir.exists():
                # Discover tools recursively in all subdirectories
                for yaml_file in tools_dir.glob("**/*.yaml"):
                    # Skip schema files
                    if yaml_file.name == "schema.yaml":
                        continue
                        
                    try:
                        with open(yaml_file, 'r', encoding='utf-8') as f:
                            tool_data = yaml.safe_load(f)
                        
                        # Add metadata about the source
                        tool_data['_source_path'] = str(yaml_file)
                        tool_data['_component_type'] = 'tool'
                        
                        # Try to find corresponding Python file
                        python_file = yaml_file.with_suffix('.py')
                        if python_file.exists():
                            tool_data['_python_path'] = str(python_file)
                            tool_data['_has_implementation'] = True
                        else:
                            tool_data['_has_implementation'] = False
                            
                        tools.append(tool_data)
                        
                    except Exception as e:
                        logger.warning(f"Failed to load tool from {yaml_file}: {e}")
        
        logger.info(f"Discovered {len(tools)} tools from runtime repositories")
        return tools

    def discover_knowledge(self) -> List[Dict[str, Any]]:
        """Discover knowledge packs."""
        # Placeholder - will be implemented in Issue #322
        return []

    def discover_templates(self) -> List[Dict[str, Any]]:
        """Discover templates."""
        # Placeholder - will be implemented in Issue #322
        return []
