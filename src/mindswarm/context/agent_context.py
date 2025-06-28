import json
from typing import Any

from mindswarm.context.provider import ContextProvider
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)

SERIALIZATION_VERSION = "1.0"


class AgentContext(ContextProvider):
    """
    Concrete implementation of ContextProvider for agent-specific context management.
    Handles messages, system prompt, conversation history, and agent metadata.

    Supports dynamic system prompts that can be updated during agent operation,
    with model-aware handling for models that support multiple system messages.
    """

    def __init__(
        self,
        agent_id: str | None = None,
        system_prompt: str | None = None,
        project_id: str | None = None,
    ) -> None:
        self.agent_id = agent_id
        self.project_id = project_id
        self._messages = []
        self._metadata = {"agent_id": agent_id}
        if system_prompt is not None:
            self._metadata["system_prompt"] = system_prompt
        if project_id is not None:
            self._metadata["project_id"] = project_id
        self._context = {}
        self._version = SERIALIZATION_VERSION
        # Model info for model-aware prompt handling
        self._model_info = None
        # Dynamic prompt callback
        self._dynamic_prompt_callback = None

    def store_message(self, message: str | dict[str, Any]) -> None:
        # Ensure message is a dict
        if isinstance(message, str):
            # Convert string messages to proper message dict
            message = {"role": "user", "content": message}
        elif not isinstance(message, dict):
            raise ValueError(f"Message must be a string or dict, got {type(message)}")

        self._messages.append(message)
        logger.info(
            f"🔍 CONTEXT TRACE [{self.agent_id}]: Total stored messages now: {len(self._messages)}"
        )

    async def retrieve_messages(self) -> list[dict[str, Any]]:
        """
        Retrieve all messages including the system prompt(s).

        Handles dynamic system prompts in a model-aware way:
        - For OpenAI models: Uses multiple system messages
        - For other models: Merges dynamic prompt into single system prompt
        """
        messages = []

        # Get static system prompt
        system_prompt = self.get_system_prompt()

        # Get dynamic prompt from callback if registered
        dynamic_prompt = None
        if self._dynamic_prompt_callback:
            logger.info(
                f"🔍 CONTEXT TRACE [{self.agent_id}]: Calling dynamic prompt callback"
            )
            try:
                dynamic_prompt = await self._dynamic_prompt_callback()
                # Log dynamic prompt with preserved formatting
                if dynamic_prompt:
                    logger.info(
                        f"🔍 CONTEXT TRACE [{self.agent_id}]: Dynamic prompt generated"
                    )
                    # Log each line separately to preserve formatting in logs
                    for line in dynamic_prompt.split("\n"):
                        logger.info(f"🔍 CONTEXT TRACE [{self.agent_id}] | {line}")
            except Exception as e:
                logger.error(f"Error calling dynamic prompt callback: {e}")
                dynamic_prompt = None
        else:
            logger.info(
                f"🔍 CONTEXT TRACE [{self.agent_id}]: No dynamic prompt callback registered"
            )

        # ENHANCED LOGGING
        logger.info(f"🔍 CONTEXT TRACE [{self.agent_id}]: Retrieving messages")
        logger.info(
            f"🔍 CONTEXT TRACE [{self.agent_id}]: System prompt exists: {system_prompt is not None}"
        )
        logger.info(
            f"🔍 CONTEXT TRACE [{self.agent_id}]: Dynamic prompt exists: {dynamic_prompt is not None}"
        )
        logger.info(
            f"🔍 CONTEXT TRACE [{self.agent_id}]: Model info: {self._model_info}"
        )

        # Check if model supports multiple system messages using capabilities
        supports_multiple_system = False
        if self._model_info and isinstance(self._model_info, str):
            from mindswarm.core.ai_models import get_ai_model_capabilities

            capabilities = get_ai_model_capabilities(self._model_info)
            # Check for capability - we'll need to add this to model_capabilities.py
            supports_multiple_system = capabilities.get(
                "multiple_system_messages", False
            )
            logger.info(
                f"🔍 CONTEXT TRACE [{self.agent_id}]: Model {self._model_info} supports multiple system messages: {supports_multiple_system}"
            )

        # Add system prompt(s)
        if supports_multiple_system:
            # OpenAI models: Use separate system messages
            if system_prompt:
                # Add static system prompt first
                if isinstance(system_prompt, str):
                    messages.append({"role": "system", "content": system_prompt})
                elif isinstance(system_prompt, dict):
                    if "role" in system_prompt and "content" in system_prompt:
                        messages.append(system_prompt)
                    else:
                        content = system_prompt.get("content", str(system_prompt))
                        messages.append({"role": "system", "content": content})
                else:
                    messages.append({"role": "system", "content": str(system_prompt)})

            # Add dynamic system prompt as second system message
            if dynamic_prompt:
                messages.append({"role": "system", "content": dynamic_prompt})
                logger.info(
                    f"🔍 CONTEXT TRACE [{self.agent_id}]: Added dynamic prompt as separate system message"
                )
        else:
            # Other models: Merge into single system prompt
            combined_prompt = ""
            if system_prompt:
                combined_prompt = str(system_prompt)

            if dynamic_prompt:
                if combined_prompt:
                    # Add separator between static and dynamic
                    combined_prompt += "\n\n---\n\n" + dynamic_prompt
                else:
                    combined_prompt = dynamic_prompt

            if combined_prompt:
                messages.append({"role": "system", "content": combined_prompt})
                if dynamic_prompt:
                    logger.info(
                        f"🔍 CONTEXT TRACE [{self.agent_id}]: Merged dynamic prompt into single system message"
                    )

        # Add all stored messages
        messages.extend(self._messages)

        # ENHANCED LOGGING
        logger.info(
            f"🔍 CONTEXT TRACE [{self.agent_id}]: Total messages: {len(messages)}"
        )
        logger.info(
            f"🔍 CONTEXT TRACE [{self.agent_id}]: Stored messages: {len(self._messages)}"
        )
        if messages:
            logger.info(
                f"🔍 CONTEXT TRACE [{self.agent_id}]: First message role: {messages[0].get('role', 'unknown')}"
            )
            # Log all system messages
            system_count = sum(1 for msg in messages if msg.get("role") == "system")
            logger.info(
                f"🔍 CONTEXT TRACE [{self.agent_id}]: System message count: {system_count}"
            )

        return messages

    def set_metadata(self, key, value):
        self._metadata[key] = value

    def get_metadata(self, key, default=None):
        return self._metadata.get(key, default)

    def get_messages_by_role(self, role):
        # Filter messages by role, handling potential string messages
        messages = []
        for msg in self._messages:
            if isinstance(msg, dict) and msg.get("role") == role:
                messages.append(msg)
            elif isinstance(msg, str):
                # Log a warning for debugging
                logger.warning(f"Found string message instead of dict: {msg[:50]}...")
        return messages

    def get_system_prompt(self):
        return self._metadata.get("system_prompt")

    def set_system_prompt(self, prompt):
        self._metadata["system_prompt"] = prompt

    def register_dynamic_prompt_callback(self, callback):
        """
        Register a callback that returns the dynamic prompt content.
        The callback will be called each time retrieve_messages is called.

        Args:
            callback: A callable that returns a string prompt or None
        """
        self._dynamic_prompt_callback = callback

    def set_model_info(self, model_name):
        """
        Set the model information for model-aware prompt handling.

        Args:
            model_name: The model identifier (e.g., "openai/gpt-4")
        """
        self._model_info = model_name

    def get_conversation_history(self):
        return list(self._messages)

    def clear_messages(self):
        """Clear all stored messages. Used during context compaction."""
        self._messages.clear()
        logger.info(f"🔍 CONTEXT TRACE [{self.agent_id}]: Cleared all messages")

    def set_messages(self, messages):
        """Replace all messages with a new list. Used during context compaction.

        Args:
            messages: List of message dictionaries to set
        """
        if not isinstance(messages, list):
            raise ValueError("Messages must be a list")

        # Validate each message
        for msg in messages:
            if not isinstance(msg, dict):
                raise ValueError(f"Each message must be a dict, got {type(msg)}")
            if "role" not in msg or "content" not in msg:
                raise ValueError("Each message must have 'role' and 'content' fields")

        self._messages = messages.copy()  # Make a copy to avoid external modifications
        logger.info(f"🔍 CONTEXT TRACE [{self.agent_id}]: Set {len(messages)} messages")

    def should_reset(self, policy) -> bool:
        """Check if context should be reset based on policy.

        Args:
            policy: The context policy to check against

        Returns:
            True if context should be reset
        """
        from datetime import datetime, timezone

        if not policy:
            return False

        now = datetime.now(timezone.utc)

        # Check max age
        if hasattr(policy, "max_age") and policy.max_age:
            created_at = self.get_metadata("created_at")
            if created_at:
                # Convert to datetime if it's a string
                if isinstance(created_at, str):
                    created_at = datetime.fromisoformat(
                        created_at.replace("Z", "+00:00")
                    )
                if now - created_at > policy.max_age:
                    return True

        # Check message count
        if hasattr(policy, "max_messages") and policy.max_messages:
            if len(self._messages) > policy.max_messages:
                return True

        # Check idle time
        if hasattr(policy, "reset_on_idle") and policy.reset_on_idle:
            last_activity = self.get_metadata("last_activity")
            if last_activity:
                # Convert to datetime if it's a string
                if isinstance(last_activity, str):
                    last_activity = datetime.fromisoformat(
                        last_activity.replace("Z", "+00:00")
                    )
                if now - last_activity > policy.reset_on_idle:
                    return True

        return False

    # --- Serialization and context methods ---

    def set(self, key, value):
        self._context[key] = value

    def get(self, key, default=None):
        return self._context.get(key, default)

    def keys(self):
        return list(self._context.keys())

    def to_dict(self):
        return dict(self._context)

    @classmethod
    def from_dict(cls, context_dict, version=SERIALIZATION_VERSION):
        obj = cls()
        obj._context = dict(context_dict)
        obj._version = version
        return obj

    def save_to_file(self, file_path):
        data = {"version": self._version, "context": self._context}
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    @classmethod
    def load_from_file(cls, file_path):
        try:
            with open(file_path, encoding="utf-8") as f:
                data = json.load(f)
            if "context" not in data or "version" not in data:
                raise ValueError("Missing required fields in context file")
            obj = cls.from_dict(data["context"], version=data["version"])
            return obj
        except Exception as e:
            raise RuntimeError(f"Failed to load context: {e}") from e
