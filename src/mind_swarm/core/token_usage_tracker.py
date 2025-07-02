"""
Token Usage and Cost Tracking for AI Services

This module provides tracking of token usage and cost estimation
across all AI service providers and agents.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from mind_swarm.ai_models.model_capabilities import get_model_pricing
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class TokenUsage:
    """Represents token usage for a single AI interaction"""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    reasoning_tokens: int = 0
    image_tokens: int = 0
    cached_tokens: int = 0  # Tokens served from cache
    total_tokens: int | None = None  # Explicitly provided total
    pricing: dict[str, float] | None = None  # Per-token pricing information

    @property
    def calculated_total(self) -> int:
        """Calculate total tokens from components"""
        return (
            self.prompt_tokens
            + self.completion_tokens
            + self.reasoning_tokens
            + self.image_tokens
        )

    @property
    def total(self) -> int:
        """Total tokens used (uses explicit total if provided, otherwise calculates)"""
        return (
            self.total_tokens
            if self.total_tokens is not None
            else self.calculated_total
        )

    def add(self, other: "TokenUsage") -> "TokenUsage":
        """Add another TokenUsage to this one"""
        # Calculate new total if both have explicit totals, otherwise let it be calculated
        new_total = None
        if self.total_tokens is not None and other.total_tokens is not None:
            new_total = self.total_tokens + other.total_tokens

        return TokenUsage(
            prompt_tokens=self.prompt_tokens + other.prompt_tokens,
            completion_tokens=self.completion_tokens + other.completion_tokens,
            reasoning_tokens=self.reasoning_tokens + other.reasoning_tokens,
            image_tokens=self.image_tokens + other.image_tokens,
            cached_tokens=self.cached_tokens + other.cached_tokens,
            total_tokens=new_total,
        )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary"""
        result: dict[str, Any] = {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "image_tokens": self.image_tokens,
            "cached_tokens": self.cached_tokens,
            "total_tokens": self.total,  # Use the property that handles explicit vs calculated
        }

        # Include pricing if available
        if self.pricing:
            result["pricing"] = self.pricing

        return result


@dataclass
class UsageRecord:
    """A record of token usage with metadata"""

    agent_id: str
    project_id: str
    model: str
    provider: str
    usage: TokenUsage
    cost: float
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization"""
        return {
            "agent_id": self.agent_id,
            "project_id": self.project_id,
            "model": self.model,
            "provider": self.provider,
            "usage": self.usage.to_dict(),
            "cost": self.cost,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
        }


class TokenUsageTracker:
    """
    Tracks token usage and costs across agents and projects.

    This tracker maintains usage statistics and can generate
    reports for billing and monitoring purposes.
    """

    def __init__(self) -> None:
        # Current session usage by agent
        self._agent_usage: dict[str, TokenUsage] = defaultdict(TokenUsage)

        # Current session usage by project
        self._project_usage: dict[str, TokenUsage] = defaultdict(TokenUsage)

        # Current session costs by agent
        self._agent_costs: dict[str, float] = defaultdict(float)

        # Current session costs by project
        self._project_costs: dict[str, float] = defaultdict(float)

        # Historical records (could be persisted)
        self._usage_history: list[UsageRecord] = []

        # Model usage tracking
        self._model_usage: dict[str, TokenUsage] = defaultdict(TokenUsage)

    def record_usage(
        self,
        agent_id: str,
        project_id: str,
        model: str,
        provider: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        reasoning_tokens: int = 0,
        image_tokens: int = 0,
        cached_tokens: int = 0,
        total_tokens: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> UsageRecord:
        """
        Record token usage for an AI interaction.

        Args:
            agent_id: The agent that made the request
            project_id: The project context
            model: The AI model used
            provider: The AI provider used
            prompt_tokens: Number of prompt tokens
            completion_tokens: Number of completion tokens
            reasoning_tokens: Number of reasoning tokens (if applicable)
            image_tokens: Number of image tokens (if applicable)
            metadata: Additional metadata to store

        Returns:
            UsageRecord with calculated cost
        """
        # Get pricing information from model registry
        pricing_info = self._get_model_pricing(model, provider)

        # Create usage object
        usage = TokenUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            image_tokens=image_tokens,
            cached_tokens=cached_tokens,
            total_tokens=total_tokens,
            pricing=pricing_info,
        )

        # Calculate cost based on model pricing
        cost = self._calculate_cost(model, usage)

        # Update aggregates
        self._agent_usage[agent_id] = self._agent_usage[agent_id].add(usage)
        self._project_usage[project_id] = self._project_usage[project_id].add(usage)
        self._model_usage[model] = self._model_usage[model].add(usage)

        self._agent_costs[agent_id] += cost
        self._project_costs[project_id] += cost

        # Create record
        record = UsageRecord(
            agent_id=agent_id,
            project_id=project_id,
            model=model,
            provider=provider,
            usage=usage,
            cost=cost,
            metadata=metadata or {},
        )

        # Store in history
        self._usage_history.append(record)

        logger.debug(
            f"Recorded usage for {agent_id}: "
            f"{usage.total_tokens} tokens (${cost:.4f}) "
            f"using {provider}/{model}"
        )

        return record

    def _get_model_pricing(self, model: str, provider: str) -> dict[str, float] | None:
        """
        Get pricing information for a model from the model registry.

        Args:
            model: The model identifier
            provider: The provider name

        Returns:
            Dictionary with per-token pricing or None if not available
        """
        try:
            from mind_swarm.ai_models.model_registry import get_model_registry

            registry = get_model_registry()
            # Construct model_id from provider and model
            model_id = f"{provider}/{model}" if provider and model else model
            model_info = registry.get_model_info(model_id)

            if model_info:
                return {
                    "prompt": model_info.prompt_price,
                    "completion": model_info.completion_price,
                    "image": model_info.image_price,
                }
        except Exception as e:
            logger.debug(f"Could not get pricing for {model}: {e}")

        return None

    def _calculate_cost(self, model: str, usage: TokenUsage) -> float:
        """
        Calculate cost based on model pricing.

        Args:
            model: Model identifier
            usage: Token usage

        Returns:
            Estimated cost in USD
        """
        pricing = get_model_pricing(model)

        # Helper to extract price from various formats
        def extract_price(price_value: Any, max_depth: int = 5) -> float:
            """Extract price from various formats with protection against deep nesting."""
            if max_depth <= 0:
                return 0.0

            if isinstance(price_value, int | float):
                return float(price_value)
            elif isinstance(price_value, str):
                try:
                    return float(price_value)
                except ValueError:
                    return 0.0
            elif isinstance(price_value, list):
                # Traverse nested arrays to find the first non-list value
                for item in price_value:
                    if item is not None:
                        result = extract_price(item, max_depth - 1)
                        if result > 0:
                            return result
                return 0.0
            else:
                return 0.0

        # Prices are per 1M tokens, so divide by 1,000,000
        prompt_cost = (usage.prompt_tokens / 1_000_000) * extract_price(
            pricing.get("prompt", 0.0)
        )
        completion_cost = (usage.completion_tokens / 1_000_000) * extract_price(
            pricing.get("completion", 0.0)
        )
        reasoning_cost = (usage.reasoning_tokens / 1_000_000) * extract_price(
            pricing.get("reasoning", 0.0)
        )
        image_cost = (usage.image_tokens / 1_000_000) * extract_price(
            pricing.get("image", 0.0)
        )

        total_cost = prompt_cost + completion_cost + reasoning_cost + image_cost

        return total_cost

    def get_agent_usage(self, agent_id: str) -> dict[str, Any]:
        """
        Get usage summary for an agent.

        Args:
            agent_id: The agent to query

        Returns:
            Dictionary with usage and cost information
        """
        return {
            "agent_id": agent_id,
            "usage": self._agent_usage[agent_id].to_dict(),
            "cost": self._agent_costs[agent_id],
            "session_records": len(
                [r for r in self._usage_history if r.agent_id == agent_id]
            ),
        }

    def get_project_usage(self, project_id: str) -> dict[str, Any]:
        """
        Get usage summary for a project.

        Args:
            project_id: The project to query

        Returns:
            Dictionary with usage and cost information
        """
        # Get agent breakdown for this project
        agent_breakdown: dict[str, dict[str, Any]] = {}
        for record in self._usage_history:
            if record.project_id == project_id:
                if record.agent_id not in agent_breakdown:
                    agent_breakdown[record.agent_id] = {
                        "usage": TokenUsage(),
                        "cost": 0.0,
                        "count": 0,
                    }
                agent_breakdown[record.agent_id]["usage"] = agent_breakdown[
                    record.agent_id
                ]["usage"].add(record.usage)
                agent_breakdown[record.agent_id]["cost"] += record.cost
                agent_breakdown[record.agent_id]["count"] += 1

        return {
            "project_id": project_id,
            "usage": self._project_usage[project_id].to_dict(),
            "cost": self._project_costs[project_id],
            "agent_breakdown": {
                agent_id: {
                    "usage": data["usage"].to_dict(),
                    "cost": data["cost"],
                    "count": data["count"],
                }
                for agent_id, data in agent_breakdown.items()
            },
        }

    def get_model_usage(self) -> dict[str, dict[str, Any]]:
        """
        Get usage breakdown by model.

        Returns:
            Dictionary mapping model names to usage statistics
        """
        model_stats = {}

        for model, usage in self._model_usage.items():
            # Calculate total cost for this model
            model_cost = sum(r.cost for r in self._usage_history if r.model == model)

            model_stats[model] = {
                "usage": usage.to_dict(),
                "cost": model_cost,
                "count": len([r for r in self._usage_history if r.model == model]),
            }

        return model_stats

    def get_usage_report(
        self,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        agent_id: str | None = None,
        project_id: str | None = None,
    ) -> dict[str, Any]:
        """
        Generate a comprehensive usage report.

        Args:
            start_time: Start of time range (inclusive)
            end_time: End of time range (exclusive)
            agent_id: Filter by specific agent
            project_id: Filter by specific project

        Returns:
            Comprehensive usage report
        """
        # Filter records
        filtered_records = self._usage_history

        if start_time:
            filtered_records = [
                r for r in filtered_records if r.timestamp >= start_time
            ]
        if end_time:
            filtered_records = [r for r in filtered_records if r.timestamp < end_time]
        if agent_id:
            filtered_records = [r for r in filtered_records if r.agent_id == agent_id]
        if project_id:
            filtered_records = [
                r for r in filtered_records if r.project_id == project_id
            ]

        # Aggregate statistics
        total_usage = TokenUsage()
        total_cost = 0.0
        model_breakdown: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"usage": TokenUsage(), "cost": 0.0, "count": 0}
        )
        provider_breakdown: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"usage": TokenUsage(), "cost": 0.0, "count": 0}
        )

        for record in filtered_records:
            total_usage = total_usage.add(record.usage)
            total_cost += record.cost

            model_breakdown[record.model]["usage"] = model_breakdown[record.model][
                "usage"
            ].add(record.usage)
            model_breakdown[record.model]["cost"] += record.cost
            model_breakdown[record.model]["count"] += 1

            provider_breakdown[record.provider]["usage"] = provider_breakdown[
                record.provider
            ]["usage"].add(record.usage)
            provider_breakdown[record.provider]["cost"] += record.cost
            provider_breakdown[record.provider]["count"] += 1

        return {
            "summary": {
                "total_usage": total_usage.to_dict(),
                "total_cost": total_cost,
                "record_count": len(filtered_records),
                "time_range": {
                    "start": start_time.isoformat() if start_time else None,
                    "end": end_time.isoformat() if end_time else None,
                },
            },
            "by_model": {
                model: {
                    "usage": data["usage"].to_dict(),
                    "cost": data["cost"],
                    "count": data["count"],
                }
                for model, data in model_breakdown.items()
            },
            "by_provider": {
                provider: {
                    "usage": data["usage"].to_dict(),
                    "cost": data["cost"],
                    "count": data["count"],
                }
                for provider, data in provider_breakdown.items()
            },
        }

    def clear_session_data(self) -> None:
        """Clear current session data (but keep history)"""
        self._agent_usage.clear()
        self._project_usage.clear()
        self._agent_costs.clear()
        self._project_costs.clear()
        self._model_usage.clear()
        logger.info("Cleared session usage data")

    def export_history(self) -> list[dict[str, Any]]:
        """Export usage history as JSON-serializable list"""
        return [record.to_dict() for record in self._usage_history]


# Global tracker instance
_usage_tracker: TokenUsageTracker | None = None


def get_usage_tracker() -> TokenUsageTracker:
    """Get the global usage tracker instance"""
    global _usage_tracker
    if _usage_tracker is None:
        _usage_tracker = TokenUsageTracker()
    return _usage_tracker
