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

from mindswarm.context.agent_context import AgentContext
from mindswarm.core.communication.mailbox import MailboxSystem, get_mailbox
from mindswarm.core.logging import get_logger, get_narrative_logger
from mindswarm.services.agents.config import AgentConfig
from mindswarm.services.agents.registry import AgentTypeInfo
from mindswarm.services.agents.template_engine import PromptContext, TemplateEngine
from mindswarm.services.ai_execution.ai_loop import AILoop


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

        # Initialize mailbox service reference
        self._mailbox_service: MailboxSystem | None = None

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

        # Register for prompt hot-reload notifications in development
        self._register_prompt_hot_reload()

        logger.info(f"Created stateless agent: {self.agent_id}")

    @property
    def agent_id(self) -> str:
        """Get the agent ID from context."""
        if hasattr(self.context, "agent_id") and self.context.agent_id:
            return self.context.agent_id
        return "unknown"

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
                    from mindswarm.core.token_usage_tracker import get_usage_tracker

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
                    "agent_state": result.get("agent_state", "IDLE"),
                }
            elif result.get("tool_calls"):
                # Return full result for tool calls
                return {
                    "response": result["response"],
                    "tool_calls": result["tool_calls"],
                    "finish_reason": result["finish_reason"],
                    "agent_state": result.get("agent_state", "IDLE"),
                    "usage": result.get("usage") or {},  # Include usage data
                }
            else:
                # Return full result for consistency
                return {
                    "response": result["response"],
                    "finish_reason": result.get("finish_reason", "stop"),
                    "agent_state": result.get("agent_state", "IDLE"),
                    "usage": result.get("usage") or {},  # Include usage data
                }

        except Exception as e:
            logger.error(f"Error processing message: {e}")
            # Return error information
            return {
                "response": "",
                "error": str(e),
                "finish_reason": "error",
                "agent_state": "IDLE",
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
                project_manager_email = f"project_manager@{self.context.project_id}.local.mindswarm.ltngt.ai"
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
                    task_manager_email = f"{task_manager_id}@{self.context.project_id}.local.mindswarm.ltngt.ai"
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
                narrative_logger = get_narrative_logger()
                # Use the agent_id from context which has the correct instance ID
                agent_id_for_logging = (
                    self.context.agent_id
                    if hasattr(self.context, "agent_id") and self.context.agent_id
                    else self.agent_id
                )

                # Get token usage for status display
                custom_info = {}
                try:
                    from mindswarm.core.token_usage_tracker import get_usage_tracker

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
                        agent_name=(
                            self.agent_registry_info.name
                            if self.agent_registry_info
                            and hasattr(self.agent_registry_info, "name")
                            else None
                        ),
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
        if not self.agent_registry_info:
            # No registry info, use all tools (fallback behavior)
            logger.debug(f"Agent {self.agent_id}: No registry info, using all tools")
            return None

        try:
            from mindswarm.tools.tool_registry import get_tool_registry

            tool_registry = get_tool_registry()

            # Get filtered tools based on agent configuration
            filtered_tools = []

            # Get tool_sets from agent registry info
            tool_sets = getattr(self.agent_registry_info, "tool_sets", [])
            if not tool_sets:
                logger.error(
                    f"Agent {self.agent_id}: No tool_sets configured - SECURITY RISK! Defaulting to communication tools only"
                )
                tool_sets = ["communication"]
            else:
                logger.info(
                    f"Agent {self.agent_id}: Filtering tools for tool_sets: {tool_sets}"
                )

                # Get all tools and filter by tool_sets (directory names)
                all_tools = tool_registry.get_all_tools()
                for tool_name, tool in all_tools.items():
                    # Get tool folder (this IS the category)
                    tool_folder = self._get_tool_folder(tool)
                    logger.info(
                        f"  Tool '{tool_name}': folder='{tool_folder}', allowed_tool_sets={tool_sets}"
                    )
                    if tool_folder in tool_sets:
                        filtered_tools.append(tool)
                        logger.info(
                            f"  ✅ Including tool '{tool_name}' from folder '{tool_folder}'"
                        )
                    else:
                        logger.info(
                            f"  ❌ Excluding tool '{tool_name}' from folder '{tool_folder}' (not in {tool_sets})"
                        )

            # Convert tools to OpenRouter tool definitions
            tool_definitions = [
                tool.get_openai_tool_definition() for tool in filtered_tools
            ]

            tool_names = [tool.name for tool in filtered_tools]
            logger.info(
                f"Agent {self.agent_id}: Using {len(tool_definitions)} filtered tools: {tool_names}"
            )
            return tool_definitions

        except Exception as e:
            logger.error(f"Failed to get filtered tools for agent {self.agent_id}: {e}")
            # SECURITY: Never fallback to all tools - return empty list instead
            logger.error(
                f"Agent {self.agent_id}: Tool filtering failed - DENYING ALL TOOLS for security"
            )
            return []

    def _get_tool_folder(self, tool: Any) -> str:
        """Get the folder name this tool lives in under /tools/."""
        try:
            # Get the tool's source file path
            if hasattr(tool, "__file__") and tool.__file__:
                file_path = tool.__file__
            elif hasattr(tool.__class__, "__module__"):
                # Try to get file from module
                import importlib

                try:
                    module = importlib.import_module(tool.__class__.__module__)
                    if hasattr(module, "__file__") and module.__file__:
                        file_path = module.__file__
                    else:
                        return "unknown"
                except Exception:
                    return "unknown"
            else:
                return "unknown"

            # Extract the folder name from the file path
            # e.g., "/path/to/mindswarm-runtime/tools/communication/check_mail.py" -> "communication"
            # e.g., "/path/to/mindswarm-runtime/tools/advanced_communication/reply_mail.py" -> "advanced_communication"
            import os

            path_parts = os.path.normpath(file_path).split(os.sep)

            # Find the "tools" directory and get the next directory
            try:
                tools_index = path_parts.index("tools")
                if tools_index + 1 < len(path_parts):
                    return str(path_parts[tools_index + 1])
            except ValueError:
                pass

            return "unknown"

        except Exception as e:
            logger.debug(f"Error determining tool folder for {tool}: {e}")
            return "unknown"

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

            # Get project path from context
            project_path = self.context.get_metadata("project_path")
            if not project_path:
                return None

            # Load task from storage - now we can just await it!
            from pathlib import Path

            from mindswarm.storage.task_storage import TaskStorage

            storage = TaskStorage(Path(project_path))
            task = await storage.get_task(task_id)

            if task:
                # Store the task object for later use
                self._cached_task = task
                return task.metadata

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

    def _register_prompt_hot_reload(self) -> None:
        """
        Register for prompt hot-reload notifications.
        Only active in development mode.
        """
        try:
            # Check if we're in development mode
            import os

            if os.environ.get("MINDSWARM_ENV", "").lower() not in [
                "development",
                "dev",
            ]:
                return

            # Try to get the prompt watcher
            from mindswarm.services.agents.prompt_watcher import get_prompt_watcher

            watcher = get_prompt_watcher()

            # Determine prompt category and name from agent registry info
            if self.agent_registry_info and hasattr(
                self.agent_registry_info, "prompt_file"
            ):
                prompt_file = self.agent_registry_info.prompt_file
                # Parse prompt file (e.g., "ui.prompt.md" -> category="agents", name="ui")
                if prompt_file.endswith(".prompt.md"):
                    name = prompt_file[:-10]  # Remove .prompt.md
                    category = "agents"  # Default to agents category

                    # Register callback for this prompt
                    watcher.register_prompt_listener(
                        category=category, name=name, callback=self._on_prompt_changed
                    )
                    logger.info(
                        f"🔥 Agent {self.agent_id} registered for prompt hot-reload: {category}/{name}"
                    )

                    # Also register for shared component changes
                    # Get list of shared components from prompt system if available
                    try:
                        from mindswarm.services.agents.agent_manager import (
                            get_agent_manager,
                        )

                        agent_manager = get_agent_manager()
                        if agent_manager and hasattr(agent_manager, "prompt_system"):
                            shared_components = (
                                agent_manager.prompt_system.get_available_components()
                            )
                            for component in shared_components:
                                watcher.register_prompt_listener(
                                    category="shared",
                                    name=component,
                                    callback=self._on_prompt_changed,
                                )
                            logger.info(
                                f"🔥 Agent {self.agent_id} registered for {len(shared_components)} shared component updates"
                            )
                    except Exception as e:
                        logger.debug(f"Could not register for shared components: {e}")

        except Exception as e:
            logger.debug(f"Could not register for prompt hot-reload: {e}")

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
            from mindswarm.services.agents.agent_manager import get_agent_manager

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
                        narrative_logger = get_narrative_logger()
                        if narrative_logger:
                            agent_name = (
                                self.agent_registry_info.name
                                if self.agent_registry_info
                                and hasattr(self.agent_registry_info, "name")
                                else None
                            )
                            narrative_logger.log_hot_reload(
                                self.agent_id, new_system_prompt, agent_name
                            )

                    except Exception as e:
                        logger.error(
                            f"Failed to rebuild prompt for agent {self.agent_id}: {e}"
                        )

        except Exception as e:
            logger.error(
                f"Failed to update system prompt for agent {self.agent_id}: {e}"
            )
