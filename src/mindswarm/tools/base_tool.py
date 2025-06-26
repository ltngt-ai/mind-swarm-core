"""
Base class for all MindSwarm tools.

This module provides the abstract base class that all tools must extend.
It defines the standard interface for tool execution and metadata.
"""

import asyncio
from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Union

class BaseTool(ABC):
    """
    Abstract base class for all tools in the MindSwarm project.
    
    All tools must implement the required properties and methods defined here
    to ensure consistent behavior across the system.
    """
    
    def __init__(self):
        """Initialize the tool."""
        self._context: Optional[Dict[str, Any]] = None

    @property
    def context(self) -> Optional[Dict[str, Any]]:
        """
        Get the current execution context.
        
        The context provides:
        - Agent identity and metadata
        - User session information
        - Current workspace/project context
        
        Returns:
            Context dictionary or None
        """
        return self._context

    def set_context(self, context: Optional[Dict[str, Any]]) -> None:
        """
        Set the execution context for this tool.
        
        This is typically called by the execution framework before
        invoking the tool.
        
        Args:
            context: Execution context dictionary
        """
        self._context = context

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
    @abstractmethod
    def description(self) -> str:
        """
        A concise, human-readable description of what the tool does.
        
        This is used by AI agents to understand the tool's purpose.
        
        Examples:
            - "Reads the content of a specified text file"
            - "Executes a shell command and returns the output"
        
        Returns:
            Description string for the tool
        """
        pass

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
        
        Used for organizing tools into logical groups.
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
        return None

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
        
        Tools can override this to provide detailed usage examples
        and best practices for AI agents.
        
        Returns:
            Instructional text for AI agents
        """
        return f"Use the {self.name} tool: {self.description}"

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