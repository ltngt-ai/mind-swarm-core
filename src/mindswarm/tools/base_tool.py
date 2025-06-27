"""
Base class for all MindSwarm tools.

This module provides the abstract base class that all tools must extend.
It defines the standard interface for tool execution and metadata.
"""

import asyncio
import os
import yaml
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Dict, Any, List, Optional, Union, Type, TypeVar

from mindswarm.tools.tool_context import ToolContext

T = TypeVar('T')


class BaseTool(ABC):
    """
    Abstract base class for all tools in the MindSwarm project.
    
    All tools must implement the required properties and methods defined here
    to ensure consistent behavior across the system.
    
    ## Tool Context System
    
    Tools receive an execution context (like environment variables) that provides:
    - Agent identity and metadata
    - User session information  
    - Current workspace/project context
    - Mail context when processing messages
    
    This context is automatically injected and available to all tools without
    requiring explicit parameters. Tools can access it via self.context.
    
    ## YAML-Based Configuration
    
    All tools use YAML files for their metadata (description, AI prompts, etc).
    This enables hot-reloading of tool configurations without code changes.
    """
    
    def __init__(self):
        """Initialize the tool."""
        self._context: Optional[ToolContext] = None
        self._yaml_metadata: Optional[Dict[str, Any]] = None
        self._yaml_path: Optional[Path] = None
        self._load_yaml_metadata()
        self._register_hot_reload()

    @property
    def context(self) -> Optional[ToolContext]:
        """
        Get the current execution context.
        
        The ToolContext provides:
        - Agent identity and metadata
        - User session information
        - Current workspace/project context
        - Direct access to all core services
        
        Returns:
            ToolContext instance or None
        """
        return self._context

    def set_context(self, context: Union[Dict[str, Any], ToolContext]) -> None:
        """
        Set the execution context for this tool.
        
        This is typically called by the execution framework before
        invoking the tool.
        
        Args:
            context: Either a ToolContext instance or a dict to convert
        """
        if isinstance(context, ToolContext):
            self._context = context
        elif context:
            # Convert dict to ToolContext
            self._context = ToolContext.from_agent_context(context)
        else:
            self._context = None

    def get_service(self, service_type: Type[T]) -> Optional[T]:
        """
        Get a service from the registry.
        
        Args:
            service_type: The type of service to retrieve
            
        Returns:
            The service instance or None if not available
        """
        if self._context:
            from mindswarm.services.service_registry import get_service_registry
            return get_service_registry().get(service_type)
        return None

    def require_service(self, service_type: Type[T]) -> T:
        """
        Get a required service, raise if not available.
        
        Args:
            service_type: The type of service to retrieve
            
        Returns:
            The service instance
            
        Raises:
            ValueError: If service is not available
        """
        service = self.get_service(service_type)
        if service is None:
            raise ValueError(
                f"Tool {self.name} requires {service_type.__name__} "
                f"but it's not available. Ensure services are properly "
                f"registered during server initialization."
            )
        return service

    def _get_yaml_path(self) -> Optional[Path]:
        """
        Get the YAML file path for this tool.
        Looks in runtime repositories for tool configurations.
        """
        # Get tool name
        tool_name = self._get_tool_name()
        
        # Get runtime paths from environment or defaults
        runtime_paths_str = os.environ.get("MINDSWARM_RUNTIME_PATHS", "")
        if runtime_paths_str:
            runtime_paths = [Path(p.strip()) for p in runtime_paths_str.split(":") if p.strip()]
        else:
            # Default to mindswarm-runtime directory
            runtime_paths = [Path.home() / "projects" / "mindswarm-runtime"]
        
        # Extract subdirectory from module path
        module_parts = self.__module__.split('.')
        subdirs = []
        if len(module_parts) > 2 and module_parts[0] == 'mindswarm' and module_parts[1] == 'tools':
            # Skip 'mindswarm.tools' and the last part (module name)
            subdirs = module_parts[2:-1]
        elif len(module_parts) > 1 and module_parts[0] == 'tools':
            # For runtime tools that start with 'tools.'
            # Skip 'tools' and the last part (module name)
            subdirs = module_parts[1:-1]
        
        # Search for YAML file in runtime paths
        for runtime_path in runtime_paths:
            yaml_dir = runtime_path / "tools"
            for subdir in subdirs:
                yaml_dir = yaml_dir / subdir
            
            yaml_path = yaml_dir / f"{tool_name}.yaml"
            if yaml_path.exists():
                return yaml_path
        
        return None
        
    def _get_tool_name(self) -> str:
        """
        Get the tool name, either from class or hardcoded.
        This is needed before the property is fully initialized.
        """
        # Try to extract from class name
        class_name = self.__class__.__name__
        if class_name.endswith('Tool'):
            # Convert CamelCase to snake_case
            import re
            name = re.sub('(.)([A-Z][a-z]+)', r'\1_\2', class_name[:-4])
            name = re.sub('([a-z0-9])([A-Z])', r'\1_\2', name).lower()
            return name
        return class_name.lower()
        
    def _load_yaml_metadata(self) -> None:
        """Load metadata from YAML file if it exists."""
        try:
            # Determine YAML path
            self._yaml_path = self._get_yaml_path()
            
            if self._yaml_path and self._yaml_path.exists():
                with open(self._yaml_path, 'r', encoding='utf-8') as f:
                    self._yaml_metadata = yaml.safe_load(f)
                from mindswarm.core.logging import get_logger
                logger = get_logger(__name__)
                logger.debug(f"Loaded YAML metadata for {self._get_tool_name()} from {self._yaml_path}")
            else:
                # In test environment, provide minimal defaults to prevent errors
                if os.environ.get("MINDSWARM_ENV", "").lower() == "test":
                    self._yaml_metadata = {
                        'description': f'Test description for {self._get_tool_name()}',
                        'ai_prompt': f'Test prompt for {self._get_tool_name()}',
                        'category': 'test',
                        'tags': ['test']
                    }
                    
        except Exception as e:
            from mindswarm.core.logging import get_logger
            logger = get_logger(__name__)
            logger.debug(f"Could not load YAML metadata for {self._get_tool_name()}: {e}")
            
    def _register_hot_reload(self) -> None:
        """Register for hot-reload notifications if in development mode."""
        try:
            # Check if we're in development mode
            if os.environ.get("MINDSWARM_ENV", "").lower() not in ["development", "dev"]:
                return
                
            # Only register if we have a YAML file
            if not self._yaml_path or not self._yaml_path.exists():
                return
                
            # Get the hot reload system from runtime
            from mindswarm.runtime.hot_reload import get_hot_reload_system
            hot_reloader = get_hot_reload_system()
            
            if hot_reloader:
                # Register for changes to our YAML file
                hot_reloader.watch_file(
                    str(self._yaml_path),
                    self._on_yaml_changed
                )
                
                from mindswarm.core.logging import get_logger
                logger = get_logger(__name__)
                logger.info(f"🔥 Tool {self._get_tool_name()} registered for YAML hot-reload")
            
        except Exception:
            # Hot reload is optional, don't fail if not available
            pass
            
    def _on_yaml_changed(self, path: str, event_type: str) -> None:
        """
        Handle YAML file change notification.
        
        Args:
            path: Path to the changed file
            event_type: Type of change event
        """
        try:
            if event_type in ['modified', 'created']:
                self._load_yaml_metadata()
                from mindswarm.core.logging import get_logger
                logger = get_logger(__name__)
                logger.info(f"🔥 Tool {self._get_tool_name()} YAML metadata reloaded")
            
        except Exception as e:
            from mindswarm.core.logging import get_logger
            logger = get_logger(__name__)
            logger.error(f"Failed to reload YAML metadata for {self._get_tool_name()}: {e}")

    @property
    @abstractmethod
    def name(self) -> str:
        """
        A unique, machine-readable identifier for the tool.
        
        Examples: "read_file", "execute_command", "send_mail"
        
        Returns:
            Unique identifier string for the tool
        """
        pass

    @property
    def description(self) -> str:
        """
        A concise, human-readable description of what the tool does.
        
        This is loaded from YAML configuration and is required.
        
        Returns:
            Description string for the tool
        
        Raises:
            ValueError: If YAML config is missing description
        """
        if not self._yaml_metadata or 'description' not in self._yaml_metadata:
            raise ValueError(f"Tool {self.name} missing required YAML config with 'description' field")
        return self._yaml_metadata['description']

    @property
    @abstractmethod
    def parameters_schema(self) -> Dict[str, Any]:
        """
        Defines the parameters accepted by this tool using JSON Schema format.
        
        This should return a JSON Schema object that describes the parameters
        for OpenAI/OpenRouter API compatibility.
        
        Example:
            {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "File path to read"
                    }
                },
                "required": ["path"]
            }
        
        Returns:
            JSON Schema dict defining the tool's parameters
        """
        pass

    @property
    def category(self) -> Optional[str]:
        """
        The category this tool belongs to.
        
        Loaded from YAML configuration (optional).
        Default categories include:
        - file_ops: File system operations
        - code_execution: Code and command execution
        - communication: Agent communication and coordination
        - analysis: Code and project analysis
        - monitoring: System monitoring and debugging
        - version_control: Git and version control operations
        
        Returns:
            Category string for the tool, None if uncategorized
        """
        if self._yaml_metadata:
            return self._yaml_metadata.get('category')
        return None
    
    @property
    def tags(self) -> List[str]:
        """Get tags from YAML (optional, defaults to empty list)."""
        if self._yaml_metadata:
            return self._yaml_metadata.get('tags', [])
        return []

    @abstractmethod
    async def execute_async(self, **kwargs) -> Dict[str, Any]:
        """
        Execute the tool asynchronously with the provided parameters.
        
        Tool implementations must override this method to provide their functionality.
        All validation should happen at the beginning of this method.
        
        Args:
            **kwargs: Parameters as defined in the parameters_schema
            
        Returns:
            Dictionary containing:
            - status (str): "success" or "error"
            - message (str): Human-readable result or error message
            - Any additional tool-specific data
            
        The method should not raise exceptions - errors should be returned
        with status="error" and an appropriate message.
        """
        pass

    def validate_parameters(self, **kwargs) -> Optional[str]:
        """
        Validate that all required parameters are present and valid.
        
        This is a helper method that tools can use to validate inputs
        based on the parameters_schema JSON Schema.
        
        Args:
            **kwargs: Parameters to validate
            
        Returns:
            Error message if validation fails, None if valid
        """
        schema = self.parameters_schema
        if not schema or schema.get("type") != "object":
            return None
            
        properties = schema.get("properties", {})
        required = schema.get("required", [])
        
        # Check required parameters
        for param_name in required:
            if param_name not in kwargs:
                return f"Required parameter '{param_name}' is missing"
        
        # Check for additional properties if not allowed
        if schema.get("additionalProperties") is False:
            allowed_params = set(properties.keys())
            provided_params = set(kwargs.keys())
            # Filter out special parameters that are always allowed
            provided_params.discard('_agent_context')
            provided_params.discard('_context')
            extra_params = provided_params - allowed_params
            if extra_params:
                return f"Unknown parameters: {', '.join(extra_params)}"
                
        return None
    
    def get_openai_tool_definition(self) -> Dict[str, Any]:
        """
        Get the tool definition in OpenAI/OpenRouter format.
        
        Returns:
            Dictionary with 'type' and 'function' keys for API compatibility
        """
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema
            }
        }
    
    def get_ai_prompt_instructions(self) -> str:
        """
        Get instructions for AI on how to use this tool.
        
        Loaded from YAML configuration (required).
        
        Returns:
            Instructional text for AI agents
            
        Raises:
            ValueError: If YAML config is missing ai_prompt
        """
        if not self._yaml_metadata or 'ai_prompt' not in self._yaml_metadata:
            raise ValueError(f"Tool {self.name} missing required YAML config with 'ai_prompt' field")
        
        # Build well-formatted instructions
        sections = []
        
        # Add description if available (separate from ai_prompt)
        if 'description' in self._yaml_metadata:
            sections.append(f"**Purpose:** {self._yaml_metadata['description']}")
            sections.append("")
        
        # Add the main AI prompt instructions
        sections.append("**How to use:**")
        sections.append(self._yaml_metadata['ai_prompt'])
        
        # Add examples if present with better formatting
        if 'examples' in self._yaml_metadata:
            sections.append("\n**Examples:**")
            for i, example in enumerate(self._yaml_metadata['examples'], 1):
                if 'description' in example:
                    sections.append(f"\n{i}. {example['description']}:")
                else:
                    sections.append(f"\n{i}. Example {i}:")
                    
                if 'code' in example:
                    # Use 'code' field (common format)
                    sections.append(f"```python\n{example['code'].strip()}\n```")
                elif 'usage' in example:
                    # Also support 'usage' field for compatibility
                    sections.append(f"```python\n{example['usage'].strip()}\n```")
        
        # Add tips if present
        if 'tips' in self._yaml_metadata:
            sections.append("\n**💡 Tips:**")
            for tip in self._yaml_metadata['tips']:
                sections.append(f"• {tip}")
        
        return '\n'.join(sections)

    def _extract_arguments(self, kwargs: Dict[str, Any]) -> Dict[str, Any]:
        """
        Helper method to extract actual arguments from kwargs.
        
        Handles both direct kwargs and wrapped 'arguments' pattern used by some callers.
        
        Args:
            kwargs: The keyword arguments passed to execute_async
            
        Returns:
            The actual arguments to use for tool execution
        """
        if 'arguments' in kwargs and isinstance(kwargs['arguments'], dict):
            return kwargs['arguments']
        else:
            return kwargs
    
    def __repr__(self) -> str:
        """String representation of the tool."""
        return f"<{self.__class__.__name__} name='{self.name}'>"