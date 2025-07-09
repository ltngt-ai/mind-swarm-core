"""Configuration structures for M-Brain agents.

Defines the configuration for multi-brain agents where each brain
has specific roles and capabilities.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class BrainRole(Enum):
    """Roles that brains can play in an M-Brain agent."""

    KNOWLEDGE = "knowledge"  # Curates context, finds relevant information
    DOER = "doer"  # Executes tasks, uses tools, generates responses
    REVIEWER = "reviewer"  # Reviews outputs before sending (future)
    PLANNER = "planner"  # Long-term planning brain (future)
    MEMORY = "memory"  # Persistent memory management (future)


@dataclass
class BrainConfig:
    """Configuration for a single brain in an M-Brain agent."""

    role: BrainRole
    model_id: str
    temperature: float = 0.7
    max_context_tokens: int = 32000
    pipeline_type: str = "standard"  # or "knowledge", "doer", etc.
    pipeline_config: dict[str, Any] = field(default_factory=dict)

    # Model-specific settings
    provider: str = "openai"
    api_key: str | None = None

    # Brain-specific behaviors
    wake_priority: int = 0  # Lower numbers wake first
    can_wake_others: bool = True
    shares_monologue: bool = False  # Whether other brains see this brain's thoughts

    # Brain-specific tool sets
    tool_sets: list[str] | None = None  # List of tool set names this brain can use

    # Static memory configuration
    static_memory: dict[str, Any] = field(default_factory=dict)
    # Expected structure:
    # {
    #   "knowledge_packs": ["pack-id-1", "pack-id-2"],  # Manually specified packs
    #   # Tool knowledge packs are auto-loaded based on tool_sets
    #   # - Tools in the specified tool_sets will have their knowledge packs loaded
    #   # - Each tool references its knowledge pack via the "knowledge_pack" field
    #   # - Only tools from allowed tool_sets will have their packs loaded
    # }

    def __post_init__(self) -> None:
        """Validate brain configuration."""
        if self.role == BrainRole.KNOWLEDGE:
            # Knowledge brain typically needs larger context
            if self.max_context_tokens < 50000:
                self.max_context_tokens = 100000
            # Knowledge brain wakes first
            if self.wake_priority == 0:
                self.wake_priority = 1

        elif self.role == BrainRole.DOER:
            # Doer brain wakes after knowledge brain
            if self.wake_priority == 0:
                self.wake_priority = 10


@dataclass
class MBrainConfig:
    """Configuration for a multi-brain agent."""

    brains: dict[BrainRole, BrainConfig]

    # Coordination settings
    max_feedback_loops: int = 5  # Max times doer can request more info
    share_narrative_log: bool = True  # All brains write to same log
    brain_communication_format: str = "structured"  # or "natural"

    # Memory sharing
    shared_working_memory: bool = True
    memory_size_limit: int = 10  # Number of memory items

    def __post_init__(self) -> None:
        """Validate M-Brain configuration."""
        if not self.brains:
            raise ValueError("M-Brain must have at least one brain")

        # For bi-brain, ensure we have knowledge and doer
        if len(self.brains) == 2:
            if BrainRole.KNOWLEDGE not in self.brains:
                raise ValueError("Bi-brain configuration must have a KNOWLEDGE brain")
            if BrainRole.DOER not in self.brains:
                raise ValueError("Bi-brain configuration must have a DOER brain")

    @classmethod
    def create_bibrain(
        cls,
        knowledge_model: str = "claude-3-opus-20240229",
        doer_model: str = "gpt-4-turbo-preview",
        knowledge_temp: float = 0.3,
        doer_temp: float = 0.7,
    ) -> "MBrainConfig":
        """Create a standard bi-brain configuration."""
        return cls(
            brains={
                BrainRole.KNOWLEDGE: BrainConfig(
                    role=BrainRole.KNOWLEDGE,
                    model_id=knowledge_model,
                    temperature=knowledge_temp,
                    max_context_tokens=200000,
                    pipeline_type="knowledge",
                    provider="anthropic" if "claude" in knowledge_model else "openai",
                ),
                BrainRole.DOER: BrainConfig(
                    role=BrainRole.DOER,
                    model_id=doer_model,
                    temperature=doer_temp,
                    max_context_tokens=32000,
                    pipeline_type="doer",
                    provider="openai",
                ),
            }
        )
