"""
Mind-Swarm Core - AI Agent Execution Engine

Mind-Swarm Core provides the foundational infrastructure for agent-first AI systems,
enabling dynamic loading of runtime data and hot reload capabilities.
"""

__version__ = "0.1.0"
__author__ = "LTNGT AI"
__email__ = "hello@ltngt.ai"

# Core infrastructure imports
from mind_swarm.core import exceptions as core_exceptions
from mind_swarm.core import logging as core_logging

# Schema imports for runtime interface definitions
from mind_swarm.schemas import session, task

__all__ = [
    "__version__",
    "__author__",
    "__email__",
    "core_logging",
    "core_exceptions",
    "session",
    "task",
]
