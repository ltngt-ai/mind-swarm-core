"""Configuration for DSPy integration."""

from typing import Any

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class DSPyConfig(BaseSettings):
    """Configuration for DSPy integration with Mind-Swarm."""

    # Model configuration
    model_provider: str = Field(
        default="openrouter",
        description="Model provider to use (openrouter, openai, etc.)",
    )

    model_name: str = Field(
        default="openai/gpt-4o-mini",
        description="Model name to use for DSPy operations",
    )

    api_base: str | None = Field(
        default="https://openrouter.ai/api/v1",
        description="API base URL for the model provider",
    )

    api_key: str | None = Field(
        default=None, description="API key for the model provider"
    )

    # Optimization settings
    optimization_cache_dir: str = Field(
        default="/tmp/mindswarm/dspy_cache",
        description="Directory for caching DSPy optimizations",
    )

    optimization_timeout: int = Field(
        default=1200,  # 20 minutes
        description="Timeout for optimization runs in seconds",
    )

    max_optimization_trials: int = Field(
        default=20, description="Maximum number of optimization trials"
    )

    # Runtime settings
    enable_hot_reload: bool = Field(
        default=True, description="Enable hot-reload of optimized modules"
    )

    trace_enabled: bool = Field(
        default=True, description="Enable execution tracing for debugging"
    )

    max_context_length: int = Field(
        default=32768, description="Maximum context length for the model"
    )

    # Agent-specific settings
    agent_optimization_enabled: bool = Field(
        default=True, description="Enable automatic optimization of agent prompts"
    )

    agent_dspy_static_prompts: bool = Field(
        default=True, description="Use DSPy for static prompt generation"
    )

    agent_dspy_ai_loops: bool = Field(
        default=True, description="Allow agents to use DSPy-based AI loops"
    )

    agent_optimization_schedule: str = Field(
        default="on_demand",
        description="When to optimize agents (on_demand, periodic, continuous)",
    )

    class Config:
        env_prefix = "DSPY_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"  # Ignore extra environment variables


class OptimizationConfig(BaseModel):
    """Configuration for a specific optimization run."""

    optimizer_type: str = Field(
        default="MIPROv2", description="Type of DSPy optimizer to use"
    )

    optimizer_params: dict[str, Any] = Field(
        default_factory=dict, description="Parameters for the optimizer"
    )

    metric_weights: dict[str, float] = Field(
        default_factory=lambda: {
            "task_completion": 0.4,
            "context_relevance": 0.3,
            "coordination_efficiency": 0.3,
        },
        description="Weights for different metrics in optimization",
    )

    min_examples: int = Field(
        default=10, description="Minimum number of examples needed for optimization"
    )

    validation_split: float = Field(
        default=0.2, description="Fraction of examples to use for validation"
    )

    early_stopping_patience: int = Field(
        default=3, description="Number of trials without improvement before stopping"
    )

    save_all_trials: bool = Field(
        default=False, description="Whether to save all optimization trials"
    )
