"""Claude Max AI Service implementation (EXPERIMENTAL - NOT WORKING)

This module attempted to provide Claude Max integration using browser-based authentication,
adapted from the research done by manus.im in mindswarm-research.

CURRENT STATUS: NOT WORKING
- Claude.ai has changed their API and security measures
- OAuth tokens from ~/.claude/.credentials.json are blocked by Cloudflare
- The append_message endpoint no longer works with programmatic access

RECOMMENDATION: Use OpenRouter or the official Anthropic API instead.
"""
import json
import os
import requests
import time
import threading
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, AsyncIterator

from mindswarm.core.logging import get_logger
from mindswarm.services.ai_providers.base import AIService, AIStreamChunk
from mindswarm.services.ai_execution.ai_config import AIConfig
from mindswarm.core.exceptions import (
    ClaudeMaxAIServiceError,
    ClaudeMaxAuthError,
    ClaudeMaxConnectionError,
    ConfigError,
)

logger = get_logger(__name__)


class ClaudeMaxAIService(AIService):
    """
    Claude Max AI Service that uses browser-based authentication.
    
    This service leverages the user's existing Claude Max subscription
    by using browser cookies for authentication, eliminating the need
    for API keys while providing access to Claude's latest models.
    """
    
    # Claude API endpoints
    AUTH_URL = "https://claude.ai/login"
    API_URL = "https://api.anthropic.com/v1"
    MESSAGES_URL = "https://api.anthropic.com/v1/messages"
    ORGANIZATIONS_URL = "https://claude.ai/api/organizations"  # Still web API for orgs
    VERIFY_URL = "https://claude.ai/api/verify"  # Still web API for verification
    
    # Legacy web API endpoints (fallback for cookie auth)
    WEB_API_URL = "https://claude.ai/api"
    APPEND_MESSAGE_URL = "https://claude.ai/api/append_message"
    
    # Model mappings from Claude Max names to actual model IDs
    MODEL_MAP = {
        "claude-3-5-sonnet": "claude-3-5-sonnet-20241022",
        "claude-3-opus": "claude-3-opus-20240229",
        "claude-3-haiku": "claude-3-haiku-20240307",
        # Legacy mappings for backward compatibility
        "claudemax-sonnet": "claude-3-5-sonnet-20241022",
        "claudemax-opus": "claude-3-opus-20240229", 
        "claudemax-haiku": "claude-3-haiku-20240307"
    }
    
    def __init__(self, config: AIConfig, shutdown_event: Optional[threading.Event] = None):
        """Initialize Claude Max service with configuration."""
        if not isinstance(config, AIConfig):
            raise ConfigError(f"Invalid configuration: Expected AIConfig, got {type(config)}")
        
        self.config = config
        self.model = config.model_id
        self.shutdown_event = shutdown_event
        
        # Authentication state
        self.cookie = None
        self.access_token = None
        self.refresh_token = None
        self.organization_id = None
        self.conversation_id = None
        
        # HTTP session with browser-like headers to avoid Cloudflare detection
        self.session = requests.Session()
        self.session.timeout = 30
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Ch-Ua': '"Not_A Brand";v="8", "Chromium";v="120", "Google Chrome";v="120"',
            'Sec-Ch-Ua-Mobile': '?0',
            'Sec-Ch-Ua-Platform': '"Linux"',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none'
        })
        
        # Load cached authentication if available
        self._load_cached_tokens()
        
        logger.info(f"Initialized Claude Max service for model: {self.model}")
    
    async def stream_chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs
    ) -> AsyncIterator[AIStreamChunk]:
        """
        Streaming chat completion for Claude Max.
        
        Args:
            messages: List of conversation messages
            tools: Tool definitions (not supported by Claude Max yet)
            **kwargs: Additional parameters (temperature, max_tokens, etc.)
        """
        # Claude Max doesn't support tools yet
        if tools:
            logger.warning("Claude Max does not support tool calls yet")
        
        # Ensure authentication
        if not await self._ensure_authenticated():
            raise ClaudeMaxAuthError("Failed to authenticate with Claude Max")
        
        # Get the last user message
        if not messages:
            raise ClaudeMaxAIServiceError("No messages provided")
        
        user_message = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_message = msg.get("content", "")
                break
        
        if not user_message:
            raise ClaudeMaxAIServiceError("No user message found")
        
        # Get model from kwargs or use default
        model = kwargs.get("model", self.model)
        claude_model = self.MODEL_MAP.get(model, self.MODEL_MAP.get("claude-3-5-sonnet"))
        
        # Claude Max doesn't support streaming in the research implementation
        # We'll simulate streaming by chunking the response
        try:
            response_text = await self._complete_async(user_message, claude_model)
            
            if response_text:
                # Simulate streaming by yielding chunks
                chunk_size = 50  # characters per chunk
                for i in range(0, len(response_text), chunk_size):
                    chunk = response_text[i:i + chunk_size]
                    is_final = i + chunk_size >= len(response_text)
                    
                    yield AIStreamChunk(
                        delta_content=chunk,
                        finish_reason="stop" if is_final else None
                    )
                    
                    # Small delay to simulate real streaming
                    await asyncio.sleep(0.01)
            else:
                raise ClaudeMaxAIServiceError("No response from Claude Max")
                
        except Exception as e:
            logger.error(f"Claude Max streaming error: {e}")
            raise ClaudeMaxAIServiceError(f"Streaming failed: {e}")
    
    def call_chat_completion(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        params: Optional[Dict[str, Any]] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        response_format: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Non-streaming chat completion.
        
        Args:
            messages: List of conversation messages
            model: Model to use (optional)
            params: Additional parameters
            tools: Tool definitions (not supported)
            response_format: Response format (not supported)
            
        Returns:
            Dict with response, message, and usage information
        """
        # Claude Max doesn't support tools or response formats yet
        if tools:
            logger.warning("Claude Max does not support tool calls yet")
        if response_format:
            logger.warning("Claude Max does not support structured response formats yet")
        
        # Ensure authentication (synchronous version)
        if not self._ensure_authenticated_sync():
            raise ClaudeMaxAuthError("Failed to authenticate with Claude Max")
        
        # Get the last user message
        if not messages:
            raise ClaudeMaxAIServiceError("No messages provided")
        
        user_message = ""
        for msg in reversed(messages):
            if msg.get("role") == "user":
                user_message = msg.get("content", "")
                break
        
        if not user_message:
            raise ClaudeMaxAIServiceError("No user message found")
        
        # Get model and complete
        claude_model = self.MODEL_MAP.get(model or self.model, self.MODEL_MAP.get("claude-3-5-sonnet"))
        
        try:
            response_text = self._complete_sync(user_message, claude_model)
            
            if response_text:
                # Format response to match OpenRouter structure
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
                    "model": claude_model,
                    "usage": {
                        "prompt_tokens": len(user_message.split()),  # Rough estimate
                        "completion_tokens": len(response_text.split()),  # Rough estimate
                        "total_tokens": len(user_message.split()) + len(response_text.split())
                    }
                }
                
                return {
                    "response": response_data,
                    "message": message_obj,
                    "usage": response_data["usage"]
                }
            else:
                raise ClaudeMaxAIServiceError("No response from Claude Max")
                
        except Exception as e:
            logger.error(f"Claude Max completion error: {e}")
            raise ClaudeMaxAIServiceError(f"Completion failed: {e}")
    
    async def _complete_async(self, message: str, model: str) -> Optional[str]:
        """Async wrapper for completion."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._complete_sync, message, model)
    
    def _complete_sync(self, message: str, model: str) -> Optional[str]:
        """
        Send message to Claude and get completion.
        
        Args:
            message: User message
            model: Claude model ID
            
        Returns:
            Claude's response text or None if failed
        """
        try:
            # Use OAuth API if we have access token
            if self.access_token:
                return self._complete_oauth_api(message, model)
            elif self.cookie:
                return self._complete_web_api(message, model)
            else:
                raise ClaudeMaxAuthError("No authentication tokens available")
                
        except requests.exceptions.RequestException as e:
            raise ClaudeMaxConnectionError(f"Network error: {e}")
        except json.JSONDecodeError as e:
            raise ClaudeMaxAIServiceError(f"Invalid response format: {e}")
    
    def _complete_oauth_api(self, message: str, model: str) -> Optional[str]:
        """Complete using OAuth API (Claude.ai web API with OAuth tokens)"""
        # Claude.ai OAuth tokens use the web API, not the official Anthropic API
        
        # Ensure we have organization and conversation IDs for web API
        if not self.organization_id:
            if not self._get_organization_id():
                return None
        
        if not self.conversation_id:
            self._create_conversation()
        
        # Prepare the web API payload with OAuth auth
        payload = {
            "completion": {
                "prompt": message,
                "timezone": "UTC",
                "model": model
            },
            "organization_uuid": self.organization_id,
            "conversation_uuid": self.conversation_id,
            "text": message,
            "attachments": []
        }
        
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.access_token}'
        }
        
        response = self.session.post(
            self.APPEND_MESSAGE_URL,
            json=payload,
            headers=headers
        )
        
        if response.status_code == 401:
            raise ClaudeMaxAuthError("OAuth authentication failed")
        elif response.status_code != 200:
            raise ClaudeMaxConnectionError(f"Web API request failed: {response.status_code}")
        
        result = response.json()
        
        # Extract completion text from web API
        completion = result.get("completion", {})
        text = completion.get("completion")
        
        if not text:
            logger.warning("No completion text in web API response")
            return None
        
        return text
    
    def _complete_web_api(self, message: str, model: str) -> Optional[str]:
        """Complete using web API (cookie-based)"""
        # Ensure we have organization and conversation IDs for web API
        if not self.organization_id:
            if not self._get_organization_id():
                return None
        
        if not self.conversation_id:
            self._create_conversation()
        
        # Prepare the web API payload
        payload = {
            "completion": {
                "prompt": message,
                "timezone": "UTC",
                "model": model
            },
            "organization_uuid": self.organization_id,
            "conversation_uuid": self.conversation_id,
            "text": message,
            "attachments": []
        }
        
        headers = {
            'Content-Type': 'application/json',
            'Cookie': self.cookie
        }
        
        response = self.session.post(
            self.APPEND_MESSAGE_URL,
            json=payload,
            headers=headers
        )
        
        if response.status_code == 401:
            raise ClaudeMaxAuthError("Cookie authentication failed")
        elif response.status_code != 200:
            raise ClaudeMaxConnectionError(f"Web API request failed: {response.status_code}")
        
        result = response.json()
        
        # Extract completion text from web API
        completion = result.get("completion", {})
        text = completion.get("completion")
        
        if not text:
            logger.warning("No completion text in web API response")
            return None
        
        return text
    
    async def _ensure_authenticated(self) -> bool:
        """Ensure we have valid authentication (async version)."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._ensure_authenticated_sync)
    
    def _ensure_authenticated_sync(self) -> bool:
        """Ensure we have valid authentication."""
        # Check OAuth token first
        if self.access_token and self._verify_tokens():
            return True
        
        # Fallback to cookie
        if self.cookie and self._verify_tokens():
            return True
        
        return self._authenticate_interactive()
    
    def _authenticate_interactive(self) -> bool:
        """
        Interactive authentication process.
        
        Returns:
            bool: True if authentication successful
        """
        logger.info("Claude Max authentication required")
        
        print("\n" + "=" * 50)
        print("CLAUDE MAX AUTHENTICATION REQUIRED")
        print("=" * 50)
        print("Please follow these steps to authenticate:")
        print()
        print("1. Open https://claude.ai in your browser")
        print("2. Log in with your Claude Max account")
        print("3. Open Developer Tools (F12 or Cmd+Option+I)")
        print("4. Go to the Network tab")
        print("5. Send a message to Claude")
        print("6. Find the 'append_message' request in the Network tab")
        print("7. Click on it and copy the complete 'Cookie' header value")
        print("8. Paste it below")
        print()
        print("The cookie will be securely cached for future use.")
        print("-" * 50)
        
        try:
            cookie = input("Paste your Claude.ai cookie here: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nAuthentication cancelled")
            return False
        
        if not cookie:
            logger.error("No cookie provided")
            return False
        
        self.cookie = cookie
        
        # Verify the cookie works
        if not self._verify_tokens():
            logger.error("Invalid cookie or authentication failed")
            return False
        
        # Get organization ID
        if not self._get_organization_id():
            logger.error("Failed to get organization ID")
            return False
        
        # Cache the authentication
        self._cache_tokens()
        
        logger.info("Claude Max authentication successful!")
        return True
    
    def _verify_tokens(self) -> bool:
        """Verify if current authentication is valid."""
        # Try OAuth token first - OAuth tokens use the web API, not Anthropic API
        if self.access_token:
            try:
                # Use web API with OAuth token for verification
                response = self.session.get(
                    self.ORGANIZATIONS_URL,
                    headers={'Authorization': f'Bearer {self.access_token}'}
                )
                return response.status_code == 200
            except Exception as e:
                logger.debug(f"OAuth token verification failed: {e}")
        
        # Fallback to cookie authentication
        if self.cookie:
            try:
                response = self.session.get(
                    self.VERIFY_URL,
                    headers={'Cookie': self.cookie}
                )
                return response.status_code == 200
            except Exception as e:
                logger.debug(f"Cookie verification failed: {e}")
        
        return False
    
    def _get_organization_id(self) -> bool:
        """Get organization ID for the authenticated user."""
        try:
            # Try OAuth first
            headers = {}
            if self.access_token:
                headers['Authorization'] = f'Bearer {self.access_token}'
            elif self.cookie:
                headers['Cookie'] = self.cookie
            else:
                return False
            
            response = self.session.get(self.ORGANIZATIONS_URL, headers=headers)
            
            if response.status_code != 200:
                logger.error(f"Failed to get organizations: {response.status_code}")
                return False
            
            orgs = response.json()
            if not orgs:
                logger.error("No organizations found")
                return False
            
            self.organization_id = orgs[0].get("uuid")
            logger.debug(f"Got organization ID: {self.organization_id}")
            return bool(self.organization_id)
            
        except Exception as e:
            logger.error(f"Error getting organization ID: {e}")
            return False
    
    def _create_conversation(self):
        """Create a new conversation."""
        # In a full implementation, this would create a new conversation via API
        # For now, we'll use a timestamp-based ID
        self.conversation_id = f"conversation-{int(time.time())}"
        logger.debug(f"Created conversation: {self.conversation_id}")
    
    def _get_cache_dir(self) -> Path:
        """Get cache directory for storing tokens."""
        cache_dir = Path.home() / ".cache" / "mindswarm-core"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir
    
    def _load_cached_tokens(self):
        """Load cached authentication tokens."""
        try:
            # First try to load from Claude's official credentials file
            claude_creds_file = Path.home() / ".claude" / ".credentials.json"
            if claude_creds_file.exists():
                with open(claude_creds_file, 'r') as f:
                    creds_data = json.load(f)
                    oauth_data = creds_data.get("claudeAiOauth", {})
                    
                    if oauth_data and oauth_data.get("accessToken"):
                        # Check if token is not expired
                        expires_at = oauth_data.get("expiresAt", 0)
                        if expires_at > time.time() * 1000:  # expiresAt is in milliseconds
                            self.access_token = oauth_data.get("accessToken")
                            self.refresh_token = oauth_data.get("refreshToken")
                            logger.debug("Loaded Claude OAuth credentials from ~/.claude/.credentials.json")
                            return
                        else:
                            logger.debug("Claude OAuth token expired")
            
            # Fallback to old cookie-based cache
            cache_file = self._get_cache_dir() / "claudemax_tokens.json"
            if cache_file.exists():
                with open(cache_file, 'r') as f:
                    data = json.load(f)
                    self.cookie = data.get("cookie")
                    self.organization_id = data.get("organization_id")
                    self.conversation_id = data.get("conversation_id")
                logger.debug("Loaded cached Claude Max cookie tokens")
        except Exception as e:
            logger.debug(f"Failed to load cached tokens: {e}")
    
    def _cache_tokens(self):
        """Cache authentication tokens."""
        try:
            cache_file = self._get_cache_dir() / "claudemax_tokens.json"
            data = {
                "cookie": self.cookie,
                "organization_id": self.organization_id,
                "conversation_id": self.conversation_id,
                "cached_at": time.time()
            }
            with open(cache_file, 'w') as f:
                json.dump(data, f, indent=2)
            
            # Set restrictive permissions
            cache_file.chmod(0o600)
            logger.debug("Cached Claude Max tokens")
        except Exception as e:
            logger.warning(f"Failed to cache tokens: {e}")
    
    def list_models(self) -> List[Dict[str, Any]]:
        """
        Get available Claude Max models in format compatible with ModelRegistry.
        
        Returns:
            List of model dictionaries with comprehensive metadata
        """
        models = []
        
        # Claude 3.5 Sonnet
        models.append({
            "id": "claude-3-5-sonnet",
            "name": "Claude 3.5 Sonnet",
            "description": "Claude's most intelligent model, best for complex reasoning and analysis",
            "context_length": 200000,
            "max_completion_tokens": 8192,
            "pricing": {
                "prompt": 0.003,    # $3 per 1M tokens
                "completion": 0.015, # $15 per 1M tokens
                "image": 0.0048     # $4.80 per 1M tokens
            },
            "supports_functions": False,  # Claude Max doesn't support function calling yet
            "supports_parallel_functions": False,
            "supports_vision": True,
            "supports_reasoning": True,   # Claude models have strong reasoning capabilities
            "reasoning_type": "hidden",   # Reasoning is internal, not exposed as tokens
            "created": "2024-10-22T00:00:00Z",
            "provider": "claude_max"
        })
        
        # Claude 3 Opus  
        models.append({
            "id": "claude-3-opus",
            "name": "Claude 3 Opus",
            "description": "Claude's most powerful model for highly complex tasks",
            "context_length": 200000,
            "max_completion_tokens": 4096,
            "pricing": {
                "prompt": 0.015,    # $15 per 1M tokens
                "completion": 0.075, # $75 per 1M tokens
                "image": 0.024      # $24 per 1M tokens
            },
            "supports_functions": False,
            "supports_parallel_functions": False,
            "supports_vision": True,
            "supports_reasoning": True,
            "reasoning_type": "hidden",
            "created": "2024-02-29T00:00:00Z",
            "provider": "claude_max"
        })
        
        # Claude 3 Haiku
        models.append({
            "id": "claude-3-haiku",
            "name": "Claude 3 Haiku", 
            "description": "Claude's fastest model for everyday tasks",
            "context_length": 200000,
            "max_completion_tokens": 4096,
            "pricing": {
                "prompt": 0.00025,  # $0.25 per 1M tokens
                "completion": 0.00125, # $1.25 per 1M tokens
                "image": 0.0004     # $0.40 per 1M tokens
            },
            "supports_functions": False,
            "supports_parallel_functions": False,
            "supports_vision": True,
            "supports_reasoning": True,
            "reasoning_type": "hidden",
            "created": "2024-03-07T00:00:00Z",
            "provider": "claude_max"
        })
        
        return models