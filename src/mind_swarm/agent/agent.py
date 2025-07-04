"""
Module: mindswarm/agents/stateless_agent.py
Purpose: AI agent implementation for specialized task handling

Stateless Agent implementation that works with the new stateless AILoop.
This agent doesn't manage sessions or use delegates - it simply processes
messages through the AI loop and returns results directly.

Key Components:
- StatelessAgent:

Usage:
    statelessagent = StatelessAgent()
    result = statelessagent.process_message()

Dependencies:
- logging

Related:
- See docs/archive/refactor_tracking/REFACTOR_CODE_MAP_SUMMARY.md
- See docs/archive/consolidated_phase2/docs/architecture/stateless_architecture.md

"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any, TypedDict

from mind_swarm.agent.ai_execution.ai_loop import AILoop
from mind_swarm.agent.config import AgentConfig
from mind_swarm.agent.memory.agent_context import AgentContext
from mind_swarm.agent.registry import AgentTypeInfo
from mind_swarm.agent.template_engine import PromptContext, TemplateEngine
from mind_swarm.communication.mailbox import MailboxSystem, get_mailbox
from mind_swarm.core.logging import get_logger


class ProcessMessageResult(TypedDict, total=False):
    """Return type for process_message method."""

    response: str
    tool_calls: list[dict[str, Any]]  # OpenAI tool call format
    finish_reason: str
    agent_state: str
    usage: dict[str, int]  # Token usage stats
    error: str


class ContextUsage(TypedDict):
    """Context usage statistics."""

    tokens_used: int
    max_tokens: int
    message_count: int
    cost: float


class TeamMember(TypedDict):
    """Team member information."""

    agent_id: str
    email: str
    role: str
    specialty: str
    status: str
    joined_at: str


logger = get_logger(__name__)


class Agent:
    """
    An agent that processes messages through the AI loop.
    Each message is processed independently through the AI loop.
    Includes unified template system for dynamic prompts.
    """

    # Class-level template engine (shared across all agents)
    _template_engine: TemplateEngine | None = None

    @classmethod
    def get_template_engine(
        cls, runtime_paths: list[Path] | None = None
    ) -> TemplateEngine:
        """Get or create the shared template engine."""
        if cls._template_engine is None:
            if not runtime_paths:
                # This shouldn't happen in normal operation
                raise RuntimeError("No runtime paths provided for template engine")

            # Use template directories from runtime paths
            template_dirs = []
            for runtime_path in runtime_paths:
                template_dir = runtime_path / "templates"
                if template_dir.exists():
                    template_dirs.append(template_dir)

            if not template_dirs:
                raise RuntimeError(
                    f"No template directories found in runtime paths: {runtime_paths}"
                )

            cls._template_engine = TemplateEngine(template_dirs)
            logger.info(f"Initialized template engine with paths: {template_dirs}")

        return cls._template_engine

    def __init__(
        self,
        config: AgentConfig,
        context: AgentContext,
        ai_loop: AILoop,
        agent_registry_info: AgentTypeInfo | None = None,
        runtime_paths: list[Path] | None = None,
    ) -> None:
        """
        Initialize an agent.

        Args:
            config: Agent configuration
            context: Agent context for storing conversation history
            ai_loop: Stateless AI loop instance
            agent_registry_info: Optional agent info from AgentRegistry for tool filtering
            runtime_paths: Runtime paths for template loading

        Raises:
            ValueError: If any required parameter is None
        """
        if config is None:
            raise ValueError("AgentConfig must not be None")
        if context is None:
            raise ValueError("AgentContext must not be None")
        if ai_loop is None:
            raise ValueError("AILoop instance must not be None")

        self.config = config
        self.context = context
        self.ai_loop = ai_loop
        self.agent_registry_info = agent_registry_info
        self.runtime_paths = runtime_paths or []

        # Initialize agent's own narrative logger FIRST
        from mind_swarm.core.logging import AgentNarrativeLogger

        self._narrative_logger = AgentNarrativeLogger()

        # Update AI loop's agent context to include our narrative logger
        if hasattr(self.ai_loop, "agent_context"):
            self.ai_loop.agent_context["narrative_logger"] = self._narrative_logger

        # Initialize mailbox service reference
        self._mailbox_service: MailboxSystem | None = None

        # Hot reload callback registration
        self._hot_reload_callback: Any = None

        # Flag to track if we need to initialize our prompt
        self._prompt_initialized = False

        # These will be initialized below, but may be None on error
        self.prompt_context: PromptContext | None
        self.template_engine: TemplateEngine | None

        # Initialize unified template support
        try:
            # Initialize prompt context
            logger.debug(f"Initializing prompt context for agent_id={self.agent_id}")
            logger.debug(f"agent_registry_info={self.agent_registry_info}")
            if self.agent_registry_info:
                logger.debug(
                    f"agent_registry_info attributes: {dir(self.agent_registry_info)}"
                )

            self.prompt_context = PromptContext(
                agent_id=self.agent_id,
                project_id=(
                    str(self.context.project_id)
                    if hasattr(self.context, "project_id") and self.context.project_id
                    else "unknown"
                ),
                agent_type=(
                    self.agent_registry_info.agent_type
                    if self.agent_registry_info
                    and hasattr(self.agent_registry_info, "agent_type")
                    else None
                ),
            )

            # Get template engine
            self.template_engine = self.get_template_engine(runtime_paths)
        except Exception as e:
            logger.error(f"Error initializing unified templates: {e}", exc_info=True)
            # Create minimal prompt context to prevent further errors
            self.prompt_context = None
            self.template_engine = None

        # Register dynamic prompt callback
        context.register_dynamic_prompt_callback(self._generate_dynamic_prompt)

        # Register for hot-reload notifications
        self._register_hot_reload()

        logger.info(f"Created stateless agent: {self.agent_id}")

    @property
    def agent_id(self) -> str:
        """Get the agent ID from context."""
        if hasattr(self.context, "agent_id") and self.context.agent_id:
            return self.context.agent_id
        return "unknown"

    async def initialize_prompt(self) -> None:
        """Initialize or reinitialize the agent's system prompt.

        This allows the agent to fully control its own prompt loading,
        making it self-contained for hot reload and other operations.
        """
        try:
            # Get template vars from context metadata
            template_vars = {}
            if hasattr(self.context, "_metadata"):
                template_vars = dict(self.context._metadata)

            # Load our prompt
            system_prompt = await self._load_agent_prompt(template_vars)

            if system_prompt:
                # Update our context
                self.context.set_system_prompt(system_prompt)

                # Update our config
                self.config.system_prompt = system_prompt

                # Log the initialization
                if self._narrative_logger:
                    self._narrative_logger.log_system_prompt(
                        agent_id=self.agent_id,
                        system_prompt=system_prompt,
                    )

                self._prompt_initialized = True
                logger.info(f"Agent {self.agent_id} initialized system prompt")
            else:
                logger.warning(f"Agent {self.agent_id} failed to load system prompt")

        except Exception as e:
            logger.error(f"Failed to initialize prompt for agent {self.agent_id}: {e}")
            raise

    async def process_message(
        self,
        message: str,
        on_stream_chunk: Callable[[str], Any] | None = None,
        **kwargs: Any,
    ) -> ProcessMessageResult:
        """
        Process a message through the AI loop.

        Args:
            message: The message to process
            on_stream_chunk: Optional callback for streaming chunks
            **kwargs: Additional parameters (temperature, max_tokens, etc.)

        Returns:
            The AI response - either a string or a dict with response/tool_calls
        """
        logger.debug(
            f"Agent {self.agent_id} process_message called with: {message[:100]}..."
        )

        # Ensure prompt is initialized before processing
        if not self._prompt_initialized:
            logger.warning(
                f"Agent {self.agent_id} prompt not initialized, initializing now"
            )
            await self.initialize_prompt()

        try:
            # Extract generation parameters from kwargs
            generation_params = {}

            # Override config defaults with provided parameters
            if "temperature" in kwargs:
                generation_params["temperature"] = kwargs["temperature"]
            elif "temperature" in self.config.generation_params:
                generation_params["temperature"] = self.config.generation_params[
                    "temperature"
                ]

            if "max_tokens" in kwargs:
                generation_params["max_tokens"] = kwargs["max_tokens"]
            elif "max_tokens" in self.config.generation_params:
                generation_params["max_tokens"] = self.config.generation_params[
                    "max_tokens"
                ]

            # Extract store_messages parameter if provided
            store_messages = kwargs.get("store_messages", True)

            # Extract response_format if provided
            response_format = kwargs.get("response_format", None)

            # Get filtered tools for this agent
            tools = self._get_agent_tools()

            # Process through stateless AI loop with agent-specific tools
            result = await self.ai_loop.process_with_context(
                message=message,
                context_provider=self.context,
                on_stream_chunk=on_stream_chunk,
                tools=tools,  # Pass filtered tools
                store_messages=store_messages,
                response_format=response_format,
                **generation_params,
            )

            # Track token usage if available
            if result.get("usage"):
                try:
                    from mind_swarm.core.token_usage_tracker import get_usage_tracker

                    tracker = get_usage_tracker()

                    usage_data = result["usage"]

                    # Log detailed token breakdown
                    logger.debug(
                        f"Token usage - Total: {usage_data.get('total_tokens', 0)}, "
                        f"Prompt: {usage_data.get('prompt_tokens', 0)}, "
                        f"Completion: {usage_data.get('completion_tokens', 0)}, "
                        f"Reasoning: {usage_data.get('reasoning_tokens', 0)}, "
                        f"Cached: {usage_data.get('cached_tokens', 0)}"
                    )

                    tracker.record_usage(
                        agent_id=self.agent_id,
                        project_id=self.context.project_id or "unknown",
                        model=self.ai_loop.config.model_id,
                        provider=self.ai_loop.config.provider,
                        prompt_tokens=usage_data.get("prompt_tokens", 0),
                        completion_tokens=usage_data.get("completion_tokens", 0),
                        reasoning_tokens=usage_data.get("reasoning_tokens", 0),
                        metadata={
                            "message_preview": message[:100],
                            "total_tokens": usage_data.get("total_tokens", 0),
                            "cached_tokens": usage_data.get("cached_tokens", 0),
                        },
                    )
                except Exception as e:
                    logger.warning(f"Failed to track token usage: {e}")

            # Handle the result
            if result.get("error"):
                # Return error information
                return {
                    "response": result.get("response", ""),
                    "error": result["error"],
                    "finish_reason": result.get("finish_reason", "error"),
                    "agent_state": result.get("agent_state", "WAIT_FOR_MAIL"),
                }
            elif result.get("tool_calls"):
                # Return full result for tool calls
                return {
                    "response": result["response"],
                    "tool_calls": result["tool_calls"],
                    "finish_reason": result["finish_reason"],
                    "agent_state": result.get("agent_state", "WAIT_FOR_MAIL"),
                    "usage": result.get("usage") or {},  # Include usage data
                }
            else:
                # Return full result for consistency
                return {
                    "response": result["response"],
                    "finish_reason": result.get("finish_reason", "stop"),
                    "agent_state": result.get("agent_state", "WAIT_FOR_MAIL"),
                    "usage": result.get("usage") or {},  # Include usage data
                }

        except Exception as e:
            logger.error(f"Error processing message: {e}")
            # Return error information
            return {
                "response": "",
                "error": str(e),
                "finish_reason": "error",
                "agent_state": "WAIT_FOR_MAIL",
            }

    async def get_context_messages(self) -> list:
        """
        Get the current conversation history.

        Returns:
            List of message dictionaries
        """
        return self.context.retrieve_messages()

    async def clear_context(self) -> None:
        """Clear the conversation history."""
        # Clear by retrieving and not storing
        messages = self.context.retrieve_messages()

        # Keep only system message if present
        system_messages = [msg for msg in messages if msg.get("role") == "system"]

        # Re-initialize context with system message
        if hasattr(self.context, "clear"):
            self.context.clear()
            for msg in system_messages:
                self.context.store_message(msg)
        else:
            logger.warning("Context does not support clear operation")

    @property
    def system_prompt(self) -> str:
        """Get the system prompt."""
        return self.config.system_prompt

    def set_mailbox_service(self, mailbox_service: "MailboxSystem") -> None:
        """
        Set the mailbox service for dynamic prompt updates.

        Args:
            mailbox_service: The mailbox service instance
        """
        self._mailbox_service = mailbox_service

    def _log_model_config(
        self,
        model_name: str,
        provider: str,
        temperature: float,
        max_tokens: int | None,
    ) -> None:
        """Log model configuration using agent's own narrative logger."""
        if self._narrative_logger:
            # Get model capabilities for comprehensive logging
            capabilities = None
            context_limit = None
            try:
                from mind_swarm.ai_models.model_capabilities import (
                    get_model_capabilities,
                    get_model_context_length,
                )

                # Get full capabilities dict
                capabilities = str(get_model_capabilities(model_name))

                # Get context limit
                context_limit = get_model_context_length(model_name)
            except Exception as e:
                logger.debug(f"Could not get model capabilities for logging: {e}")

            self._narrative_logger.log_model_config(
                agent_id=self.agent_id,
                model_name=model_name,
                provider=provider,
                temperature=temperature,
                max_tokens=max_tokens,
                capabilities=capabilities,
                context_limit=context_limit,
            )

    def log_awakening(self, reason: str) -> None:
        """Log agent awakening."""
        if self._narrative_logger:
            agent_type = (
                self.agent_registry_info.agent_type
                if self.agent_registry_info
                and hasattr(self.agent_registry_info, "agent_type")
                else "unknown"
            )
            self._narrative_logger.log_agent_awakening(
                self.agent_id, agent_type, reason
            )

    def log_completion(self, reason: str) -> None:
        """Log agent completion."""
        if self._narrative_logger:
            self._narrative_logger.log_agent_thinking(
                self.agent_id, f"Agent marked as complete: {reason}"
            )

    async def _generate_dynamic_prompt(self) -> str | None:
        """
        Generate dynamic prompt using the unified template system.

        This uses rich Jinja2 templates that can include contacts,
        context usage, and other dynamic information.
        """
        # Check if template system was initialized properly
        if not self.prompt_context or not self.template_engine:
            logger.debug(
                "Template system not initialized, falling back to simple prompt"
            )
            # Simple fallback
            unread_count = 0
            try:
                if self._mailbox_service:
                    mailbox = get_mailbox()
                    unread_count = mailbox.get_unread_count(self.agent_id)
            except Exception:
                pass
            return f"[Status] Time: {datetime.now().strftime('%H:%M')} | Unread: {unread_count}"

        try:
            # Check if agent has a dynamic template configured
            dynamic_template = None
            if hasattr(self, "agent_registry_info") and self.agent_registry_info:
                dynamic_template = getattr(
                    self.agent_registry_info, "dynamic_template", None
                )

            # If no dynamic template is configured, return None
            if not dynamic_template:
                logger.debug(
                    f"No dynamic template configured for agent {self.agent_id}"
                )
                return None

            # Get unread message count
            unread_count = 0
            agent_email = self.prompt_context.static_context.get("agent_email")
            if self._mailbox_service and agent_email:
                try:
                    mailbox = get_mailbox()
                    unread_count = mailbox.get_unread_count(agent_email)
                except Exception as e:
                    logger.debug(f"Failed to get unread count: {e}")

            # Build universal context that all agents have access to
            # Templates decide what to display

            # Project manager email (all agents in a project have one)
            project_manager_email = None
            if hasattr(self.context, "project_id") and self.context.project_id:
                project_manager_email = (
                    f"project_manager@{self.context.project_id}.local.mind_swarm.ai"
                )
                logger.debug(
                    f"Set project_manager_email for {self.agent_id} in project {self.context.project_id}: {project_manager_email}"
                )

            # User email (if this agent is interacting with a user)
            user_email = None
            if hasattr(self.context, "get_metadata"):
                user_email = self.context.get_metadata("user_email")
                if user_email:
                    logger.debug(f"Found user_email in metadata: {user_email}")

            # Task manager email (if this agent is part of a team)
            task_manager_email = None
            if hasattr(self.context, "get_metadata"):
                task_manager_id = self.context.get_metadata("task_manager_id")
                if task_manager_id and hasattr(self.context, "project_id"):
                    task_manager_email = f"{task_manager_id}@{self.context.project_id}.local.mind_swarm.ai"
                    logger.debug(
                        f"Found task_manager_id in metadata: {task_manager_id}"
                    )

            # Team members - load from task if agent has task_id
            team_members = []

            # Available contacts in project - from mailbox registry
            available_contacts = []
            try:
                mailbox = get_mailbox()
                registry = mailbox.get_registry()
                if hasattr(self.context, "project_id") and self.context.project_id:
                    project_emails = registry.list_project_mailboxes(
                        self.context.project_id
                    )
                    # Convert to simpler format for templates
                    for email in project_emails:
                        # Skip self
                        if email == agent_email:
                            continue
                        info = registry.get_mailbox_info(email)
                        if info:
                            contact = {
                                "email": email,
                                "agent_id": info.agent_id,
                                "agent_type": (
                                    info.metadata.get("agent_type", "unknown")
                                    if info.metadata
                                    else "unknown"
                                ),
                            }
                            available_contacts.append(contact)
                    logger.debug(
                        f"Agent {self.agent_id} has {len(available_contacts)} available contacts in project"
                    )
            except Exception as e:
                logger.debug(f"Failed to get available contacts: {e}")

            # Check if this agent has a task_id (Task Manager or team member)
            if hasattr(self.context, "get_metadata"):
                # Template vars are stored directly in metadata, not under 'template_vars'
                task_id = self.context.get_metadata("task_id")
                logger.debug(
                    f"Agent {self.agent_id} checking for task_id in metadata: {task_id}"
                )

                if task_id:
                    # This agent is part of a task - load team from task
                    team_members = await self._get_task_team_members()
                    logger.debug(
                        f"Agent {self.agent_id} _get_task_team_members returned {len(team_members)} members"
                    )
                    if team_members:
                        agent_type = (
                            self.agent_registry_info.agent_type
                            if self.agent_registry_info
                            and hasattr(self.agent_registry_info, "agent_type")
                            else "unknown"
                        )
                        logger.debug(
                            f"{agent_type} {self.agent_id} loaded {len(team_members)} team members from task {task_id}"
                        )
                    else:
                        logger.debug(
                            f"Agent {self.agent_id} has task_id {task_id} but no team members found"
                        )
                else:
                    logger.debug(f"Agent {self.agent_id} has no task_id in metadata")

            # Debug: Log all metadata keys
            if hasattr(self.context, "_metadata"):
                logger.debug(
                    f"All metadata keys for {self.agent_id}: {list(self.context._metadata.keys())}"
                )

            # Get task info if we have task_id
            task_info = None
            if hasattr(self.context, "get_metadata"):
                task_id = self.context.get_metadata("task_id")
                if task_id:
                    task_metadata = await self._get_task_metadata()
                    if task_metadata:
                        # Extract key task info for display
                        # Get task name from cached task object or metadata
                        task_name = self.context.get_metadata("task_name")
                        if not task_name and hasattr(self, "_cached_task"):
                            task_name = self._cached_task.name
                        if not task_name:
                            task_name = "Unknown Task"

                        task_description = ""
                        if hasattr(self, "_cached_task"):
                            task_description = self._cached_task.description

                        task_info = {
                            "id": task_id,
                            "name": task_name,
                            "status": task_metadata.get("status", "unknown"),
                            "description": task_description,
                        }
                        logger.debug(
                            f"Agent {self.agent_id} loaded task info: {task_info['name']} (status: {task_info['status']})"
                        )

            # Update dynamic context with universal variables
            # Templates will decide what to show
            logger.debug(
                f"Dynamic context for {self.agent_id}: project_manager_email={project_manager_email}, user_email={user_email}"
            )

            # Debug agent_id
            logger.debug(
                f"Agent registry info: {self.agent_registry_info}, agent_id for template: {self.agent_id}"
            )

            self.prompt_context.update_dynamic(
                agent_id=self.agent_id,  # Add agent_id for template comparison
                timestamp=datetime.now().isoformat(),
                unread_count=unread_count,
                context_usage=await self._get_context_usage(),
                active_tasks=self._get_active_tasks(),
                project_id=(
                    self.context.project_id
                    if hasattr(self.context, "project_id")
                    else None
                ),
                agent_type=(
                    self.agent_registry_info.agent_type
                    if self.agent_registry_info
                    and hasattr(self.agent_registry_info, "agent_type")
                    else None
                ),
                agent_email=agent_email,
                # Universal contacts - templates decide which to display
                project_manager_email=project_manager_email,
                user_email=user_email,
                task_manager_email=task_manager_email,
                team_members=team_members,
                available_contacts=available_contacts,  # All available mailboxes in project
                task_info=task_info,  # Add task info for debugging
            )

            # Add any agent-specific data methods can be called here
            # For now, we keep it simple and let templates work with the universal context

            # Render dynamic prompt (we know dynamic_template exists from earlier check)
            logger.debug(f"Using configured dynamic template: {dynamic_template}")
            full_context = self.prompt_context.get_full_context()
            logger.debug(f"Template context keys: {list(full_context.keys())}")
            try:
                dynamic_prompt = self.template_engine.render_static_prompt(
                    template_name=dynamic_template, context=full_context
                )
            except Exception as e:
                logger.warning(
                    f"Failed to render dynamic template {dynamic_template}: {e}"
                )
                # Return None instead of falling back
                return None

            # Log to narrative logger if available
            try:
                narrative_logger = self._narrative_logger
                # Use the agent_id from context which has the correct instance ID
                agent_id_for_logging = (
                    self.context.agent_id
                    if hasattr(self.context, "agent_id") and self.context.agent_id
                    else self.agent_id
                )

                # Get token usage for status display
                custom_info = {}
                try:
                    from mind_swarm.core.token_usage_tracker import get_usage_tracker

                    tracker = get_usage_tracker()
                    agent_usage = tracker.get_agent_usage(self.agent_id)
                    if agent_usage and agent_usage.get("usage"):
                        usage_data = agent_usage["usage"]
                        total_tokens = usage_data.get("total_tokens", 0)
                        cost = agent_usage.get("cost", 0.0)
                        if total_tokens > 0:
                            custom_info["tokens"] = f"{total_tokens:,}"
                            if cost > 0:
                                custom_info["cost"] = f"${cost:.4f}"
                except Exception as e:
                    logger.debug(f"Could not get token usage for status: {e}")

                narrative_logger.update_agent_status(
                    agent_id=agent_id_for_logging,
                    unread_messages=unread_count,
                    custom_info=custom_info if custom_info else None,
                )
                if dynamic_prompt:
                    narrative_logger.log_agent_prompt(
                        agent_id=agent_id_for_logging,
                        prompt=f"[DYNAMIC STATUS]\n{dynamic_prompt}",
                    )
            except Exception as e:
                logger.debug(f"Failed to log to narrative logger: {e}")

            return dynamic_prompt

        except Exception as e:
            import traceback

            logger.error(f"Error generating dynamic prompt: {e}")
            logger.error(f"Full traceback:\n{traceback.format_exc()}")
            # Return None instead of fallback status
            return None

    def _get_agent_tools(self) -> list[dict[str, Any]] | None:
        """
        Get filtered tools for this agent based on registry configuration.

        Returns:
            List of tool definitions for this agent, or None to use all tools
        """
        logger.info(f"Agent {self.agent_id}: _get_agent_tools() called")

        if not self.agent_registry_info:
            # No registry info, use all tools (fallback behavior)
            logger.warning(f"Agent {self.agent_id}: No registry info, using all tools")
            return None

        try:
            from mind_swarm.tools.tool_registry import get_tool_registry

            tool_registry = get_tool_registry()
            logger.info(
                f"Agent {self.agent_id}: Got tool registry with {tool_registry.get_available_tool_count()} tools"
            )

            # Get filtered tools based on agent's tool_sets (directory-based filtering)
            if (
                hasattr(self.agent_registry_info, "tool_sets")
                and self.agent_registry_info.tool_sets
            ):
                from pathlib import Path

                filtered_tools = []
                all_tools = tool_registry.get_all_tools()
                logger.info(
                    f"Agent {self.agent_id}: Found {len(all_tools)} total tools, filtering by tool_sets: {self.agent_registry_info.tool_sets}"
                )

                # Filter tools based on agent's tool_sets (which map to directory names)
                for _, tool in all_tools.items():
                    # Extract the tool's directory from its source path
                    source_path = tool.get("_source_path", "")
                    if source_path:
                        # Get the parent directory name (e.g., "communication" from ".../tools/communication/send_mail.yaml")
                        tool_dir = Path(source_path).parent.name

                        # Check if the tool's directory matches any of the agent's tool_sets
                        if tool_dir in self.agent_registry_info.tool_sets:
                            filtered_tools.append(tool)

                logger.info(
                    f"Agent {self.agent_id}: Filtered {len(filtered_tools)} tools from tool_sets: {self.agent_registry_info.tool_sets}"
                )
            else:
                # No tool_sets specified, use all tools (fallback behavior)
                filtered_tools = list(tool_registry.get_all_tools().values())
                logger.info(
                    f"Agent {self.agent_id}: No tool_sets specified, using all {len(filtered_tools)} tools"
                )

            # Convert tools to OpenRouter tool definitions
            tool_definitions = []
            for tool in filtered_tools:
                # All tools are now dict-based
                if isinstance(tool, dict):
                    schema = tool.get("parameters_schema", {})

                    tool_def = {
                        "type": "function",
                        "function": {
                            "name": tool.get("name", "unknown"),
                            "description": tool.get("description", ""),
                            "parameters": schema,
                        },
                    }
                    tool_definitions.append(tool_def)

            logger.info(
                f"Agent {self.agent_id}: Using {len(tool_definitions)} filtered tools"
            )
            return tool_definitions

        except Exception as e:
            logger.error(f"Failed to get filtered tools for agent {self.agent_id}: {e}")
            # Fallback to all tools on error
            return None

    async def _get_context_usage(self) -> ContextUsage | None:
        """Get context usage statistics."""
        try:
            if hasattr(self.context, "get_token_count"):
                token_count = self.context.get_token_count()
                max_tokens = getattr(self.context, "max_tokens", 100000)

                # Estimate cost (rough approximation)
                cost_per_1k = 0.003  # Example rate
                estimated_cost = (token_count / 1000) * cost_per_1k

                return {
                    "tokens_used": token_count,
                    "max_tokens": max_tokens,
                    "message_count": len(self.context.retrieve_messages()),
                    "cost": estimated_cost,
                }
        except Exception as e:
            logger.debug(f"Error getting context usage: {e}")

        return None

    def _get_active_tasks(self) -> list[dict[str, str]]:
        """Get list of active tasks (placeholder for future implementation)."""
        # This would integrate with a task tracking system
        return []

    async def _get_task_metadata(self) -> dict[str, Any] | None:
        """Get task metadata if agent has task_id.

        Async version that properly loads task metadata.
        """
        try:
            # Get task_id from context metadata
            if not hasattr(self, "context") or not hasattr(
                self.context, "get_metadata"
            ):
                return None

            task_id = self.context.get_metadata("task_id")
            if not task_id:
                return None

            # Get project_id from context
            project_id = self.context.get_metadata("project_id")
            if not project_id:
                return None

            # For now, return None since we need proper storage integration
            # This will be updated when AgentContext gets storage integration
            logger.debug("Task metadata lookup not yet implemented for new storage API")
            return None

        except Exception as e:
            logger.debug(f"Could not load task metadata: {e}")

        return None

    async def _get_task_team_members(self) -> list[TeamMember]:
        """Get team members from the task if this agent has a task_id."""
        # Simple: if agent has task_id, load team members from task metadata
        # Templates decide what to display

        task_metadata = await self._get_task_metadata()
        if not task_metadata:
            return []

        team_members_dict = task_metadata.get("team_members", {})
        if not team_members_dict:
            return []

        # Convert to list format expected by templates
        team: list[TeamMember] = []
        for member_id, member_info in team_members_dict.items():
            member: TeamMember = {
                "agent_id": member_id,
                "email": member_info.get("email", ""),
                "role": member_info.get("role", "Unknown"),
                "specialty": member_info.get("specialty", ""),
                "status": member_info.get("status", "unknown"),
                "joined_at": member_info.get("joined_at", ""),
            }
            team.append(member)

        return team

    def __repr__(self) -> str:
        """String representation of the agent."""
        return f"Agent(id={self.agent_id}, model={self.config.model_name})"

    def _register_hot_reload(self) -> None:
        """
        Self-register for component hot-reload notifications.
        Agents manage their own hot reload subscriptions.
        """
        try:
            # Try to get the hot reloader from the agent manager
            from mind_swarm.services.agents.agent_manager import get_agent_manager

            agent_manager = get_agent_manager()

            if (
                agent_manager
                and hasattr(agent_manager, "hot_reloader")
                and agent_manager.hot_reloader
            ):
                # Register ourselves with the hot reloader
                self.register_hot_reload(agent_manager.hot_reloader)
                logger.info(f"Agent {self.agent_id} self-registered for hot reload")
            else:
                logger.debug(f"No hot reloader available for agent {self.agent_id}")

        except Exception as e:
            logger.debug(f"Could not self-register for hot-reload: {e}")

    def _on_prompt_changed(self, new_content: str) -> None:
        """
        Handle prompt change notification.
        Rebuilds the complete system prompt including shared components.

        Args:
            new_content: The new prompt content (not used directly)
        """
        try:
            logger.info(f"🔥 Agent {self.agent_id} received prompt update notification")

            # We need to rebuild the complete prompt with all shared components
            # This requires access to the prompt system
            from mind_swarm.services.agents.agent_manager import get_agent_manager

            agent_manager = get_agent_manager()

            if not agent_manager or not hasattr(agent_manager, "prompt_system"):
                logger.warning(
                    "Cannot rebuild prompt - no agent manager or prompt system available"
                )
                return

            # Rebuild the complete prompt using the prompt system
            if self.agent_registry_info and hasattr(
                self.agent_registry_info, "prompt_file"
            ):
                prompt_file = self.agent_registry_info.prompt_file
                if prompt_file.endswith(".prompt.md"):
                    name = prompt_file[:-10]  # Remove .prompt.md

                    # Get the fully assembled prompt with shared components
                    try:
                        new_system_prompt = (
                            agent_manager.prompt_system.get_formatted_prompt(
                                category="agents",
                                name=name,
                                include_shared=True,
                                model_name=self.config.model_name,
                                agent_tool_sets=(
                                    self.agent_registry_info.tool_sets
                                    if self.agent_registry_info
                                    else None
                                ),
                            )
                        )

                        # Update the system prompt in the context
                        self.context.set_system_prompt(new_system_prompt)

                        # Log preview of new prompt
                        preview = new_system_prompt[:200].replace("\n", " ")
                        if len(new_system_prompt) > 200:
                            preview += "..."
                        logger.info(
                            f"🔥 Agent {self.agent_id} system prompt rebuilt and updated. Length: {len(new_system_prompt)}, Preview: {preview}"
                        )

                        # Log the full system prompt to narrative log for debugging
                        narrative_logger = self._narrative_logger
                        if narrative_logger:
                            narrative_logger.log_hot_reload(
                                self.agent_id, new_system_prompt
                            )

                    except Exception as e:
                        logger.error(
                            f"Failed to rebuild prompt for agent {self.agent_id}: {e}"
                        )

        except Exception as e:
            logger.error(
                f"Failed to update system prompt for agent {self.agent_id}: {e}"
            )

    def register_hot_reload(self, hot_reloader: Any) -> None:
        """Register this agent with the hot reload system.

        Args:
            hot_reloader: The hot reload system to register with
        """

        def on_component_change(change: Any) -> None:
            """Handle component changes that might affect this agent."""
            # Check if this change affects us
            if change.component_type == "template":
                if self._is_affected_by_dependency("template", change.component_id):
                    self._handle_hot_reload(change)
            elif change.component_type == "knowledge":
                if self._is_affected_by_dependency(
                    "knowledge_pack", change.component_id
                ):
                    self._handle_hot_reload(change)
            elif change.component_type in ["agent", "agent_type"]:
                # Check if this is our agent type
                if (
                    self.agent_registry_info
                    and change.component_id == self.agent_registry_info.agent_type
                ):
                    logger.info(
                        f"Agent {self.agent_id} detected its agent type changed: {change.component_id}"
                    )
                    self._handle_hot_reload(change)

        # Store the callback so we can unregister later if needed
        self._hot_reload_callback = on_component_change

        # Register with the hot reloader
        hot_reloader.add_reload_callback(on_component_change)
        logger.debug(f"Agent {self.agent_id} registered for hot reload")

    def _handle_hot_reload(self, change: Any) -> None:
        """Handle a hot reload event that affects this agent.

        Args:
            change: The component change that triggered the reload
        """
        try:
            # Log to our narrative
            if self._narrative_logger:
                self._narrative_logger.log_dependency_update(
                    self.agent_id,
                    change.component_type,
                    change.component_id,
                    "detected",
                )

            # Update our system prompt directly - no async needed
            logger.info(
                f"Agent {self.agent_id} hot reloading due to {change.component_type} "
                f"'{change.component_id}' change"
            )

            # Regenerate system prompt
            self._reload_system_prompt()

            # Log success
            if self._narrative_logger:
                self._narrative_logger.log_dependency_update(
                    self.agent_id, change.component_type, change.component_id, "applied"
                )

        except Exception as e:
            logger.error(f"Failed to handle hot reload for agent {self.agent_id}: {e}")
            if self._narrative_logger:
                self._narrative_logger.log_dependency_update(
                    self.agent_id, change.component_type, change.component_id, "failed"
                )

    def _reload_system_prompt(self) -> None:
        """Synchronously reload the system prompt from current dependencies."""
        try:
            # Use asyncio.run to call the async method
            import asyncio

            try:
                # If we're already in an event loop, schedule it
                loop = asyncio.get_running_loop()
                # Create a task to reload the prompt
                loop.create_task(self._reload_prompt_async())
                # Don't wait for it - let it run in background
                logger.info(f"Agent {self.agent_id} scheduled prompt reload")
            except RuntimeError:
                # No event loop running, create one
                asyncio.run(self._reload_prompt_async())

        except Exception as e:
            logger.error(f"Failed to reload system prompt for {self.agent_id}: {e}")

    async def _reload_prompt_async(self) -> None:
        """Asynchronously reload the system prompt."""
        try:
            # Get template vars from context metadata
            template_vars = {}
            if hasattr(self.context, "_metadata"):
                template_vars = dict(self.context._metadata)

            # Reload the prompt using our own loading mechanism
            new_prompt = await self._load_agent_prompt(template_vars)

            if new_prompt:
                # Update our context
                self.context.set_system_prompt(new_prompt)

                # Log to narrative
                if self._narrative_logger:
                    self._narrative_logger.log_hot_reload(self.agent_id, new_prompt)

                logger.info(
                    f"Agent {self.agent_id} successfully reloaded system prompt"
                )

        except Exception as e:
            logger.error(f"Failed to reload prompt for agent {self.agent_id}: {e}")

    async def _load_agent_prompt(
        self, template_vars: dict[str, str] | None = None
    ) -> str:
        """Load agent prompt using template system - agent owns this process.

        Args:
            template_vars: Optional template variables to use

        Returns:
            Formatted system prompt
        """
        # Import here to avoid circular imports
        from mind_swarm.agent.prompt_loader import load_agent_prompt as load_prompt_func

        # Get our project ID from context
        project_id = getattr(self.context, "project_id", None)

        # Get tool registry for our tools
        from mind_swarm.tools.tool_registry import get_tool_registry

        tool_registry = get_tool_registry()

        # Prepare config with runtime paths
        config = self.config.__dict__ if hasattr(self.config, "__dict__") else {}
        config["runtime_paths"] = self.runtime_paths

        # Load the prompt with our configuration
        prompt = await load_prompt_func(
            agent_info=self.agent_registry_info,
            template_vars=template_vars,
            agent_id=self.agent_id,
            project_id=project_id,
            config=config,
            tool_registry=tool_registry,
        )

        return prompt

    def _is_affected_by_dependency(
        self, dependency_type: str, dependency_id: str | None
    ) -> bool:
        """Check if this agent is affected by a dependency change.

        Args:
            dependency_type: Type of dependency (template, knowledge_pack)
            dependency_id: ID of the dependency

        Returns:
            True if agent uses this dependency
        """
        try:
            if dependency_type == "template":
                # Check if we use this template
                if self.agent_registry_info and hasattr(
                    self.agent_registry_info, "static_template"
                ):
                    template_path = self.agent_registry_info.static_template
                    # Check if dependency_id matches our template
                    return (
                        dependency_id is not None
                        and template_path is not None
                        and dependency_id in template_path
                    )

            elif dependency_type == "knowledge_pack":
                # Check if we use this knowledge pack
                if self.agent_registry_info and hasattr(
                    self.agent_registry_info, "knowledge_packs"
                ):
                    if dependency_id in self.agent_registry_info.knowledge_packs:
                        return True

                # Check system prompt for knowledge pack references
                # This catches dynamically loaded packs and core packs
                system_prompt = (
                    self.context.get_system_prompt() if self.context else None
                )
                if system_prompt and f"[[{dependency_id}]]" in system_prompt:
                    return True

                # Also check for core knowledge packs that all agents typically use
                # These might be loaded dynamically in templates
                core_packs = [
                    "agent-operating-fundamentals",
                    "mindswarm-basics",
                    "mind_swarm-basics",
                ]
                if dependency_id in core_packs:
                    # Only return True if we have a system prompt (agent is initialized)
                    return bool(system_prompt)

            return False

        except Exception as e:
            logger.warning(f"Error checking dependency for agent {self.agent_id}: {e}")
            # If we can't determine, assume we're affected to be safe
            return True
