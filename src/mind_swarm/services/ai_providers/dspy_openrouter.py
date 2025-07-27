"""DSPy Language Model provider for OpenRouter."""

import time
from typing import Any

from mind_swarm.agent.ai_execution.ai_config import AIExecutionConfig
from mind_swarm.core.logging import get_logger

from .dspy_lm_base import MindSwarmDSPyLM
from .openrouter import OpenRouterAIService

logger = get_logger(__name__)

# Constants
CHARS_PER_TOKEN = 4  # Simple estimation: ~4 characters per token


class OpenRouterDSPyLM(MindSwarmDSPyLM):
    """
    DSPy Language Model provider for OpenRouter.

    This provider integrates with Mind-Swarm's existing OpenRouterAIService
    while providing a DSPy-compatible interface.
    """

    def __init__(
        self,
        model: str = "meta-llama/llama-3.1-8b-instruct",
        api_key: str | None = None,
        temperature: float = 0.0,
        max_tokens: int = 1000,
        top_p: float = 1.0,
        site_url: str = "http://Mind-Swarm:8000",
        app_name: str = "Mind-Swarm",
        max_reasoning_tokens: int | None = None,
        cache: bool = False,
        **kwargs: Any,
    ):
        """
        Initialize OpenRouter DSPy LM provider.

        Args:
            model: OpenRouter model identifier
            api_key: API key for OpenRouter
            temperature: Sampling temperature
            max_tokens: Maximum tokens to generate
            top_p: Top-p sampling parameter
            site_url: Referer URL for OpenRouter
            app_name: Application name for OpenRouter
            max_reasoning_tokens: Maximum reasoning tokens (for models that support it)
            cache: Whether to enable caching
            **kwargs: Additional parameters
        """
        # Initialize parent class first
        super().__init__(model=model, cache=cache, **kwargs)

        logger.info(
            f"Initialized OpenRouterDSPyLM with model: {model}, provider: {self.provider}"
        )
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.top_p = top_p
        self.site_url = site_url
        self.app_name = app_name
        self.max_reasoning_tokens = max_reasoning_tokens

        # Create underlying AI service
        config = AIExecutionConfig(
            api_key=api_key or "",  # AIExecutionConfig requires non-None
            model_id=model,
            temperature=temperature,
            max_tokens=max_tokens,
            max_reasoning_tokens=max_reasoning_tokens,
        )

        # Create service and set site_url/app_name after initialization
        self._service = OpenRouterAIService(config)
        self._service.site_url = site_url
        self._service.app_name = app_name

        # Track history for DSPy compatibility
        self.history: list[dict[str, Any]] = []

        # Initialize cache if enabled
        if cache:
            self._cache: dict[str, Any] = {}

    def _request(self, messages: list[dict[str, str]], **kwargs: Any) -> str:
        """
        Internal request method that DSPy might call directly.
        """
        logger.info("OpenRouterDSPyLM._request called")
        # Convert messages to prompt if needed
        if messages and isinstance(messages, list):
            prompt = str(messages[-1].get("content", ""))
        else:
            prompt = str(messages)
        return str(self.basic_request(prompt, **kwargs))

    def basic_request(self, prompt: str, **kwargs: Any) -> str:
        """
        Make a basic completion request to OpenRouter with exponential backoff retry.

        Args:
            prompt: The prompt to send to the model
            **kwargs: Additional parameters (temperature, max_tokens, etc.)

        Returns:
            The model's response as a string
        """
        # Manual implementation of exponential backoff to satisfy mypy
        max_tries = 3
        base_delay = 1.0

        for attempt in range(max_tries):
            try:
                return self._basic_request_impl(prompt, **kwargs)
            except Exception as e:
                if attempt == max_tries - 1:
                    # Last attempt failed, re-raise
                    raise
                # Exponential backoff with jitter
                delay = base_delay * (2**attempt) + (time.time() % 1)
                logger.warning(
                    f"Request failed (attempt {attempt + 1}/{max_tries}), retrying in {delay:.2f}s: {e}"
                )
                time.sleep(delay)

        # This should never be reached due to the raise above
        raise RuntimeError("Unexpected retry logic error")

    def _basic_request_impl(self, prompt: str, **kwargs: Any) -> str:
        """Internal implementation of basic_request without retry logic."""
        logger.info(
            f"OpenRouterDSPyLM.basic_request called with prompt: {prompt[:50]}..."
        )

        # Merge instance settings with call-time kwargs
        all_kwargs = {
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
            **self.kwargs,
            **kwargs,
        }

        # Create messages in OpenAI format (for basic_request/sync calls)
        messages = [{"role": "user", "content": prompt}]

        # Call the underlying service
        try:
            result = self._service.call_chat_completion(
                messages=messages, model=self.model, params=all_kwargs
            )

            # Extract the response text
            response_text = result["message"].get("content", "")

            # Track in DSPy history format for training data
            history_entry = {
                "messages": messages,
                "outputs": [response_text],
                "usage": result.get("usage", {}),
                "model": self.model,
                "timestamp": time.time(),
            }
            self.history.append(history_entry)

            return str(response_text)

        except Exception as e:
            logger.error(f"OpenRouter request failed: {e}")
            raise

    def request(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        """
        Make a structured request to OpenRouter.

        Args:
            prompt: The prompt to send to the model
            **kwargs: Additional parameters

        Returns:
            Structured response with metadata
        """
        start_time = time.time()

        try:
            completion = self.basic_request(prompt, **kwargs)

            # Estimate tokens (basic approximation)
            prompt_tokens = self._estimate_tokens(prompt)
            completion_tokens = self._estimate_tokens(completion)

            return {
                "prompt": prompt,
                "choices": [{"text": completion, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
                "model": self.model,
                "latency": time.time() - start_time,
            }

        except Exception as e:
            return {
                "prompt": prompt,
                "choices": [{"text": "", "finish_reason": "error"}],
                "error": str(e),
                "model": self.model,
                "latency": time.time() - start_time,
            }

    def __call__(
        self,
        prompt: str | None = None,
        only_completed: bool = True,
        return_sorted: bool = False,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """
        Generate completions for a prompt.

        Args:
            prompt: The prompt to send to the model
            only_completed: Whether to filter out failed completions
            return_sorted: Whether to sort results (not applicable for single generation)
            **kwargs: Additional parameters including 'n' for multiple generations

        Returns:
            List of completion dictionaries
        """
        logger.debug("=== DSPy __call__ DEBUG ===")
        logger.debug(f"prompt type: {type(prompt)}, value: {repr(prompt)}")
        logger.debug(f"only_completed: {only_completed}")
        logger.debug(f"return_sorted: {return_sorted}")
        logger.debug(f"kwargs keys: {list(kwargs.keys())}")
        logger.debug(f"kwargs: {kwargs}")
        logger.debug("=========================")

        # Handle prompt from kwargs if not provided as positional arg
        if prompt is None:
            prompt = kwargs.pop("prompt", "")

        logger.info(f"Final prompt after processing: '{prompt}'")

        n = kwargs.pop("n", 1)

        # Check cache if enabled
        if self.cache and hasattr(self, "_cache"):
            cache_key = self._get_cache_key(prompt, kwargs)
            if cache_key in self._cache:
                logger.debug(f"Returning cached result for prompt: {prompt[:50]}...")
                return list(self._cache[cache_key])  # Ensure we return a list

        completions = []

        for i in range(n):
            try:
                logger.debug(
                    f"Generating completion {i+1}/{n} for prompt: {prompt[:50]}..."
                )
                text = self.basic_request(prompt, **kwargs)

                # Add the completion in DSPy's expected format
                completions.append({"text": text, "finish_reason": "stop"})

            except Exception as e:
                logger.error(f"Error generating completion {i+1}/{n}: {e}")
                # CRITICAL: Re-raise the exception instead of silently continuing
                # This prevents infinite loops when model is unavailable
                raise

        # Sort if requested (mainly for multi-generation with scores)
        if return_sorted and len(completions) > 1:
            completions = sorted(
                completions, key=lambda x: x.get("score", 0), reverse=True
            )

        # Cache results if enabled
        if self.cache and completions:
            if not hasattr(self, "_cache"):
                self._cache = {}
            cache_key = self._get_cache_key(prompt, kwargs)
            self._cache[cache_key] = completions

        return completions

    async def stream(self, prompt: str, **kwargs: Any) -> Any:
        """
        Stream responses from OpenRouter.

        Args:
            prompt: The prompt to send to the model
            **kwargs: Additional parameters

        Yields:
            Token strings as they arrive
        """
        messages = [{"role": "user", "content": prompt}]

        # Use the async streaming method from the service
        async for chunk in self._service.stream_chat_completion(messages, **kwargs):
            if chunk.delta_content:
                yield chunk.delta_content

    def _get_cache_key(self, prompt: str, kwargs: dict[str, Any]) -> str:
        """Generate a cache key from prompt and kwargs."""
        import hashlib

        key_parts = [prompt, str(sorted(kwargs.items()))]
        key_str = "|".join(key_parts)
        return hashlib.md5(key_str.encode()).hexdigest()

    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count for text."""
        # Simple estimation using CHARS_PER_TOKEN constant
        return len(text) // CHARS_PER_TOKEN

    def get_provider_info(self) -> dict[str, Any]:
        """
        Get information about the OpenRouter provider.

        Returns:
            Dictionary containing provider information
        """
        return {
            "provider": "openrouter",
            "base_url": "https://openrouter.ai/api/v1",
            "model": self.model,
            "supports_streaming": True,
            "supports_reasoning_tokens": self.max_reasoning_tokens is not None,
            "site_url": self.site_url,
            "app_name": self.app_name,
        }

    def list_models(self) -> list[dict[str, Any]]:
        """
        List available models from OpenRouter.

        Returns:
            List of available model dictionaries
        """
        try:
            return self._service.list_models()
        except Exception as e:
            logger.error(f"Failed to list models: {e}")
            return []

    def infer_provider(self) -> str:
        """
        Infer the provider for DSPy compatibility.

        Returns:
            Provider name
        """
        return "custom"  # Must return "custom" to prevent LiteLLM usage

    def get_convo_length(self, convo: str) -> int:
        """
        Get conversation length in tokens.

        Args:
            convo: Conversation text

        Returns:
            Estimated token count
        """
        return self._estimate_tokens(convo)

    def forward(self, **kwargs: Any) -> Any:
        """
        Forward method for DSPy compatibility.

        This is the primary method DSPy uses for generation.
        """
        # Extract prompt from kwargs
        prompt = kwargs.pop("prompt", "")
        if not prompt:
            # Try to find prompt in other common locations
            if "messages" in kwargs:
                messages = kwargs["messages"]
                if messages and isinstance(messages, list):
                    prompt = messages[-1].get("content", "")

        logger.debug(f"OpenRouterDSPyLM.forward called with prompt: {prompt[:50]}...")

        # DSPy expects the response text directly from forward.
        # Validate the response to ensure it contains the expected structure.
        completions = self.__call__(prompt, **kwargs)

        # Check if completions is a non-empty list and contains the "text" key
        if (
            isinstance(completions, list)
            and completions
            and isinstance(completions[0], dict)
            and "text" in completions[0]
        ):
            return completions[0]["text"]

        # Fallback to returning an empty string if conditions are not met
        logger.warning("Invalid or empty completions received; returning empty string.")
        return ""

    async def aforward(self, **kwargs: Any) -> Any:
        """
        Async forward method for DSPy compatibility.

        This is the primary async method DSPy uses for generation.
        """
        logger.debug(
            f"OpenRouterDSPyLM.aforward called with kwargs: {list(kwargs.keys())}"
        )
        # For now, run the sync version in an executor
        # This matches how DSPy's default LM handles async
        import asyncio

        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.forward, **kwargs)

    async def acall(
        self,
        prompt: str | None = None,
        messages: list[dict[str, str]] | None = None,
        **kwargs: Any,
    ) -> list[dict[str, Any]]:
        """
        Async version matching DSPy's signature.
        """
        logger.debug("=== DSPy acall DEBUG ===")
        logger.debug(f"prompt type: {type(prompt)}, value: {repr(prompt)}")
        logger.debug(f"messages type: {type(messages)}, value: {repr(messages)}")
        logger.debug(f"kwargs keys: {list(kwargs.keys())}")
        logger.debug(f"kwargs: {kwargs}")
        logger.debug("======================")

        # acall does the complete request with the messages
        if messages:
            try:
                result = self._service.call_chat_completion(
                    messages=messages,
                    model=self.model,
                    params={
                        "temperature": self.temperature,
                        "max_tokens": self.max_tokens,
                        "top_p": self.top_p,
                        **kwargs,
                    },
                )

                # Return in DSPy format
                response_text = result["message"].get("content", "")

                # Track in DSPy history for training data
                history_entry = {
                    "messages": messages,
                    "outputs": [response_text],
                    "usage": result.get("usage", {}),
                    "model": self.model,
                    "timestamp": time.time(),
                }
                self.history.append(history_entry)

                return [{"text": response_text, "finish_reason": "stop"}]

            except Exception as e:
                logger.error(f"OpenRouter acall request failed: {e}")
                # CRITICAL: Re-raise the exception so the system knows it failed
                # Returning empty text causes silent failures and infinite loops!
                raise

        # If no messages, return empty
        return []
