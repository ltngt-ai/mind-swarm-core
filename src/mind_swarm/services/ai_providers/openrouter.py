"""OpenRouter AI Service implementation"""

import json
import threading
from collections.abc import AsyncGenerator
from typing import Any

import requests

from mind_swarm.agent.ai_execution.ai_config import AIExecutionConfig
from mind_swarm.core.exceptions import (
    ConfigError,
    OpenRouterAIServiceError,
    OpenRouterAuthError,
    OpenRouterConnectionError,
    OpenRouterRateLimitError,
)
from mind_swarm.core.logging import get_logger
from mind_swarm.services.ai_providers.base import AIService, AIStreamChunk

logger = get_logger(__name__)

API_URL = "https://openrouter.ai/api/v1/chat/completions"
MODELS_API_URL = "https://openrouter.ai/api/v1/models"


class OpenRouterAIService(AIService):
    """
    OpenRouter API wrapper that passes messages directly to the API.
    """

    def __init__(
        self,
        config: AIExecutionConfig,
        shutdown_event: threading.Event | None = None,
    ):
        """Initialize with AIExecutionConfig."""
        super().__init__(config)  # Call base class constructor

        if not isinstance(config, AIExecutionConfig):
            raise ConfigError(
                f"Invalid configuration: Expected AIExecutionConfig, got {type(config)}"
            )

        self.api_key = config.api_key
        self.model = config.model_id
        self.params = {
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
        }

        if not self.api_key:
            logger.error(f"API key is empty or None: {repr(self.api_key)}")
            raise ConfigError(
                "Missing required configuration key: 'api_key' not found in AIConfig."
            )

        self.shutdown_event = shutdown_event
        self.site_url = getattr(config, "site_url", "http://Mind-Swarm:8000")
        self.app_name = getattr(config, "app_name", "Mind-Swarm")

        # Reasoning token configuration
        self.max_reasoning_tokens = getattr(config, "max_reasoning_tokens", None)

    def list_models(self) -> list[dict[str, Any]]:
        """Get available models from OpenRouter."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            response = requests.get(MODELS_API_URL, headers=headers, timeout=30)
            response.raise_for_status()
            data = response.json()
            models = data.get("data", [])
            return models if isinstance(models, list) else []
        except requests.exceptions.RequestException as e:
            raise OpenRouterConnectionError(f"Failed to fetch models: {e}") from e

    def call_chat_completion(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        params: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Non-streaming chat completion.
        """
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": self.site_url,
            "X-Title": self.app_name,
        }

        # Build payload
        payload = self._build_payload(messages, model, params, tools, response_format)

        try:
            timeout = 60
            response = requests.post(
                API_URL, headers=headers, json=payload, timeout=timeout
            )

            if response.status_code >= 400:
                self._handle_error_response(response)

            data = response.json()

            # Extract message from choices
            choices = data.get("choices", [])
            if not choices:
                raise OpenRouterAIServiceError("No choices in response")

            message_obj = choices[0].get("message", {})

            # Include usage data if available (default to empty dict for consistency)
            usage = data.get("usage", {})

            return {"response": data, "message": message_obj, "usage": usage}

        except requests.exceptions.RequestException as e:
            raise OpenRouterConnectionError(f"Network error: {e}") from e

    async def stream_chat_completion(  # type: ignore[override]
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ) -> AsyncGenerator[AIStreamChunk, None]:
        """
        Streaming chat completion.
        """
        # Extract response_format from kwargs if present
        response_format = kwargs.pop("response_format", None)

        # Build payload
        params = kwargs
        payload = self._build_payload(messages, None, params, tools, response_format)
        payload["stream"] = True

        # Stream using the internal method
        async for chunk_data in self._stream_internal(payload):
            # Convert to AIStreamChunk
            choices = chunk_data.get("choices", [])
            if choices:
                choice = choices[0]
                delta = choice.get("delta", {})
                finish_reason = choice.get("finish_reason")

                # Check for usage data (usually sent with the final chunk)
                usage = chunk_data.get("usage")

                yield AIStreamChunk(
                    delta_content=delta.get("content"),
                    delta_tool_call_part=delta.get("tool_calls"),
                    finish_reason=finish_reason,
                    delta_reasoning=delta.get("reasoning"),
                    usage=usage,
                )

    async def _stream_internal(
        self, payload: dict[str, Any]
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Internal streaming implementation."""
        import asyncio

        def sync_stream() -> Any:
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": self.site_url,
                "X-Title": self.app_name,
            }

            # Get messages for logging
            messages = payload.get("messages", [])

            # Log basic request info
            logger.debug(
                f"[OPENROUTER] Starting stream for model: {payload.get('model')}, messages: {len(messages)}, tools: {len(payload.get('tools', []))}"
            )

            try:
                response = requests.post(
                    API_URL, headers=headers, json=payload, stream=True, timeout=60
                )

                if response.status_code >= 400:
                    self._handle_error_response(response)

                # Process SSE stream
                for line in response.iter_lines():
                    if self.shutdown_event and self.shutdown_event.is_set():
                        break

                    if line:
                        if line.startswith(b"data: "):
                            json_str = line.decode("utf-8")[6:].strip()
                            if json_str == "[DONE]":
                                break
                            try:
                                yield json.loads(json_str)
                            except json.JSONDecodeError as e:
                                logger.error(f"Failed to parse chunk: {e}")

            except requests.exceptions.RequestException as e:
                raise OpenRouterConnectionError(f"Streaming error: {e}") from e

        # Run sync generator in thread
        loop = asyncio.get_event_loop()
        queue: asyncio.Queue[Any] = asyncio.Queue()

        def run_sync() -> None:
            try:
                for item in sync_stream():
                    if not loop.is_closed():
                        loop.call_soon_threadsafe(queue.put_nowait, item)
                if not loop.is_closed():
                    loop.call_soon_threadsafe(queue.put_nowait, StopAsyncIteration)
            except Exception as e:
                if not loop.is_closed():
                    loop.call_soon_threadsafe(queue.put_nowait, e)

        threading.Thread(target=run_sync, daemon=True).start()

        while True:
            item = await queue.get()
            if item is StopAsyncIteration:
                break
            if isinstance(item, Exception):
                raise item
            yield item

    def _build_payload(
        self,
        messages: list[dict[str, Any]],
        model: str | None = None,
        params: dict[str, Any] | None = None,
        tools: list[dict[str, Any]] | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build the API payload."""
        model_name = model or self.model

        # Preprocess messages based on model capabilities
        processed_messages = self._preprocess_messages(messages, model_name)

        payload: dict[str, Any] = {
            "model": model_name,
            "messages": processed_messages,
        }

        # Add base parameters
        if self.params.get("temperature") is not None:
            payload["temperature"] = self.params["temperature"]
        if self.params.get("max_tokens") is not None:
            payload["max_tokens"] = self.params["max_tokens"]

        # Override with provided params
        if params:
            for key in [
                "temperature",
                "max_tokens",
                "top_p",
                "frequency_penalty",
                "presence_penalty",
                "stop",
            ]:
                if key in params:
                    payload[key] = params[key]

        # Handle reasoning tokens
        if self.max_reasoning_tokens is not None:
            if self.max_reasoning_tokens == 0:
                payload["reasoning"] = {"exclude": True}
            else:
                payload["reasoning"] = {
                    "max_reasoning_tokens": self.max_reasoning_tokens
                }

        # Add tools and response format
        if tools:
            payload["tools"] = tools
            # Explicitly enable parallel tool calls
            payload["parallel_tool_calls"] = True
        if response_format:
            # OpenRouter handles the translation to provider-specific formats
            payload["response_format"] = response_format
            logger.debug(
                f"Using response_format for model {model_name}: {response_format}"
            )
            # Log full payload for debugging Gemini issues
            if model_name and "gemini" in model_name.lower():
                logger.info(f"Full payload for Gemini: {json.dumps(payload, indent=2)}")

        return payload

    def _preprocess_messages(
        self, messages: list[dict[str, Any]], model_name: str
    ) -> list[dict[str, Any]]:
        """
        Preprocess messages based on model capabilities.
        Merges multiple system messages for models that don't support them.
        """
        from mind_swarm.ai_models.model_capabilities import get_model_capabilities

        # Get model capabilities
        capabilities = get_model_capabilities(model_name)
        supports_multiple_system = capabilities.get("multiple_system_messages", False)

        # If model supports multiple system messages, return as-is
        if supports_multiple_system:
            logger.debug(
                f"Model {model_name} supports multiple system messages, keeping separate"
            )
            return messages

        # Otherwise, merge system messages
        logger.debug(
            f"Model {model_name} does not support multiple system messages, merging"
        )

        processed_messages = []
        system_contents = []

        for msg in messages:
            if msg.get("role") == "system":
                # Collect system message contents
                system_contents.append(msg.get("content", ""))
            else:
                # If we have accumulated system messages, merge them first
                if system_contents:
                    count = len(system_contents)
                    combined_system = "\n\n---\n\n".join(system_contents)
                    processed_messages.append(
                        {"role": "system", "content": combined_system}
                    )
                    logger.info(f"Merged {count} system messages for {model_name}")
                    system_contents = []  # Reset

                # Add the non-system message
                processed_messages.append(msg)

        # Handle any remaining system messages at the end
        if system_contents:
            combined_system = "\n\n---\n\n".join(system_contents)
            processed_messages.append({"role": "system", "content": combined_system})
            logger.info(
                f"Merged {len(system_contents)} trailing system messages for {model_name}"
            )

        return processed_messages

    def _handle_error_response(self, response: Any) -> None:
        """Handle HTTP error responses."""
        status_code = response.status_code
        try:
            error_data = response.json()
            error_msg = error_data.get("error", {}).get("message", response.text)
            # Log full error details for debugging
            logger.error(
                f"OpenRouter API error {status_code}: Full response: {error_data}"
            )
        except Exception:
            error_msg = response.text
            logger.error(
                f"OpenRouter API error {status_code}: Raw response: {response.text}"
            )

        if status_code == 401:
            raise OpenRouterAuthError(f"Authentication failed: {error_msg}")
        elif status_code == 429:
            raise OpenRouterRateLimitError(f"Rate limit exceeded: {error_msg}")
        else:
            raise OpenRouterAIServiceError(f"API error {status_code}: {error_msg}")
