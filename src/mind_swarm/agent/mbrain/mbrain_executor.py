"""M-Brain executor for orchestrating multi-brain agents - New State Machine Version.

This executor manages the execution flow using the new state machine architecture
where brains are self-contained compute units that run until completion.
"""

from enum import Enum
from pathlib import Path
from typing import Any, cast

import dspy

from mind_swarm.agent.ai_execution.api_key_utils import load_api_key
from mind_swarm.agent.mbrain.mbrain_hierarchical_logger import (
    MBrainHierarchicalLogger,
    create_mbrain_hierarchical_logger,
)
from mind_swarm.agent.mbrain.mbrain_memory import MBrainMemoryCurator
from mind_swarm.agent.memory.hierarchical_memory import HierarchicalMemory
from mind_swarm.core.logging import get_logger

from .hierarchical_journal import HierarchicalJournal
from .mbrain_registry import MBrainConfig
from .mbrain_state import MBrainAgentState, MBrainState
from .types import SharedStaticMemory

logger = get_logger(__name__)


class BrainDecision(Enum):
    """Decision types a brain can make."""

    CONTINUE = "continue"  # Continue with same brain
    TRANSITION = "transition"  # Transition to another brain
    COMPLETE = "complete"  # Task complete

    @classmethod
    def from_str(cls, value: str) -> "BrainDecision":
        for member in cls:
            if member.value == value:
                return member
        raise ValueError(f"Unknown BrainDecision: {value}")


class BrainContext:
    """Execution context for a single brain using new state machine."""

    def __init__(
        self,
        brain_name: str,
        brain_config: dict[str, Any],
        mbrain_state: MBrainState,
        brain_instance: Any,  # The actual brain instance
        tools: dict[str, Any],
        journal: HierarchicalJournal,
        narrative_logger: MBrainHierarchicalLogger,
    ):
        """Initialize brain context."""
        self.brain_name = brain_name
        self.brain_config = brain_config
        self.mbrain_state = mbrain_state
        self.brain_instance = brain_instance
        self.tools = tools
        self.journal = journal
        self.narrative_logger = narrative_logger

    async def execute(self) -> tuple[BrainDecision, str | None, str]:
        """Execute the brain using the new state machine.

        Returns:
            Tuple of (decision, next_brain, response)
        """
        # Update brain function table's available tools
        # The unified state machine has all brain function tables registered
        if self.brain_name in self.brain_instance.brain_registry:
            brain_fn_table = self.brain_instance.brain_registry[self.brain_name]
            brain_fn_table._get_available_tools = lambda: self.tools

        # Create agent context for the brain
        agent_context = {
            "narrative_logger": self.narrative_logger,
            "mbrain_state": self.mbrain_state,
            "available_tools": self.tools,
            "rom": self.mbrain_state.get_shared_rom(),
            "brain_name": self.brain_name,
        }

        # Execute the brain's aforward method
        result = await self.brain_instance.aforward(agent_context)

        # Extract decision from result
        response = result.get("message", "")
        decision_str = result.get("decision", "complete")
        next_brain = result.get("next_brain", None)

        decision = BrainDecision.from_str(decision_str)

        # Log brain decision
        self.journal.brain_decision(
            brain_name=self.brain_name,
            decision=decision_str,
            next_brain=next_brain,
            reasoning=response,
        )

        return decision, next_brain, response


class MBrainExecutor:
    """M-Brain executor with new state machine architecture."""

    def __init__(
        self,
        mbrain_config: MBrainConfig,
        hierarchical_memory: HierarchicalMemory | None = None,
        runtime_paths: list[Path] | None = None,
    ):
        """Initialize M-Brain executor.

        Args:
            mbrain_config: Configuration for the M-brain
            hierarchical_memory: Optional hierarchical memory instance
            runtime_paths: List of runtime paths for loading modules
        """
        self.mbrain_config = mbrain_config
        self.hierarchical_memory = hierarchical_memory

        # Use runtime paths from config source if not provided
        if runtime_paths is None:
            # Extract runtime path from where the config was loaded
            config_runtime_path = self.mbrain_config.source_path.parent.parent
            self.runtime_paths = [config_runtime_path]
        else:
            self.runtime_paths = runtime_paths

        # Core state
        self.state: MBrainState | None = None
        self.brains: dict[str, BrainContext] = {}
        self.current_brain: str | None = None
        self.unified_state_machine: Any | None = (
            None  # The unified state machine instance
        )

        # Supporting components
        self.narrative_logger: MBrainHierarchicalLogger | None = None
        self.journal: HierarchicalJournal | None = None
        self.tool_executor: Any | None = None

    async def setup(
        self,
        subspace_name: str,
        agent_id: str,
        agent_email: str,
        agent_config: dict[str, Any],
        mail_content: dict[str, Any] | None = None,
    ) -> None:
        """Set up the M-brain executor.

        Args:
            subspace_name: Subspace identifier
            agent_id: Agent identifier
            agent_email: Agent email address
            agent_config: Agent configuration
            mail_content: Optional mail content for context
        """
        # Initialize core components
        await self._initialize_state(agent_config, agent_email, agent_id, subspace_name)
        await self._initialize_logging(subspace_name, agent_id, agent_email)
        self.tool_executor = None

        # Set up memory and ROM
        await self._initialize_memory_system()
        await self._setup_shared_rom(subspace_name, agent_id, agent_email, agent_config)

        # Configure AI provider
        await self._configure_ai_provider(agent_config)

        # Create and integrate state machine
        await self._create_unified_state_machine()
        self._integrate_state_machine()

        # Create brain contexts and synopsis
        await self._create_brain_contexts()
        self._generate_unified_tool_synopsis()

        logger.info(f"M-brain executor setup complete for {agent_id}")

    def _configure_brain_hooks(self) -> None:
        """Configure brain hooks from agent configuration."""
        if not self.unified_state_machine or not hasattr(
            self.unified_state_machine, "hook_registry"
        ):
            logger.warning(
                "State machine or hook registry not available for hook configuration"
            )
            return

        # Discover hooks from runtime paths
        hook_registry = self.unified_state_machine.hook_registry
        for runtime_path in self.runtime_paths:
            hooks_path = runtime_path / "mbrain_modules" / "brain_hooks"
            if hooks_path.exists():
                count = hook_registry.discover_hooks(hooks_path)
                logger.info(f"Discovered {count} brain hooks from {hooks_path}")

        # Configure hooks from mbrain config
        if (
            hasattr(self.mbrain_config, "brain_hooks")
            and self.mbrain_config.brain_hooks
        ):
            hook_registry.configure_hooks(self.mbrain_config.brain_hooks)
            logger.info(
                f"Configured brain hooks: {hook_registry.get_configured_hooks()}"
            )
        else:
            logger.debug("No brain_hooks configuration found in mbrain_config")

    async def _initialize_state(
        self,
        agent_config: dict[str, Any],
        agent_email: str,
        agent_id: str,
        subspace_name: str,
    ) -> None:
        """Initialize the MBrain state."""
        self.agent_fqn = f"{subspace_name}.{agent_id}"
        model_name = agent_config.get("model_name") or agent_config.get("model")
        context_length = agent_config.get("context_length")

        self.state = MBrainState(
            memory_curator=MBrainMemoryCurator(),
            hierarchical_memory=self.hierarchical_memory,
            model_name=model_name,
            context_length=context_length,
            agent_email=agent_email,
            agent_id=agent_id,
            subspace_name=subspace_name,
        )

    async def _initialize_logging(
        self, subspace_name: str, agent_id: str, agent_email: str
    ) -> None:
        """Initialize logging components."""
        logs_to = self.mbrain_config.metadata.get("logs_to", "mbrain_agents")
        # Get agent home path for persistent logging
        agent_home_path = await self._get_agent_home_path(subspace_name, agent_id)

        hierarchical_logger = create_mbrain_hierarchical_logger(
            subspace_name=subspace_name,
            agent_id=agent_id,
            agent_email=agent_email,
            agent_type=self.mbrain_config.id,
            logs_to=logs_to,
            agent_home_path=agent_home_path,
        )
        self.narrative_logger = hierarchical_logger

        # Set narrative logger in state
        self.state.narrative_logger = self.narrative_logger  # type: ignore

        # Use the journal from the hierarchical logger to ensure consistency
        self.journal = hierarchical_logger.journal

    async def _get_agent_home_path(
        self, subspace_name: str, agent_id: str
    ) -> str | None:
        """Get the agent's home directory path using the registry."""
        try:
            from mind_swarm.services.path_manager import get_path_manager

            path_manager = get_path_manager()

            # Use the registry - no guessing or fallbacks
            agent_home_path = path_manager.get_agent_home_path(subspace_name, agent_id)
            return str(agent_home_path)

        except Exception as e:
            logger.warning(
                f"Failed to get agent home path for {agent_id} in {subspace_name}: {e}"
            )
            return None

    async def _initialize_memory_system(self) -> None:
        """Initialize the working memory system."""
        if not self.state:
            raise RuntimeError("State not initialized")

        # Add runtime paths to sys.path before importing
        import sys

        for runtime_path in self.runtime_paths:
            runtime_path_str = str(runtime_path)
            if runtime_path_str not in sys.path:
                sys.path.insert(0, runtime_path_str)

        from mbrain_modules.working_memory_system import WorkingMemorySystem

        self.state.shared_working_memory = WorkingMemorySystem("shared", self.state)

    async def _setup_shared_rom(
        self,
        subspace_name: str,
        agent_id: str,
        agent_email: str,
        agent_config: dict[str, Any],
    ) -> None:
        """Set up shared ROM with identity and knowledge packs."""
        # Set up shared ROM with complete identity and configuration
        shared_rom: SharedStaticMemory = {
            "agent_id": agent_id,
            "subspace_name": subspace_name,
            "agent_email": agent_email,
            "mbrain_type": self.mbrain_config.id,
            "role": agent_config.get("role", "AI Assistant"),
            "description": agent_config.get("description", "M-Brain AI Agent"),
            "starting_brain": self.mbrain_config.starting_brain,
        }

        # Add shared knowledge packs
        await self._load_shared_knowledge_packs(shared_rom)

        if self.state:
            self.state.set_shared_rom(shared_rom)

    async def _load_shared_knowledge_packs(
        self, shared_rom: SharedStaticMemory
    ) -> None:
        """Load and expand shared knowledge pack content."""
        if not hasattr(self.mbrain_config, "shared_knowledge_packs"):
            logger.warning("No shared_knowledge_packs attribute on mbrain_config")
            return

        logger.info(
            f"Loading shared knowledge packs: {self.mbrain_config.shared_knowledge_packs}"
        )

        # Store the knowledge pack content in the new structured format
        shared_rom["shared_knowledge_packs"] = []

        # Load and expand shared knowledge pack content
        from mind_swarm.services.knowledge_pack_service import (
            get_knowledge_pack_service,
        )

        knowledge_service = get_knowledge_pack_service()

        for pack_config in self.mbrain_config.shared_knowledge_packs:
            # Handle both old format (string) and new format (dict with id and priority)
            if isinstance(pack_config, str):
                # Old format: just the pack ID
                pack_id = pack_config
                priority = "medium"  # Default priority
            else:
                # New format: dict with id and priority
                pack_id = pack_config.get("id")
                priority = pack_config.get("priority", "medium")

            pack = knowledge_service.get_knowledge_pack(pack_id)
            if pack:
                logger.info(
                    f"Found shared knowledge pack '{pack_id}' with priority '{priority}'"
                )
                # Add to structured knowledge packs list
                shared_rom["shared_knowledge_packs"].append(
                    {
                        "id": pack_id,
                        "priority": priority,
                        "content": pack.to_prompt_content(),
                    }
                )
                logger.info(f"Added shared knowledge pack '{pack_id}' to ROM")
            else:
                logger.warning(f"Shared knowledge pack '{pack_id}' not found")

    async def _configure_ai_provider(self, agent_config: dict[str, Any]) -> None:
        """Configure the AI provider (DSPy)."""
        from mind_swarm.agent.ai_execution.dspy_lm_factory import DSPyLMFactory
        from mind_swarm.agent.mbrain.ai_config_resolver import AIConfigResolver

        # Get default AI config from mbrain config
        default_ai_config = self.mbrain_config.default_ai_config

        # Create resolver with runtime paths
        resolver = AIConfigResolver(self.runtime_paths)

        # Resolve the AI config (handles presets)
        # First resolve the default config (which may contain a preset)
        resolved_default = (
            resolver.resolve_ai_config(default_ai_config) if default_ai_config else {}
        )

        # Then resolve any agent-specific overrides
        resolved_config = resolver.resolve_ai_config(
            agent_config.get("ai_config"), resolved_default  # Agent might override
        )

        logger.info(
            f"Resolved AI config for {self.agent_fqn}: provider={resolved_config.get('provider')}, model={resolved_config.get('model_name') or resolved_config.get('model')}"
        )

        # Extract values from resolved config
        api_key = load_api_key()
        provider = resolved_config.get("provider", "openrouter")
        model_name = resolved_config.get("model_name") or resolved_config.get("model")
        temperature = resolved_config.get("temperature", 0.0)
        max_tokens = resolved_config.get("max_tokens", 4096)

        # Use factory to create LM (it handles lite-lm/ prefix internally)
        lm = DSPyLMFactory.create_lm(
            provider=provider,
            model_name=model_name,
            api_key=api_key,
            temperature=temperature,
            max_tokens=max_tokens,
            cache=False,
        )

        dspy.configure(lm=lm)

        # Set up per-brain LMs if configured
        await self._configure_brain_lms(resolver, resolved_config)

    async def _configure_brain_lms(
        self, resolver: Any, default_resolved_config: dict[str, Any]  # AIConfigResolver
    ) -> None:
        """Configure per-brain language models if specified."""
        if not self.state:
            return

        from mind_swarm.agent.ai_execution.dspy_lm_factory import DSPyLMFactory

        # Process each brain to see if it has custom AI config
        for brain_name, brain_config in self.mbrain_config.brains.items():
            brain_ai_config = resolver.resolve_brain_ai_config(
                brain_config, default_resolved_config
            )

            # If brain has custom config, create a custom LM
            if brain_ai_config:
                api_key = load_api_key()
                provider = brain_ai_config.get("provider", "openrouter")
                model_name = brain_ai_config.get("model_name") or brain_ai_config.get(
                    "model"
                )

                brain_lm = DSPyLMFactory.create_lm(
                    provider=provider,
                    model_name=model_name,
                    api_key=api_key,
                    temperature=brain_ai_config.get("temperature", 0.0),
                    max_tokens=brain_ai_config.get("max_tokens", 4096),
                    cache=False,
                )

                # Store in brain_lm dict
                self.state.brain_lm[brain_name] = brain_lm
                logger.info(
                    f"Configured custom LM for brain '{brain_name}': {model_name}"
                )

    def _integrate_state_machine(self) -> None:
        """Integrate working memory and journal with state machine."""
        # Set working memory for unified state machine
        if (
            self.unified_state_machine
            and hasattr(self.unified_state_machine, "working_memory")
            and self.state
        ):
            self.unified_state_machine.working_memory = self.state.shared_working_memory

        # Set journal on the unified state machine
        if self.unified_state_machine and self.journal:
            self.unified_state_machine.journal = self.journal

        # Configure brain hooks
        self._configure_brain_hooks()

    async def _create_unified_state_machine(self) -> None:
        """Create the unified state machine instance."""
        if not self.state:
            raise RuntimeError("State not initialized")

        # Import and create unified state machine
        import sys

        for runtime_path in self.runtime_paths:
            runtime_path_str = str(runtime_path)
            if runtime_path_str not in sys.path:
                sys.path.insert(0, runtime_path_str)

        from mbrain_modules.base_brain_state_machine import MBrainStateMachine

        self.unified_state_machine = MBrainStateMachine(self.state)

        logger.info("Created unified M-brain state machine")

    async def _create_brain_contexts(self) -> None:
        """Create brain contexts for all configured brains."""
        if not self.state or not self.unified_state_machine:
            raise RuntimeError("State or unified state machine not initialized")

        for brain_name, brain_config in self.mbrain_config.brains.items():
            await self._create_brain_context(brain_name, brain_config)

    async def _create_brain_context(
        self, brain_name: str, brain_config: dict[str, Any]
    ) -> None:
        """Create a single brain context."""
        if not self.state or not self.journal or not self.narrative_logger:
            raise RuntimeError("Required components not initialized")

        # Load brain tools
        brain_tools = self._load_brain_tools(brain_name, brain_config)

        # Import and instantiate brain module
        brain_instance = await self._create_brain_instance(
            brain_name, brain_config, brain_tools
        )

        # Create brain context
        brain_context = BrainContext(
            brain_name=brain_name,
            brain_config=brain_config,
            mbrain_state=self.state,
            brain_instance=brain_instance,
            tools=brain_tools,
            journal=self.journal,
            narrative_logger=self.narrative_logger,
        )

        self.brains[brain_name] = brain_context

        # Add brain-specific ROM to shared ROM
        brain_rom = brain_config.get("rom", {})
        if brain_rom:
            current_shared_rom = self.state.get_shared_rom()

            # Store brain-specific ROM under the brain name
            current_shared_rom[f"{brain_name}_rom"] = brain_rom  # type: ignore

            # Load and expand brain-specific knowledge pack content
            brain_knowledge_packs = brain_rom.get("knowledge_packs", [])
            if brain_knowledge_packs:
                from mind_swarm.services.knowledge_pack_service import (
                    get_knowledge_pack_service,
                )

                knowledge_service = get_knowledge_pack_service()

                # Initialize brain-specific knowledge packs structure
                brain_knowledge_packs_key = f"{brain_name}_knowledge_packs"
                brain_knowledge_packs_list = []

                for pack_config in brain_knowledge_packs:
                    # Handle both old format (string) and new format (dict with id and priority)
                    if isinstance(pack_config, str):
                        # Old format: just the pack ID
                        pack_id = pack_config
                        priority = "medium"  # Default priority
                    else:
                        # New format: dict with id and priority
                        pack_id = pack_config.get("id")
                        priority = pack_config.get("priority", "medium")

                    pack = knowledge_service.get_knowledge_pack(pack_id)
                    if pack:
                        # Add to structured brain knowledge packs list
                        brain_knowledge_packs_list.append(
                            {
                                "id": pack_id,
                                "priority": priority,
                                "content": pack.to_prompt_content(),
                            }
                        )
                        logger.debug(
                            f"Brain '{brain_name}' knowledge pack '{pack_id}' loaded with priority '{priority}'"
                        )
                    else:
                        logger.warning(
                            f"Brain '{brain_name}' knowledge pack '{pack_id}' not found"
                        )

                # Store the brain knowledge packs list (cast to Any to handle dynamic keys)
                current_shared_rom[brain_knowledge_packs_key] = brain_knowledge_packs_list  # type: ignore

            self.state.set_shared_rom(cast(SharedStaticMemory, current_shared_rom))

        logger.info(f"Created brain '{brain_name}' with {len(brain_tools)} tools")

    async def _create_brain_instance(
        self, brain_name: str, brain_config: dict[str, Any], brain_tools: dict[str, Any]
    ) -> Any:
        """Create an instance of the brain module."""
        if not self.state or not self.unified_state_machine:
            raise RuntimeError("State or unified state machine not initialized")

        # Get brain modules
        modules = brain_config.get("modules", [])
        if not modules:
            raise RuntimeError(f"No modules configured for brain '{brain_name}'")

        # Import the first module (assuming single module per brain for now)
        module_path = modules[0]
        module_parts = module_path.split(".")

        # Standard format: module.path.ClassName where last part is the class name
        class_name = module_parts[-1]
        actual_module_path = ".".join(module_parts[:-1])

        # Dynamic import
        if actual_module_path.startswith("mbrain_modules."):
            # Runtime module - add runtime path to sys.path
            import importlib
            import sys

            # Add runtime paths to sys.path if not already there
            for runtime_path in self.runtime_paths:
                runtime_path_str = str(runtime_path)
                if runtime_path_str not in sys.path:
                    sys.path.insert(0, runtime_path_str)

            # Use the module path directly now
            full_module_path = actual_module_path
            module = importlib.import_module(full_module_path)
            brain_class = getattr(module, class_name)
        else:
            raise RuntimeError(f"Unknown module path: {module_path}")

        # Create brain function table instance with MBrainState
        brain_function_table = brain_class(self.state)

        # Set up working memory
        # WorkingMemorySystem is now in the runtime modules
        from mbrain_modules.working_memory_system import WorkingMemorySystem

        brain_function_table.working_memory = WorkingMemorySystem(
            brain_name, self.state
        )

        # Register the brain function table with the unified state machine
        self.unified_state_machine.register_brain(brain_name, brain_function_table)

        # Return the unified state machine (not the individual brain instance)
        # All brains now execute through the same state machine
        return self.unified_state_machine

    def _load_brain_tools(
        self, brain_name: str, brain_config: dict[str, Any]
    ) -> dict[str, Any]:
        """Load tools for a specific brain."""
        brain_tool_categories = brain_config.get("tool_categories", [])
        brain_tools = {}

        # Load shared tools from tool_categories
        if brain_tool_categories:
            try:
                # Import shared tools
                import sys

                for runtime_path in self.runtime_paths:
                    runtime_path_str = str(runtime_path)
                    if runtime_path_str not in sys.path:
                        sys.path.insert(0, runtime_path_str)

                from mbrain_modules.tools import get_tools_for_categories

                shared_tools = get_tools_for_categories(brain_tool_categories)

                # Convert shared tools to proper format
                for tool_name, tool_func in shared_tools.items():
                    import inspect

                    # Extract parameters from function signature
                    sig = inspect.signature(tool_func)
                    params = list(sig.parameters.values())[
                        1:
                    ]  # Skip first parameter (mbrain_state)

                    # Build parameters schema
                    properties = {}
                    required = []

                    for param in params:
                        param_name = param.name
                        param_type = "string"  # Default to string

                        # Try to infer type from annotation
                        if param.annotation != inspect.Parameter.empty:
                            if param.annotation is int:
                                param_type = "integer"
                            elif param.annotation is bool:
                                param_type = "boolean"
                            elif param.annotation is float:
                                param_type = "number"

                        properties[param_name] = {
                            "type": param_type,
                            "description": f"Parameter {param_name}",
                        }

                        # Check if parameter is required
                        if param.default == inspect.Parameter.empty:
                            required.append(param_name)

                    parameters_schema = {
                        "type": "object",
                        "properties": properties,
                        "required": required,
                    }

                    brain_tools[tool_name] = {
                        "name": tool_name,
                        "description": tool_func.__doc__ or "",
                        "parameters_schema": parameters_schema,
                        "execute_async": tool_func,
                        "_source": "shared_tools",
                        "_category": "shared",
                    }

            except ImportError as e:
                logger.warning(f"Could not import shared tools for {brain_name}: {e}")

        return brain_tools

    def _generate_unified_tool_synopsis(self) -> None:
        """Generate and store unified tool synopsis for all brains."""
        if not self.state:
            return

        # Collect all tools from all brains
        all_brain_tools = {}
        for brain_name, brain_context in self.brains.items():
            all_brain_tools[brain_name] = brain_context.tools

        # Generate structured tools synopsis
        unified_tools = self._create_unified_tool_synopsis(all_brain_tools)

        # Update shared ROM with the structured tools
        current_shared_rom = self.state.get_shared_rom()
        current_shared_rom[
            "brain_tools"
        ] = unified_tools  # Store as structured JSON list

        # Generate available brains list with roles as structured JSON
        available_brains = self._generate_available_brains_list()
        current_shared_rom["available_brains"] = available_brains

        self.state.set_shared_rom(cast(SharedStaticMemory, current_shared_rom))

        # DEBUG: Log all tools being placed into ROM to narrative log (one-time debug)
        if self.narrative_logger:
            self.narrative_logger.log_agent_monologue("=" * 60)
            self.narrative_logger.log_agent_monologue(
                "🔧 DEBUG: Tools being placed into ROM:"
            )
            self.narrative_logger.log_agent_monologue(
                f"Total brains: {len(all_brain_tools)}"
            )

            for brain_name, brain_tools in all_brain_tools.items():
                self.narrative_logger.log_agent_monologue(
                    f"\n  Brain '{brain_name}' tools ({len(brain_tools)}):"
                )
                for tool_name in sorted(brain_tools.keys()):
                    self.narrative_logger.log_agent_monologue(f"    - {tool_name}")

            self.narrative_logger.log_agent_monologue(
                f"\nUnified tools in ROM: {len(unified_tools)} tools"
            )
            for tool in unified_tools:
                self.narrative_logger.log_agent_monologue(
                    f"  - {tool['name']} (in brains: {', '.join(tool['available_in_brains'])})"
                )
            self.narrative_logger.log_agent_monologue("=" * 60)

    def _create_unified_tool_synopsis(
        self, all_brain_tools: dict[str, dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Create unified tool synopsis as structured JSON showing all tools across all brains."""
        # Analyze tool access patterns
        tool_access_map: dict[
            str, set[str]
        ] = {}  # tool_name -> set of brain names that have it
        tool_definitions: dict[
            str, dict[str, Any]
        ] = {}  # tool_name -> tool_def (first occurrence)

        for brain_name, tools in all_brain_tools.items():
            for tool_name, tool_def in tools.items():
                if tool_name not in tool_access_map:
                    tool_access_map[tool_name] = set()
                    tool_definitions[tool_name] = tool_def
                tool_access_map[tool_name].add(brain_name)

        # Build structured tool list
        structured_tools = []

        for tool_name, brain_set in tool_access_map.items():
            tool_def = tool_definitions[tool_name]

            # Determine if tool is shared or exclusive
            is_shared = len(brain_set) > 1
            brain_list = sorted(brain_set)

            # Clean up the tool name for display
            display_name = tool_name
            if not is_shared:
                # For exclusive tools, prefix with brain name
                brain_name = brain_list[0]
                display_name = f"{brain_name.upper()}.{tool_name}"

            # Extract parameters with clean structure
            params_schema = tool_def.get("parameters_schema", {})
            parameters = []

            if params_schema and "properties" in params_schema:
                required_params = params_schema.get("required", [])

                for param_name, param_info in params_schema["properties"].items():
                    param_type = param_info.get("type", "any")
                    is_required = param_name in required_params
                    param_desc = param_info.get("description", "No description")

                    parameters.append(
                        {
                            "name": param_name,
                            "type": param_type,
                            "required": is_required,
                            "description": param_desc,
                        }
                    )

            # Build the structured tool entry
            tool_entry = {
                "name": display_name,
                "description": tool_def.get("description", "No description available"),
                "parameters": parameters,
                "available_in_brains": brain_list,
                "is_shared": is_shared,
            }

            structured_tools.append(tool_entry)

        # Sort tools by name for consistent ordering
        structured_tools.sort(key=lambda x: x["name"])

        return structured_tools

    def _generate_available_brains_list(self) -> list[dict[str, Any]]:
        """Generate list of available brains with their roles as structured JSON."""
        available_brains = []

        for brain_name, brain_context in sorted(self.brains.items()):
            # Get the brain-specific ROM to find the role
            brain_rom = brain_context.brain_config.get("rom", {})
            brain_role = brain_rom.get("brain_role", "No role specified")

            # Check if this is the starting brain
            is_starting = brain_name == self.mbrain_config.starting_brain

            brain_entry = {
                "name": brain_name,
                "role": brain_role,
                "is_starting_brain": is_starting,
                "description": brain_role,  # Keep description for backward compatibility
            }

            available_brains.append(brain_entry)

        return available_brains

    async def process_wake(self, agent_home_path: str | None = None) -> dict[str, Any]:
        """Process wake event using the new state machine architecture.

        Args:
            agent_home_path: Optional path to agent home directory for state persistence

        Returns:
            Dict with processing results
        """
        if not self.state or not self.unified_state_machine:
            raise RuntimeError("M-brain executor not setup. Call setup() first.")
        if not self.brains:
            raise RuntimeError("M-brain executor has no configured brains.")

        # Try to load saved state if agent home path is provided
        state_loaded = False
        if agent_home_path:
            try:
                state_loaded = await self.load_state(agent_home_path)
                if state_loaded:
                    logger.info("Resumed M-brain from saved state")
                else:
                    logger.debug("No saved state found, starting fresh")
            except Exception as e:
                logger.warning(f"Failed to load saved state, starting fresh: {e}")

        # Set the starting brain in the unified state machine
        # Always store starting brain in state for error recovery
        self.state.starting_brain = self.mbrain_config.starting_brain

        # Use saved current brain if state was loaded, otherwise use config default
        if state_loaded and self.state.current_state.current_brain:
            self.current_brain = self.state.current_state.current_brain
            logger.info(f"Resuming with brain: {self.current_brain}")
        else:
            self.current_brain = self.mbrain_config.starting_brain
            logger.info(f"Starting with brain: {self.current_brain}")

        self.unified_state_machine.set_current_brain(self.current_brain)

        # Initialize state to INIT if not loaded from persistence
        if not state_loaded:
            self.state.current_state.state = MBrainAgentState.INIT

        # Log awakening to narrative
        if self.narrative_logger:
            self.narrative_logger.log_agent_awakening("M-brain agent woken by mail")

        # Log wake event
        assert self.journal is not None
        self.journal.state_changed(
            brain_name="executor",
            state_type="wake",
            change_description="Agent woken",
            new_value={"status": "processing"},
        )

        # Update each brain's available tools before execution
        for brain_name, brain_context in self.brains.items():
            if brain_name in self.unified_state_machine.brain_registry:
                brain_fn_table = self.unified_state_machine.brain_registry[brain_name]
                # Override the _get_available_tools method to return the actual tools
                brain_fn_table._get_available_tools = (
                    lambda tools=brain_context.tools: tools
                )

        # Execute the unified state machine
        # We only need one brain context since they all use the same state machine
        agent_context = {
            "narrative_logger": self.narrative_logger,
            "mbrain_state": self.state,
            "available_tools": self._get_all_tools(),  # All tools from all brains
            "rom": self.state.get_shared_rom(),
        }

        # Set journal on the unified state machine for hierarchical logging
        if self.unified_state_machine and self.journal:
            self.unified_state_machine.journal = self.journal

        # Execute the unified state machine
        # The state machine will manage its own journal push/pop for each brain
        result = await self.unified_state_machine.aforward(agent_context)

        # Extract the final response
        self.state.execution.final_response = result.get(
            "message", "Brain execution completed"
        )

        # Log completion to narrative
        task_summary = self.state.task_list.get_summary()
        if self.narrative_logger:
            self.narrative_logger.log_completion(
                f"Tasks: {task_summary}", len(self.state.transitions)
            )

        # Log task completion
        assert self.journal is not None
        self.journal.state_changed(
            brain_name="executor",
            state_type="task",
            change_description="Task completed",
            new_value={
                "task_summary": self.state.task_list.get_summary(),
                "final_response": self.state.execution.final_response,
                "transitions": len(self.state.transitions),
            },
        )

        # Save journal summary
        self.journal.save_summary()

        # Save state if agent home path was provided and execution completed
        if agent_home_path:
            try:
                await self.save_state(agent_home_path)
                logger.info("Saved M-brain state after completion")
            except Exception as e:
                logger.warning(f"Failed to save M-brain state after completion: {e}")

        # Close the enhanced narrative logger
        if self.narrative_logger and hasattr(self.narrative_logger, "close"):
            self.narrative_logger.close()

        # Return execution summary
        return {
            "task_summary": self.state.task_list.get_summary(),
            "response": self.state.execution.final_response,
            "transitions": len(self.state.transitions),
            "tools_executed": len(self.state.execution.tools_executed),
            "final_brain": self.state.current_state.current_brain,
            "journal_file": str(self.journal.journal_file),
        }

    def _get_next_brain(self, decision_context: dict[str, Any]) -> str | None:
        """Get next brain based on transition rules."""
        # First check if brain explicitly specified next brain
        next_brain = decision_context.get("next_brain")
        if next_brain:
            return str(next_brain)

        # Check configured transitions for current brain
        # current_transitions = self.mbrain_config.transitions.get(self.current_brain, [])

        # Simple fallback - return first available brain that's not current
        for brain_name in self.brains:
            if brain_name != self.current_brain:
                return brain_name

        return None

    def _get_all_tools(self) -> dict[str, Any]:
        """Get all tools from all brain contexts."""
        all_tools = {}
        for brain_context in self.brains.values():
            all_tools.update(brain_context.tools)
        return all_tools

    async def save_state(self, agent_home_path: str) -> bool:
        """Save M-Brain state for sleep/wake persistence.

        Args:
            agent_home_path: Path to agent's home directory

        Returns:
            True if state was saved successfully, False otherwise
        """
        if not self.state:
            logger.warning("No M-Brain state to save")
            return False

        try:
            from .mbrain_state_persistence import MBrainStatePersistence

            persistence = MBrainStatePersistence(agent_home_path)
            success = await persistence.save_state(self.state)

            if success:
                logger.info(f"Saved M-Brain state to {agent_home_path}")
            else:
                logger.error(f"Failed to save M-Brain state to {agent_home_path}")

            return success

        except Exception as e:
            logger.error(f"Error saving M-Brain state: {e}")
            return False

    async def load_state(self, agent_home_path: str) -> bool:
        """Load M-Brain state from persistent storage.

        Args:
            agent_home_path: Path to agent's home directory

        Returns:
            True if state was loaded successfully, False otherwise
        """
        try:
            from .mbrain_state_persistence import MBrainStatePersistence

            persistence = MBrainStatePersistence(agent_home_path)
            serialized_state = await persistence.load_state()

            if not serialized_state:
                logger.debug(f"No saved state found in {agent_home_path}")
                return False

            if not self.state:
                logger.warning("No M-Brain state initialized to restore into")
                return False

            success = await persistence.restore_mbrain_state(
                self.state, serialized_state
            )

            if success:
                logger.info(f"Loaded M-Brain state from {agent_home_path}")

                # Re-initialize components that depend on restored state
                await self._restore_state_dependencies()
            else:
                logger.error(f"Failed to restore M-Brain state from {agent_home_path}")

            return success

        except Exception as e:
            logger.error(f"Error loading M-Brain state: {e}")
            return False

    async def has_saved_state(self, agent_home_path: str) -> bool:
        """Check if saved state exists for this agent.

        Args:
            agent_home_path: Path to agent's home directory

        Returns:
            True if saved state exists, False otherwise
        """
        try:
            from .mbrain_state_persistence import MBrainStatePersistence

            persistence = MBrainStatePersistence(agent_home_path)
            return await persistence.state_exists()

        except Exception as e:
            logger.error(f"Error checking for saved state: {e}")
            return False

    async def delete_saved_state(self, agent_home_path: str) -> bool:
        """Delete saved state for this agent.

        Args:
            agent_home_path: Path to agent's home directory

        Returns:
            True if deletion was successful, False otherwise
        """
        try:
            from .mbrain_state_persistence import MBrainStatePersistence

            persistence = MBrainStatePersistence(agent_home_path)
            return await persistence.delete_state()

        except Exception as e:
            logger.error(f"Error deleting saved state: {e}")
            return False

    async def _restore_state_dependencies(self) -> None:
        """Restore components that depend on the loaded state."""
        if not self.state:
            return

        try:
            # Update narrative logger with restored state
            if self.narrative_logger:
                # TODO: Fix narrative logger state attribute access issue
                # self.narrative_logger.narrative_logger.state = self.state
                pass

            # Update memory curator with restored hierarchical memory
            if (
                hasattr(self.state, "hierarchical_integration")
                and self.state.hierarchical_integration
            ):
                self.state.memory_curator.hierarchical_memory = (
                    self.state.hierarchical_integration.memory
                )

            # Restore working memory systems
            if self.state.shared_working_memory:
                # Re-initialize shared working memory with restored state
                # from dspy_modules.mbrain_modules.working_memory_system import (
                #     WorkingMemorySystem,
                # )
                # self.state.shared_working_memory = WorkingMemorySystem(
                #     "shared", self.state
                # )
                # TODO: Uncomment when working memory system is available
                pass

            # Update unified state machine if it exists
            if self.unified_state_machine:
                self.unified_state_machine.working_memory = (
                    self.state.shared_working_memory
                )
                if self.journal:
                    self.unified_state_machine.journal = self.journal

            # Rebuild ROM with current knowledge packs and tools
            await self._rebuild_shared_rom()

            logger.debug("Restored M-Brain state dependencies")

        except Exception as e:
            logger.warning(f"Failed to restore some state dependencies: {e}")

    async def _rebuild_shared_rom(self) -> None:
        """Rebuild shared ROM with current knowledge packs and tools after state restoration."""
        if not self.state:
            return

        try:
            logger.debug("Rebuilding shared ROM with current knowledge packs and tools")

            # Get current ROM to preserve any restored state
            current_rom = self.state.get_shared_rom()

            # Rebuild shared knowledge packs with current state
            await self._load_shared_knowledge_packs(current_rom)

            # Rebuild brain-specific knowledge packs and ROM data
            for brain_name, brain_context in self.brains.items():
                brain_config = brain_context.brain_config
                brain_rom = brain_config.get("rom", {})
                if brain_rom:
                    # Set brain-specific ROM data - use type ignore for dynamic keys
                    current_rom[f"{brain_name}_rom"] = brain_rom  # type: ignore

                    # Rebuild brain-specific knowledge packs
                    brain_knowledge_packs = brain_config.get("knowledge_packs", [])
                    if brain_knowledge_packs:
                        brain_knowledge_packs_list = []
                        for pack in brain_knowledge_packs:
                            if isinstance(pack, dict) and "id" in pack:
                                pack_id = pack["id"]
                                priority = pack.get("priority", "medium")

                                # Load knowledge pack content
                                from mind_swarm.services.knowledge_pack_service import (
                                    get_knowledge_pack_service,
                                )

                                knowledge_pack_service = get_knowledge_pack_service()
                                knowledge_pack = (
                                    knowledge_pack_service.get_knowledge_pack(pack_id)
                                )
                                if knowledge_pack:
                                    brain_knowledge_packs_list.append(
                                        {
                                            "id": pack_id,
                                            "priority": priority,
                                            "content": knowledge_pack.to_prompt_content(),
                                        }
                                    )

                        # Store in ROM - use type ignore for dynamic keys
                        brain_knowledge_packs_key = f"{brain_name}_knowledge_packs"
                        current_rom[brain_knowledge_packs_key] = brain_knowledge_packs_list  # type: ignore

            # Rebuild tool synopsis and available brains
            self._generate_unified_tool_synopsis()

            logger.debug("Successfully rebuilt shared ROM")

        except Exception as e:
            logger.warning(f"Failed to rebuild shared ROM: {e}")

    async def shutdown(
        self, agent_home_path: str | None = None, save_state: bool = True
    ) -> None:
        """Shutdown the executor and cleanup resources.

        Args:
            agent_home_path: Optional path to agent home directory for state persistence
            save_state: Whether to save state before shutdown (default: True)
        """
        logger.info("Shutting down M-brain executor")

        # Save state before shutdown if requested and agent home path is provided
        if save_state and agent_home_path and self.state:
            try:
                await self.save_state(agent_home_path)
                logger.info("Saved M-brain state before shutdown")
            except Exception as e:
                logger.warning(f"Failed to save M-brain state before shutdown: {e}")

        # Close the enhanced narrative logger
        if self.narrative_logger and hasattr(self.narrative_logger, "close"):
            self.narrative_logger.close()

        # Future: cleanup brain contexts, close connections, etc.
