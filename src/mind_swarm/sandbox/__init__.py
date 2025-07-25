"""Agent sandboxing infrastructure using Bubblewrap.

This module provides secure, isolated execution environments for Mind-Swarm agents
using Linux namespaces via Bubblewrap. Each agent runs in its own sandbox with:

- Isolated filesystem view (only sees its subspace)
- No network access by default
- Dropped capabilities
- Resource limits

The sandbox ensures agents cannot access system paths or escape their designated
subspace boundaries.
"""

from .agent_sandbox import AgentSandbox
from .sandbox_manager import SandboxManager

__all__ = ["AgentSandbox", "SandboxManager"]
