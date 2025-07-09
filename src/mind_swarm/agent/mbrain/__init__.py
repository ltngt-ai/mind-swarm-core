"""M-Brain (Multi-Brain) agent architecture.

This module implements agents with multiple specialized brains working
symbiotically. Each brain has a specific role and cognitive specialization.
"""

from ..mbrain_agent import MBrainAgent
from .brain_config import BrainConfig, BrainRole, MBrainConfig
from .brain_coordinator import BrainCoordinator
from .brain_dspy_ai_loop import BrainDSPyAILoop
from .brain_pipeline_factory import (
    create_brain_pipeline,
    create_brain_pipeline_from_config,
    get_brain_module,
)
from .doer_brain_pipeline import create_doer_brain_pipeline
from .knowledge_brain_pipeline import create_knowledge_brain_pipeline
from .mbrain_narrative_logger import MBrainNarrativeLogger
from .mlflow_integration import (
    MLflowDSPyTracker,
    configure_mlflow_for_mbrain,
    get_mlflow_tracker,
)

__all__ = [
    "BrainRole",
    "BrainConfig",
    "MBrainConfig",
    "BrainCoordinator",
    "BrainDSPyAILoop",
    "MBrainAgent",
    "MBrainNarrativeLogger",
    # Pipeline creation
    "create_brain_pipeline",
    "create_brain_pipeline_from_config",
    "get_brain_module",
    # Legacy functions (for compatibility)
    "create_knowledge_brain_pipeline",
    "create_doer_brain_pipeline",
    # MLflow integration
    "MLflowDSPyTracker",
    "configure_mlflow_for_mbrain",
    "get_mlflow_tracker",
]
