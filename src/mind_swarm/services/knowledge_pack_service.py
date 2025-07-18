"""
Knowledge Pack Service for Mind-Swarm.

Loads and manages structured knowledge content from YAML files using the runtime schema.
Supports both system knowledge (mind-swarm-runtime) and per-project knowledge.
"""

import os
from pathlib import Path
from typing import Any

import yaml

from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class KnowledgeResult:
    """Result from knowledge search operations."""

    def __init__(
        self,
        pack: "RuntimeKnowledgePack",
        relevance_score: float = 1.0,
        match_reason: str = "",
    ):
        """Initialize knowledge result.

        Args:
            pack: The knowledge pack
            relevance_score: Score indicating relevance (0.0 to 1.0)
            match_reason: Why this pack matched (for debugging)
        """
        self.pack = pack
        self.relevance_score = relevance_score
        self.match_reason = match_reason

    @property
    def pack_id(self) -> str:
        return self.pack.id

    @property
    def name(self) -> str:
        return self.pack.name

    @property
    def description(self) -> str:
        return self.pack.description

    @property
    def categories(self) -> list[str]:
        """Get categories from the pack."""
        return self.pack.categories

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for tool results."""
        return {
            "pack_id": self.pack_id,
            "name": self.name,
            "description": self.description,
            "categories": self.categories,
            "relevance_score": self.relevance_score,
            "match_reason": self.match_reason,
            "difficulty": self.pack.difficulty,
            "provides": self.pack.provides,
        }


class RuntimeKnowledgePack:
    """A knowledge pack loaded from runtime YAML schema."""

    id: str
    name: str
    description: str
    version: str
    manifest: dict[str, Any]
    tags: list[str]
    difficulty: str
    prerequisites: list[str]
    metadata: dict[str, Any]
    sections: list[dict[str, Any]]
    default_sections: list[str]
    source: str
    provides: list[str]
    dependencies: list[str]
    trust_level: str
    size: str
    abstract: str
    categories: list[str]
    search_terms: list[str]
    related_packs: list[str]

    def __init__(self, data: dict[str, Any], source: str = "unknown") -> None:
        """Initialize from YAML data.

        Args:
            data: YAML data dictionary
            source: Source identifier (e.g., "runtime-core", "runtime-specialized")
        """
        self.id = data.get("id", "unknown")
        self.name = data.get("name", "Unnamed Pack")
        self.description = data.get("description", "")
        self.version = data.get("version", "1.0.0")
        self.manifest = data.get("manifest", {})
        self.tags = data.get("tags", [])
        self.difficulty = data.get("difficulty", "beginner")
        self.prerequisites = data.get("prerequisites", [])
        self.metadata = data.get("metadata", {})
        self.sections = data.get("sections", [])
        self.default_sections = data.get(
            "default_sections", data.get("pre_explored", [])
        )  # Sections to show by default
        self.source = source  # Track where this pack came from

        # Extract manifest properties
        self.provides = self.manifest.get("provides", [])
        self.dependencies = self.manifest.get("dependencies", [])
        self.trust_level = self.manifest.get("trust_level", "experimental")
        self.size = self.manifest.get("size", "unknown")

        # New enhanced metadata for discovery
        self.abstract = data.get("abstract", self.description)  # Brief summary
        self.categories = data.get("categories", self.tags)  # Dedicated categories
        self.search_terms = data.get("search_terms", [])  # Keywords for search
        self.related_packs = data.get("related_packs", [])  # Related pack IDs

        # Validate default_sections references
        if self.default_sections:
            section_ids = {
                section.get("id")
                for section in self.sections
                if isinstance(section, dict)
            }
            for section_id in self.default_sections:
                if section_id not in section_ids:
                    logger.warning(
                        f"Knowledge pack '{self.id}' has invalid default_section reference: '{section_id}' not found in sections"
                    )

    def to_prompt_content(self) -> str:
        """Convert the knowledge pack to prompt content."""
        content_parts = []

        # Add minimal header marker for tracking
        content_parts.append(f"-=-=-= Knowledge Pack: {self.id} -=-=-=")

        # If default sections are specified, only include those sections' content
        if self.default_sections:
            found_sections = False
            for section_id in self.default_sections:
                section = self._find_section_by_id(section_id)
                if section:
                    # Add section content directly without extra headers
                    content_parts.append(section.get("content", "").strip())
                    found_sections = True
                else:
                    # Warn about missing section
                    logger.warning(
                        f"Knowledge pack '{self.id}' references missing section '{section_id}' in default_sections"
                    )

            # If no sections were found, warn and show all sections as fallback
            if not found_sections:
                logger.warning(
                    f"Knowledge pack '{self.id}' has default_sections but none were found. Showing all sections as fallback."
                )
                for section in self.sections:
                    if isinstance(section, dict):
                        section_content = section.get("content", "")
                        content_parts.append(section_content.strip())
        else:
            # Show all sections without extra headers
            for section in self.sections:
                if isinstance(section, dict):
                    section_content = section.get("content", "")
                    content_parts.append(section_content.strip())

        # Add end marker
        content_parts.append(f"-=-=-= End Knowledge Pack: {self.id} -=-=-=")

        return "\n\n".join(content_parts)

    def has_tag(self, tag: str) -> bool:
        """Check if pack has a specific tag."""
        return tag in self.tags

    def has_capability(self, capability: str) -> bool:
        """Check if pack provides a specific capability."""
        return capability in self.provides

    def _find_section_by_id(self, section_id: str) -> dict | None:
        """Find a section by its ID."""
        for section in self.sections:
            if isinstance(section, dict) and section.get("id") == section_id:
                return section
        return None


class KnowledgePackService:
    """Service for managing runtime knowledge packs."""

    def __init__(self) -> None:
        """Initialize the knowledge pack service."""
        self.packs: dict[str, RuntimeKnowledgePack] = {}
        self.runtime_path: Path | None = None
        self.project_paths: set[Path] = set()
        self._load_runtime_packs()

    def _find_runtime_directory(self) -> Path | None:
        """Find the mind-swarm-runtime directory."""
        # Start from current directory and work up
        current = Path.cwd()
        for parent in [current] + list(current.parents):
            runtime_dir = parent / "mind-swarm-runtime"
            if runtime_dir.exists() and (runtime_dir / "knowledge").exists():
                return runtime_dir / "knowledge"

        # Try environment variable
        runtime_env = os.environ.get("MINDSWARM_RUNTIME_PATH")
        if runtime_env:
            runtime_path = Path(runtime_env) / "knowledge"
            if runtime_path.exists():
                return runtime_path

        return None

    def _discover_knowledge_subdirectories(
        self, knowledge_base_path: Path
    ) -> list[str]:
        """Dynamically discover all subdirectories containing knowledge packs.

        Args:
            knowledge_base_path: Path to the knowledge base directory

        Returns:
            List of subdirectory names, including empty string for root directory
        """
        if not knowledge_base_path.exists():
            logger.debug(f"Knowledge base path does not exist: {knowledge_base_path}")
            return [""]  # Include root directory even if base doesn't exist

        subdirectories = [""]  # Always include root directory

        try:
            # Find all subdirectories that contain .yaml files (excluding schema.yaml)
            for item in knowledge_base_path.iterdir():
                if item.is_dir():
                    # Check if this directory contains any .yaml files
                    yaml_files = list(item.glob("*.yaml"))
                    non_schema_yaml = [f for f in yaml_files if f.name != "schema.yaml"]

                    if non_schema_yaml:
                        subdirectories.append(item.name)
                        logger.debug(
                            f"Found knowledge subdirectory: {item.name} (contains {len(non_schema_yaml)} yaml files)"
                        )

        except Exception as e:
            logger.warning(
                f"Error discovering knowledge subdirectories in {knowledge_base_path}: {e}"
            )

        logger.info(f"Discovered knowledge subdirectories: {subdirectories}")
        return subdirectories

    def _load_runtime_packs(self) -> None:
        """Load knowledge packs from the runtime directory."""
        runtime_dir = self._find_runtime_directory()
        if not runtime_dir:
            logger.warning("Could not find mind-swarm-runtime/knowledge directory")
            return

        self.runtime_path = runtime_dir

        # Dynamically discover all subdirectories containing .yaml files
        subdirectories = self._discover_knowledge_subdirectories(runtime_dir)

        for subdir_name in subdirectories:
            if subdir_name:  # Non-empty string means it's a subdirectory
                subdir_path = runtime_dir / subdir_name
                source_name = f"runtime-{subdir_name}"
            else:  # Empty string means root directory
                subdir_path = runtime_dir
                source_name = "runtime-root"

            if subdir_path.exists():
                self._load_packs_from_directory(subdir_path, source_name)
                logger.debug(
                    f"Loaded knowledge packs from {subdir_path} (source: {source_name})"
                )

        logger.info(
            f"Loaded {len(self.packs)} runtime knowledge packs from {runtime_dir}"
        )

    def _load_packs_from_directory(self, directory: Path, source: str) -> None:
        """Load all YAML knowledge packs from a directory."""
        if not directory.exists():
            return

        for yaml_file in directory.glob("*.yaml"):
            # Skip schema.yaml files as they're not knowledge packs
            if yaml_file.name == "schema.yaml":
                continue

            try:
                with open(yaml_file, encoding="utf-8") as f:
                    pack_data = yaml.safe_load(f)

                if not pack_data or not isinstance(pack_data, dict):
                    logger.warning(f"Invalid YAML structure in {yaml_file}")
                    continue

                pack = RuntimeKnowledgePack(pack_data, source)

                # Add sort_order metadata based on filename
                # This helps maintain order for numbered files like "01-basics.yaml"
                filename = yaml_file.stem  # Get filename without extension
                pack.metadata["sort_order"] = filename

                self.packs[pack.id] = pack
                logger.debug(
                    f"Loaded knowledge pack '{pack.id}' from {yaml_file} (source: {source}, sort_order: {filename})"
                )

            except Exception as e:
                logger.warning(f"Failed to load knowledge pack from {yaml_file}: {e}")

    def add_project_path(self, path: Path) -> None:
        """Add a project path for discovering project-specific knowledge packs."""
        self.project_paths.add(path)
        self._load_project_packs(path)

    def _load_project_packs(self, project_path: Path) -> None:
        """Load knowledge packs from a project directory."""
        knowledge_dir = project_path / ".mindswarm" / "knowledge"
        if knowledge_dir.exists():
            self._load_packs_from_directory(
                knowledge_dir, f"project-{project_path.name}"
            )

    # ========== NEW SIMPLIFIED API ==========

    def search_knowledge(
        self, query: str, categories: list[str] | None = None, limit: int = 10
    ) -> list[KnowledgeResult]:
        """Search for knowledge packs matching the query.

        Args:
            query: Search query (keywords)
            categories: Optional list of categories to filter by
            limit: Maximum number of results to return

        Returns:
            List of KnowledgeResult objects sorted by relevance
        """
        results = []
        query_lower = query.lower()
        query_words = set(query_lower.split())

        for pack in self.packs.values():
            # Skip if category filter doesn't match
            if categories and not any(cat in pack.categories for cat in categories):
                continue

            score = 0.0
            match_reasons = []

            # Check name (highest weight)
            if query_lower in pack.name.lower():
                score += 1.0
                match_reasons.append("name")

            # Check abstract/description
            if query_lower in pack.abstract.lower():
                score += 0.8
                match_reasons.append("description")

            # Check search terms (high weight)
            search_text = " ".join(pack.search_terms).lower()
            if query_lower in search_text:
                score += 0.9
                match_reasons.append("search_terms")

            # Check word matches in search terms
            for word in query_words:
                if word in search_text:
                    score += 0.3

            # Check categories/tags
            category_text = " ".join(pack.categories).lower()
            if query_lower in category_text:
                score += 0.6
                match_reasons.append("categories")

            # Check provides
            provides_text = " ".join(pack.provides).lower()
            if query_lower in provides_text:
                score += 0.7
                match_reasons.append("provides")

            if score > 0:
                result = KnowledgeResult(
                    pack=pack,
                    relevance_score=min(score, 1.0),  # Cap at 1.0
                    match_reason=", ".join(match_reasons),
                )
                results.append(result)

        # Sort by relevance score (descending)
        results.sort(key=lambda r: r.relevance_score, reverse=True)

        return results[:limit]

    def browse_by_category(
        self, category: str, limit: int = 50
    ) -> list[KnowledgeResult]:
        """Browse knowledge packs by category.

        Args:
            category: Category to browse
            limit: Maximum number of results to return (default 50)

        Returns:
            List of KnowledgeResult objects in that category
        """
        results = []

        for pack in self.packs.values():
            if category in pack.categories:
                result = KnowledgeResult(
                    pack=pack, relevance_score=1.0, match_reason=f"category: {category}"
                )
                results.append(result)

        # Sort by name
        results.sort(key=lambda r: r.name)
        return results[:limit]

    def get_related_packs(self, pack_id: str) -> list[KnowledgeResult]:
        """Get packs related to the specified pack.

        Args:
            pack_id: ID of the pack to find related packs for

        Returns:
            List of related KnowledgeResult objects
        """
        pack = self.packs.get(pack_id)
        if not pack:
            return []

        results = []

        # Direct related packs
        for related_id in pack.related_packs:
            related_pack = self.packs.get(related_id)
            if related_pack:
                result = KnowledgeResult(
                    pack=related_pack,
                    relevance_score=1.0,
                    match_reason="explicitly_related",
                )
                results.append(result)

        # Packs with shared categories
        for other_pack in self.packs.values():
            if other_pack.id == pack_id:
                continue

            shared_categories = set(pack.categories) & set(other_pack.categories)
            if shared_categories:
                score = len(shared_categories) / max(
                    len(pack.categories), len(other_pack.categories)
                )
                result = KnowledgeResult(
                    pack=other_pack,
                    relevance_score=score * 0.7,  # Lower than explicit relations
                    match_reason=f"shared_categories: {', '.join(shared_categories)}",
                )
                results.append(result)

        # Sort by relevance
        results.sort(key=lambda r: r.relevance_score, reverse=True)
        return results[:10]  # Limit to 10 related packs

    def get_pack_summary(self, pack_id: str) -> str | None:
        """Get a brief summary of a knowledge pack.

        Args:
            pack_id: ID of the pack to summarize

        Returns:
            Brief summary string or None if pack not found
        """
        pack = self.packs.get(pack_id)
        if not pack:
            return None

        summary_parts = [f"# {pack.name}"]
        summary_parts.append(f"**Abstract**: {pack.abstract}")

        if pack.categories:
            summary_parts.append(f"**Categories**: {', '.join(pack.categories)}")

        if pack.difficulty:
            summary_parts.append(f"**Difficulty**: {pack.difficulty}")

        if pack.provides:
            summary_parts.append(f"**Provides**: {', '.join(pack.provides)}")

        if pack.prerequisites:
            summary_parts.append(f"**Prerequisites**: {', '.join(pack.prerequisites)}")

        summary_parts.append(
            f'\n*Use `get_knowledge pack_id="{pack_id}"` for full content*'
        )

        return "\n".join(summary_parts)

    def list_categories(self) -> list[str]:
        """Get all available categories across all packs.

        Returns:
            Sorted list of unique categories
        """
        categories = set()
        for pack in self.packs.values():
            categories.update(pack.categories)
        return sorted(categories)

    def recommend_for_context(
        self, context: str, agent_type: str | None = None, limit: int = 5
    ) -> list[KnowledgeResult]:
        """Recommend knowledge packs for a given context.

        Args:
            context: Context description (task, problem, etc.)
            agent_type: Optional agent type for filtering
            limit: Maximum number of recommendations

        Returns:
            List of recommended KnowledgeResult objects
        """
        # For now, use search functionality
        # Future: could use LLM or more sophisticated matching
        search_results = self.search_knowledge(context, limit=limit * 2)

        # Filter by agent type if specified
        if agent_type:
            filtered_results = []
            for result in search_results:
                # Check if pack mentions the agent type or is generally applicable
                if (
                    agent_type.lower() in result.pack.abstract.lower()
                    or agent_type.lower() in " ".join(result.pack.search_terms).lower()
                    or "agent" in result.pack.categories
                ):
                    filtered_results.append(result)
            search_results = filtered_results

        return search_results[:limit]

    # ========== CORE FUNCTIONALITY ==========

    def get_knowledge_pack(self, pack_id: str) -> RuntimeKnowledgePack | None:
        """Get a specific knowledge pack by ID.

        Args:
            pack_id: The ID of the knowledge pack to retrieve

        Returns:
            The knowledge pack if found, None otherwise
        """
        return self.packs.get(pack_id)

    def load_pack(self, pack_id: str) -> RuntimeKnowledgePack | None:
        """Load a specific knowledge pack by ID (alias for get_knowledge_pack)."""
        return self.packs.get(pack_id)

    def create_knowledge_index(self, agent_type: str | None = None) -> str:
        """Create a knowledge index for agent static memory.

        Instead of dumping all knowledge content, create an index that helps
        agents discover what knowledge is available.

        Args:
            agent_type: Optional agent type for filtering recommendations

        Returns:
            Formatted knowledge index string for static memory
        """
        index_parts = ["=== Available Knowledge ==="]

        # Get all categories for browsing
        categories = self.list_categories()
        if categories:
            index_parts.append(f"\n📂 **Browse by Category**: {', '.join(categories)}")
            index_parts.append(
                '   Use: browse_knowledge category="<category>" to explore'
            )

        # Show a few sample packs as examples
        sample_packs = list(self.packs.values())[:5]
        if sample_packs:
            index_parts.append("\n📚 **Sample Knowledge Packs**:")
            for pack in sample_packs:
                index_parts.append(
                    f"• {pack.name} ({pack.id}): {pack.abstract[:80]}..."
                )

        # Add search help
        index_parts.append("\n🔍 **Finding Knowledge**:")
        index_parts.append(
            '• search_knowledge query="your topic" - Find relevant packs'
        )
        index_parts.append(
            '• browse_knowledge category="category" - Explore by category'
        )
        index_parts.append(
            '• get_knowledge pack_id="pack-id" - Get specific pack content'
        )
        index_parts.append('• summarize_knowledge pack_id="pack-id" - Get pack summary')

        # Add agent-specific recommendations if provided
        if agent_type:
            recommendations = self.recommend_for_context(
                f"{agent_type} agent", agent_type, limit=3
            )
            if recommendations:
                index_parts.append(
                    f"\n💡 **Recommended for {agent_type.title()} Agents**:"
                )
                for result in recommendations:
                    index_parts.append(
                        f"• {result.name} ({result.pack_id}): {result.pack.abstract[:60]}..."
                    )

        return "\n".join(index_parts)


# Global service instance
_knowledge_pack_service: KnowledgePackService | None = None


def get_knowledge_pack_service() -> KnowledgePackService:
    """Get the global knowledge pack service instance."""
    global _knowledge_pack_service
    if _knowledge_pack_service is None:
        _knowledge_pack_service = KnowledgePackService()
    return _knowledge_pack_service
