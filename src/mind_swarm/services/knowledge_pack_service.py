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


class RuntimeKnowledgePack:
    """A knowledge pack loaded from runtime YAML schema."""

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
        self.references = data.get("references", {})
        self.faq = data.get("faq", [])
        self.pre_explored = data.get("pre_explored", [])  # Sections to show by default
        self.source = source  # Track where this pack came from

        # Extract manifest properties
        self.provides = self.manifest.get("provides", [])
        self.dependencies = self.manifest.get("dependencies", [])
        self.trust_level = self.manifest.get("trust_level", "experimental")
        self.size = self.manifest.get("size", "unknown")

    def to_prompt_content(self) -> str:
        """Convert the knowledge pack to prompt content."""
        content_parts = []

        # Add section divider and title with unique markers
        content_parts.append(
            f"\n-=-=-= Knowledge Pack: {self.name} (pack_id: {self.id}) -=-=-="
        )
        content_parts.append("-" * 60)

        # Check if we have pre_explored sections
        if self.pre_explored:
            # Show only pre_explored sections initially
            for section_id in self.pre_explored:
                section = self._find_section_by_id(section_id)
                if section:
                    content_parts.append(f"\n{'-'*60}")
                    content_parts.append(
                        f"## {section.get('title', 'Untitled Section')}"
                    )
                    content_parts.append(f"{'-'*60}")
                    content_parts.append(section.get("content", ""))
        else:
            # Default behavior: show description and section index
            if self.description:
                content_parts.append(f"{self.description}")

            # Add section index
            if self.sections:
                content_parts.append("\n**Sections in this pack:**")
                for section in self.sections:
                    if isinstance(section, dict):
                        section_id = section.get("id", "")
                        section_title = section.get("title", "Untitled Section")
                        if section_id:
                            content_parts.append(
                                f"- [[#{section_id}]] - {section_title}"
                            )
                        else:
                            content_parts.append(f"- {section_title}")

        # Prerequisites
        if self.prerequisites and not self.pre_explored:
            content_parts.append(
                f"\n**Prerequisites:** {', '.join(self.prerequisites)}"
            )

        # Provides
        if self.provides and not self.pre_explored:
            content_parts.append(f"**Provides:** {', '.join(self.provides)}")

        # Sections - only show all sections if NOT using pre_explored
        if not self.pre_explored:
            for section in self.sections:
                if isinstance(section, dict):
                    section_title = section.get("title", "Untitled Section")
                    section_content = section.get("content", "")
                    content_parts.append(f"\n{'-'*60}")
                    content_parts.append(f"## {section_title}")
                    content_parts.append(f"{'-'*60}")
                    content_parts.append(section_content)

        # FAQ - only show if NOT using pre_explored
        if self.faq and not self.pre_explored:
            content_parts.append("\n## Frequently Asked Questions")
            for faq_item in self.faq:
                if isinstance(faq_item, dict):
                    question = faq_item.get("question", "")
                    answer = faq_item.get("answer", "")
                    if question and answer:
                        content_parts.append(f"\n**Q: {question}**")
                        content_parts.append(f"A: {answer}")

        # References - only show if NOT using pre_explored
        if self.references and not self.pre_explored:
            content_parts.append("\n## References")
            for ref_name, ref_target in self.references.items():
                content_parts.append(f"- {ref_name}: {ref_target}")

        # Add end marker
        content_parts.append(f"\n-=-=-=- End Knowledge Pack: {self.id} -=-=-=-")

        return "\n".join(content_parts)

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

    def _load_runtime_packs(self) -> None:
        """Load knowledge packs from the runtime directory."""
        runtime_dir = self._find_runtime_directory()
        if not runtime_dir:
            logger.warning("Could not find mind-swarm-runtime/knowledge directory")
            return

        self.runtime_path = runtime_dir

        # Load core packs
        core_dir = runtime_dir / "core"
        if core_dir.exists():
            self._load_packs_from_directory(core_dir, "runtime-core")

        # Load specialized packs
        specialized_dir = runtime_dir / "specialized"
        if specialized_dir.exists():
            self._load_packs_from_directory(specialized_dir, "runtime-specialized")

        # Load starter packs
        starter_packs_dir = runtime_dir / "starter-packs"
        if starter_packs_dir.exists():
            self._load_packs_from_directory(starter_packs_dir, "runtime-starter-packs")

        # Load example packs
        examples_dir = runtime_dir / "examples"
        if examples_dir.exists():
            self._load_packs_from_directory(examples_dir, "runtime-examples")

        # Load tool packs
        tools_dir = runtime_dir / "tools"
        if tools_dir.exists():
            self._load_packs_from_directory(tools_dir, "runtime-tools")

        logger.info(
            f"Loaded {len(self.packs)} runtime knowledge packs from {runtime_dir}"
        )

    def _load_packs_from_directory(self, directory: Path, source: str) -> None:
        """Load all YAML knowledge packs from a directory."""
        if not directory.exists():
            return

        for yaml_file in directory.glob("*.yaml"):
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

    def load_pack(self, pack_id: str) -> RuntimeKnowledgePack | None:
        """Load a specific knowledge pack by ID."""
        return self.packs.get(pack_id)

    def get_packs_by_tags(self, tags: list[str]) -> list[RuntimeKnowledgePack]:
        """Get knowledge packs that have any of the specified tags."""
        matching_packs = []
        for pack in self.packs.values():
            if any(pack.has_tag(tag) for tag in tags):
                matching_packs.append(pack)
        return matching_packs

    def get_packs_by_capabilities(
        self, capabilities: list[str]
    ) -> list[RuntimeKnowledgePack]:
        """Get knowledge packs that provide any of the specified capabilities."""
        matching_packs = []
        for pack in self.packs.values():
            if any(pack.has_capability(capability) for capability in capabilities):
                matching_packs.append(pack)
        return matching_packs

    def create_agent_knowledge_context(
        self,
        agent_type: str,
        knowledge_pack_ids: list[str] | None = None,
        knowledge_tags: list[str] | None = None,
        include_universal_base: bool = True,
    ) -> str:
        """Create knowledge context for an agent."""
        context_parts = []

        # Add universal base knowledge that ALL agents should have
        if include_universal_base:
            universal_packs = [
                "agent-operating-fundamentals",
                "tool-usage-guide",
                "basic-communication",
            ]

            for pack_id in universal_packs:
                pack = self.load_pack(pack_id)
                if pack:
                    context_parts.append(f"# Universal: {pack.name}")
                    context_parts.append(pack.to_prompt_content())
                else:
                    logger.warning(f"Universal knowledge pack '{pack_id}' not found")

            # Also include the original mind_swarm-basics for backward compatibility during transition
            basics_pack = self.load_pack("mind_swarm-basics")
            if basics_pack:
                context_parts.append("# Legacy Mind-Swarm Knowledge")
                context_parts.append(basics_pack.to_prompt_content())

        # Add specific packs by ID
        if knowledge_pack_ids:
            for pack_id in knowledge_pack_ids:
                pack = self.load_pack(pack_id)
                if pack:
                    context_parts.append(f"\n# Knowledge Pack: {pack.name}")
                    context_parts.append(pack.to_prompt_content())
                else:
                    logger.warning(f"Knowledge pack '{pack_id}' not found")

        # Add packs by tags
        if knowledge_tags:
            tagged_packs = self.get_packs_by_tags(knowledge_tags)
            for pack in tagged_packs:
                # Avoid duplicates
                if not knowledge_pack_ids or pack.id not in knowledge_pack_ids:
                    context_parts.append(f"\n# Knowledge Pack: {pack.name}")
                    context_parts.append(pack.to_prompt_content())

        # Add agent-type specific knowledge
        agent_specific_packs = self.get_packs_by_capabilities([agent_type, "agents"])
        for pack in agent_specific_packs:
            # Avoid duplicates
            pack_already_included = (
                knowledge_pack_ids and pack.id in knowledge_pack_ids
            ) or (knowledge_tags and any(pack.has_tag(tag) for tag in knowledge_tags))
            if not pack_already_included:
                context_parts.append(f"\n# Agent Type Knowledge: {pack.name}")
                context_parts.append(pack.to_prompt_content())

        return "\n".join(context_parts)

    def get_pack_count(self) -> int:
        """Get the total number of loaded packs."""
        return len(self.packs)

    def list_pack_ids(self) -> list[str]:
        """Get a list of all pack IDs."""
        return list(self.packs.keys())

    def get_knowledge_pack(self, pack_id: str) -> RuntimeKnowledgePack | None:
        """Get a specific knowledge pack by ID.

        Args:
            pack_id: The ID of the pack to retrieve

        Returns:
            The knowledge pack if found, None otherwise
        """
        return self.packs.get(pack_id)

    def list_packs_info(self) -> list[dict[str, Any]]:
        """Get basic info about all packs."""
        return [
            {
                "id": pack.id,
                "name": pack.name,
                "description": pack.description,
                "tags": pack.tags,
                "provides": pack.provides,
                "trust_level": pack.trust_level,
            }
            for pack in self.packs.values()
        ]

    def get_core_knowledge_packs(self) -> list[RuntimeKnowledgePack]:
        """Get all knowledge packs from the knowledge/core directory.

        These are essential packs that should be loaded for all agents.
        Similar to how tool_sets work with directories.

        Returns:
            List of core knowledge packs sorted by sort_order metadata (respects numeric prefixes)
        """
        core_packs = []

        # Simply return all packs that were loaded from the runtime-core source
        for pack in self.packs.values():
            if pack.source == "runtime-core":
                core_packs.append(pack)

        # Sort by sort_order metadata if available, fallback to ID
        # This handles numeric prefixes like "01-basics", "02-communication", etc.
        def sort_key(pack: Any) -> tuple[int, str]:
            sort_order = pack.metadata.get("sort_order", pack.id)
            # If sort_order starts with digits, extract them for numeric sorting
            import re

            match = re.match(r"^(\d+)", sort_order)
            if match:
                return (int(match.group(1)), sort_order)
            return (999, sort_order)  # Non-numeric files go last

        core_packs.sort(key=sort_key)

        return core_packs


# Global service instance
_knowledge_pack_service: KnowledgePackService | None = None


def get_knowledge_pack_service() -> KnowledgePackService:
    """Get the global knowledge pack service instance."""
    global _knowledge_pack_service
    if _knowledge_pack_service is None:
        _knowledge_pack_service = KnowledgePackService()
    return _knowledge_pack_service
