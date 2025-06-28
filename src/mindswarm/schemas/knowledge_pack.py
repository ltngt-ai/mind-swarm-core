"""
Knowledge Pack schema models for MindSwarm.

Provides structured knowledge content that can be injected into AI agent prompts.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class KnowledgePackSource(str, Enum):
    """Source types for knowledge packs."""

    PROJECT = "project"
    SYSTEM = "system"
    USER = "user"
    RUNTIME = "runtime"


class QuickRule(BaseModel):
    """A quick reference rule within a knowledge pack."""

    name: str = Field(..., description="Name of the rule")
    content: str = Field(..., description="Brief rule description")


class KnowledgeSection(BaseModel):
    """A section within a knowledge pack."""

    title: str = Field(..., description="Section title")
    content: str = Field(..., description="Section content")


class KnowledgePack(BaseModel):
    """A structured knowledge pack for AI agents."""

    # Core identification
    id: str = Field(..., description="Unique pack identifier")
    title: str = Field(..., description="Human readable title")
    version: str = Field(default="1.0", description="Pack version")
    author: Optional[str] = Field(default=None, description="Pack author")
    source: KnowledgePackSource = Field(
        default=KnowledgePackSource.SYSTEM, description="Pack source"
    )

    # Metadata
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None

    # Content
    summary: str = Field(..., description="Brief description of pack contents")
    tags: list[str] = Field(default_factory=list, description="Tags for categorization")
    categories: list[str] = Field(default_factory=list, description="Categories")

    # Structured content
    sections: list[KnowledgeSection] = Field(
        default_factory=list, description="Content sections"
    )
    quick_rules: list[QuickRule] = Field(
        default_factory=list, description="Quick reference rules"
    )
    deep_dives: dict[str, str] = Field(
        default_factory=dict, description="Detailed technical content"
    )

    # Additional metadata
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional pack metadata"
    )

    def to_prompt_content(self) -> str:
        """Convert the knowledge pack to prompt content."""
        content_parts = []

        # Title and summary
        content_parts.append(f"# {self.title}")
        content_parts.append(f"{self.summary}")

        # Quick rules
        if self.quick_rules:
            content_parts.append("\n## Quick Rules")
            for rule in self.quick_rules:
                content_parts.append(f"- **{rule.name}**: {rule.content}")

        # Sections
        for section in self.sections:
            content_parts.append(f"\n## {section.title}")
            content_parts.append(section.content)

        # Deep dives
        if self.deep_dives:
            content_parts.append("\n## Deep Dives")
            for dive_name, dive_content in self.deep_dives.items():
                content_parts.append(f"\n### {dive_name}")
                content_parts.append(dive_content)

        return "\n".join(content_parts)

    def has_tag(self, tag: str) -> bool:
        """Check if pack has a specific tag."""
        return tag in self.tags

    def has_category(self, category: str) -> bool:
        """Check if pack belongs to a specific category."""
        return category in self.categories

    @classmethod
    def from_yaml_dict(cls, data: dict[str, Any]) -> "KnowledgePack":
        """Create a knowledge pack from YAML data."""
        # Convert sections from dict format to KnowledgeSection objects
        if "sections" in data and isinstance(data["sections"], list):
            sections = []
            for section_data in data["sections"]:
                if isinstance(section_data, dict):
                    sections.append(KnowledgeSection(**section_data))
                else:
                    # Handle simple string sections
                    sections.append(
                        KnowledgeSection(title="Content", content=str(section_data))
                    )
            data["sections"] = sections

        # Convert quick_rules from dict format to QuickRule objects
        if "quick_rules" in data and isinstance(data["quick_rules"], list):
            quick_rules = []
            for rule_data in data["quick_rules"]:
                if isinstance(rule_data, dict):
                    quick_rules.append(QuickRule(**rule_data))
            data["quick_rules"] = quick_rules

        return cls(**data)


class IndexPack(KnowledgePack):
    """A special knowledge pack that provides navigation/overview information."""

    agent_type: str = Field(..., description="Agent type this index pack serves")
    available_knowledge: list[str] = Field(
        default_factory=list, description="List of available knowledge pack IDs"
    )

    def __init__(self, **data):
        # Set default values for index packs
        data.setdefault("title", f"Index Pack for {data.get('agent_type', 'Unknown')}")
        data.setdefault(
            "summary",
            f"Navigation and overview for {data.get('agent_type', 'unknown')} agents",
        )
        data.setdefault("source", KnowledgePackSource.SYSTEM)
        data.setdefault("categories", ["index", "navigation"])
        super().__init__(**data)
