"""Factory for creating brain-specific pipelines using composable modules.

This allows brain pipelines to be customized through configuration
rather than hard-coded implementations.
"""

from typing import Any

from mind_swarm.agent.ai_execution.dspy_loop import (
    ComposableModule,
    DSPyPipeline,
    get_dspy_module_registry,
)
from mind_swarm.agent.ai_execution.dspy_loop.standard_modules import (
    get_standard_modules,
)
from mind_swarm.core.logging import get_logger

from .brain_config import BrainRole

logger = get_logger(__name__)

# Track if runtime modules have been loaded
_runtime_modules_loaded = False


def _ensure_runtime_modules_loaded() -> None:
    """Ensure runtime modules are loaded before creating pipelines."""
    global _runtime_modules_loaded
    if _runtime_modules_loaded:
        return

    try:
        from mind_swarm.core.settings import get_settings

        registry = get_dspy_module_registry()
        settings = get_settings()

        # Add runtime paths to registry
        for path in settings.runtime_paths:
            registry.add_runtime_path(path)
            logger.debug(f"Added runtime path for brain modules: {path}")

        # Load modules from runtime
        registry.load_modules_from_runtime()
        logger.info("Loaded DSPy modules from runtime for brain pipelines")

        _runtime_modules_loaded = True

    except Exception as e:
        logger.warning(f"Could not load runtime modules for brain pipelines: {e}")


def get_brain_module(
    module_id: str, config: dict[str, Any] | None = None
) -> ComposableModule:
    """Get a brain-specific module by ID.

    Args:
        module_id: The module identifier
        config: Optional configuration for the module

    Returns:
        The instantiated module

    Raises:
        ValueError: If module_id is not found
    """
    # Get module from runtime registry
    registry = get_dspy_module_registry()
    module_info = registry.get_module(module_id)

    if not module_info:
        raise ValueError(f"Unknown brain module: {module_id}")

    # Get instance from module info
    module = module_info.get_instance()
    assert isinstance(module, ComposableModule)
    return module


def create_brain_pipeline(
    role: BrainRole,
    module_configs: list[dict[str, Any]] | None = None,
    include_standard_modules: list[str] | None = None,
) -> DSPyPipeline:
    """Create a pipeline for a specific brain role.

    This allows flexible pipeline composition through configuration.

    Args:
        role: The brain role
        module_configs: List of module configurations, each with:
            - module_id: ID of the module (brain-specific or standard)
            - config: Optional module-specific configuration
            - enabled: Optional boolean to enable/disable
        include_standard_modules: List of standard module IDs to include

    Returns:
        Configured pipeline for the brain
    """
    # Ensure runtime modules are loaded
    _ensure_runtime_modules_loaded()

    pipeline = DSPyPipeline()

    # If no module configs provided, use defaults
    if module_configs is None:
        module_configs = get_default_modules_for_role(role)

    # Add configured modules
    for module_config in module_configs:
        if not module_config.get("enabled", True):
            continue

        module_id = module_config["module_id"]

        try:
            # Try to get module from registry (includes runtime modules)
            registry = get_dspy_module_registry()
            module_info = registry.get_module(module_id)

            if module_info:
                module = module_info.get_instance()
            else:
                # Try standard modules as fallback
                standard_modules = get_standard_modules()
                if module_id in standard_modules:
                    module_class = standard_modules[module_id]
                    module = module_class()  # Instantiate the module
                else:
                    # List available modules for error message
                    available_runtime = [
                        m.module_id for m in registry._modules.values()
                    ]
                    available_standard = list(standard_modules.keys())
                    all_available = sorted(available_runtime + available_standard)

                    raise ValueError(
                        f"Unknown module ID '{module_id}' requested for {role.value} brain. "
                        f"Available modules: {all_available}"
                    )

            pipeline.add_module(module)
            logger.info(f"Added module {module_id} to {role.value} brain pipeline")

        except Exception as e:
            logger.error(f"Failed to add module {module_id}: {e}")
            # Re-raise to ensure the error is not silently ignored
            raise

    # Add any requested standard modules
    if include_standard_modules:
        standard_modules = get_standard_modules()
        for module_id in include_standard_modules:
            if module_id in standard_modules:
                module_class = standard_modules[module_id]
                module = module_class()  # Instantiate the module
                pipeline.add_module(module)
                logger.info(
                    f"Added standard module {module_id} to {role.value} brain pipeline"
                )

    return pipeline


def get_default_modules_for_role(role: BrainRole) -> list[dict[str, Any]]:
    """Get default module configuration for a brain role.

    Args:
        role: The brain role

    Returns:
        List of module configurations
    """
    if role == BrainRole.KNOWLEDGE:
        return [
            {"module_id": "context_extraction", "enabled": True},
            {"module_id": "knowledge_search", "enabled": True},
            {"module_id": "knowledge_tool_selection", "enabled": True},
            {"module_id": "knowledge_response", "enabled": True},
            {"module_id": "context_curation", "enabled": True},
        ]
    elif role == BrainRole.DOER:
        return [
            {"module_id": "task_analysis", "enabled": True},
            {"module_id": "focused_tool_selection", "enabled": True},
            {"module_id": "focused_response", "enabled": True},
            {"module_id": "more_info_request", "enabled": True},
        ]
    elif role == BrainRole.REVIEWER:
        # Future: Add review-specific modules
        return [
            {"module_id": "reasoning", "enabled": True},
            {"module_id": "response_generation", "enabled": True},
        ]
    elif role == BrainRole.PLANNER:
        # Future: Add planning-specific modules
        return [
            {"module_id": "reasoning", "enabled": True},
            {"module_id": "task_breakdown", "enabled": True},
        ]
    else:
        # Default to standard pipeline
        return [
            {"module_id": "reasoning", "enabled": True},
            {"module_id": "tool_selection", "enabled": True},
            {"module_id": "response_generation", "enabled": True},
        ]


def create_brain_pipeline_from_config(config: dict[str, Any]) -> DSPyPipeline:
    """Create a brain pipeline from a configuration dictionary.

    Args:
        config: Configuration with:
            - role: Brain role (required)
            - modules: List of module configurations (optional)
            - include_standard: List of standard modules to include (optional)

    Returns:
        Configured pipeline
    """
    role = BrainRole(config["role"])
    modules = config.get("modules", None)
    include_standard = config.get("include_standard", None)

    return create_brain_pipeline(
        role=role,
        module_configs=modules,
        include_standard_modules=include_standard,
    )
