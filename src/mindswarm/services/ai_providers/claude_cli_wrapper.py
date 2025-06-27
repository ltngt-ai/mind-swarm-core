"""Claude CLI Wrapper AI Service implementation

This module provides a fallback implementation that uses the official
claude-code-sdk Python package, which wraps the Claude CLI.
"""
import json
import asyncio
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, AsyncIterator

try:
    import claude_code_sdk
    from claude_code_sdk import query, ClaudeCodeOptions, AssistantMessage, TextBlock
    CLAUDE_SDK_AVAILABLE = True
except ImportError as e:
    CLAUDE_SDK_AVAILABLE = False
    import_error = str(e)
    
from mindswarm.core.logging import get_logger
from mindswarm.services.ai_providers.base import AIService, AIStreamChunk
from mindswarm.services.ai_execution.ai_config import AIConfig
from mindswarm.core.exceptions import (
    ConfigError,
    MindSwarmError
)

logger = get_logger(__name__)


class ClaudeCliWrapperError(MindSwarmError):
    """Base class for Claude CLI wrapper errors."""
    

class ClaudeCliWrapperAIService(AIService):
    """
    Claude CLI Wrapper AI Service that uses the official claude-code-sdk.
    
    IMPORTANT: This requires an ANTHROPIC_API_KEY from console.anthropic.com,
    NOT your Claude.ai subscription. The SDK uses the official Anthropic API
    under the hood, not the Claude.ai web interface.
    
    This is a wrapper that spawns the Claude CLI for each request.
    It's less efficient than direct API access but provides access to
    Claude Code's features.
    """
    
    def __init__(self, config: AIConfig, shutdown_event=None):
        """Initialize Claude CLI wrapper service."""
        if not isinstance(config, AIConfig):
            raise ConfigError(f"Invalid configuration: Expected AIConfig, got {type(config)}")
            
        if not CLAUDE_SDK_AVAILABLE:
            raise ClaudeCliWrapperError(
                "claude-code-sdk not installed. Run: pip install claude-code-sdk"
            )
            
        self.config = config
        self.model = config.model_id
        self.shutdown_event = shutdown_event
        
        logger.info(f"Initialized Claude CLI wrapper service for model: {self.model}")
    
    async def stream_chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs
    ) -> AsyncIterator[AIStreamChunk]:
        """
        Streaming chat completion using Claude CLI.
        
        Note: The SDK doesn't support true streaming, so we simulate it.
        """
        if tools:
            logger.warning("Claude CLI wrapper does not support tool calls")
        
        # Extract the conversation into a prompt
        prompt = self._format_messages_as_prompt(messages)
        
        # Configure options for non-interactive mode
        # The CLI must be run with proper flags for SDK usage
        options = ClaudeCodeOptions(
            max_turns=1,  # Single turn for each API call
            allowed_tools=[],  # No tools for API-style usage
            permission_mode='bypassPermissions',  # No interactive prompts for API usage
            model=self.model,  # Use the configured model
            # These are passed to the CLI subprocess
            cwd=os.getcwd(),  # Current working directory
        )
        
        try:
            # Collect the full response first (SDK doesn't truly stream)
            full_response = ""
            async for message in query(prompt=prompt, options=options):
                if isinstance(message, AssistantMessage):
                    # AssistantMessage has content directly, not message.content
                    if hasattr(message, 'content'):
                        for block in message.content:
                            if hasattr(block, 'text'):
                                full_response += block.text
            
            # Simulate streaming by chunking the response
            if full_response:
                chunk_size = 50
                for i in range(0, len(full_response), chunk_size):
                    chunk = full_response[i:i + chunk_size]
                    is_final = i + chunk_size >= len(full_response)
                    
                    yield AIStreamChunk(
                        delta_content=chunk,
                        finish_reason="stop" if is_final else None
                    )
                    
                    # Small delay to simulate streaming
                    await asyncio.sleep(0.01)
            else:
                raise ClaudeCliWrapperError("No response from Claude CLI")
                
        except Exception as e:
            logger.error(f"Claude CLI wrapper error: {e}")
            raise ClaudeCliWrapperError(f"CLI call failed: {e}")
    
    def call_chat_completion(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Non-streaming chat completion using async-to-sync wrapper.
        """
        # Run the async version synchronously
        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
        
        async def _async_completion():
            response_text = ""
            async for chunk in self.stream_chat_completion(messages, tools, **(params or {})):
                response_text += chunk.delta_content or ""
            return response_text
        
        response_text = loop.run_until_complete(_async_completion())
        
        # Format response to match expected structure
        message_obj = {
            "role": "assistant",
            "content": response_text
        }
        
        response_data = {
            "choices": [{
                "message": message_obj,
                "finish_reason": "stop",
                "index": 0
            }],
            "model": model or self.model,
            "usage": {
                "prompt_tokens": sum(len(m.get("content", "").split()) for m in messages),
                "completion_tokens": len(response_text.split()),
                "total_tokens": sum(len(m.get("content", "").split()) for m in messages) + len(response_text.split())
            }
        }
        
        return {
            "response": response_data,
            "message": message_obj,
            "usage": response_data["usage"]
        }
    
    def _format_messages_as_prompt(self, messages: List[Dict[str, Any]]) -> str:
        """
        Format messages into a single prompt for the CLI.
        
        The CLI expects a single prompt, not a conversation history.
        We'll format it as a clear conversation.
        """
        prompt_parts = []
        
        for msg in messages:
            role = msg.get("role", "")
            content = msg.get("content", "")
            
            if role == "system":
                prompt_parts.append(f"System: {content}")
            elif role == "user":
                prompt_parts.append(f"Human: {content}")
            elif role == "assistant":
                prompt_parts.append(f"Assistant: {content}")
        
        # Join with clear separators
        return "\n\n".join(prompt_parts)
    
    def list_models(self) -> List[Dict[str, Any]]:
        """
        List available models through the CLI wrapper.
        
        Since the CLI doesn't provide model listing, we return
        a fixed list of known Claude models.
        """
        return [
            {
                "id": "claude-3-5-sonnet",
                "name": "Claude 3.5 Sonnet (via CLI)",
                "description": "Claude 3.5 Sonnet accessed through Claude Code CLI",
                "context_length": 200000,
                "max_completion_tokens": 8192,
                "supports_functions": False,
                "supports_vision": True,
                "supports_reasoning": True,
                "reasoning_type": "hidden",
                "provider": "claude_cli_wrapper"
            },
            {
                "id": "claude-3-opus",
                "name": "Claude 3 Opus (via CLI)",
                "description": "Claude 3 Opus accessed through Claude Code CLI",
                "context_length": 200000,
                "max_completion_tokens": 4096,
                "supports_functions": False,
                "supports_vision": True,
                "supports_reasoning": True,
                "reasoning_type": "hidden",
                "provider": "claude_cli_wrapper"
            }
        ]