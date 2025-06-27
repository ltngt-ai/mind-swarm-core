"""
Knowledge Pack Service for MindSwarm.

Manages structured knowledge content that can be injected into AI agent prompts.
"""

import yaml
from pathlib import Path
from typing import Dict, List, Optional, Set
from mindswarm.core.logging import get_logger
from mindswarm.schemas.knowledge_pack import KnowledgePack, IndexPack, KnowledgePackSource

logger = get_logger(__name__)


class KnowledgePackService:
    """Service for managing knowledge packs."""
    
    def __init__(self):
        """Initialize the knowledge pack service."""
        self.packs: Dict[str, KnowledgePack] = {}
        self.index_packs: Dict[str, IndexPack] = {}
        self.project_paths: Set[Path] = set()
        self._load_system_packs()
    
    def _load_system_packs(self):
        """Load system knowledge packs."""
        # For now, create some basic system packs
        basic_pack = KnowledgePack(
            id="mindswarm_basics",
            title="MindSwarm Basics",
            summary="Basic knowledge about MindSwarm agent-first architecture",
            source=KnowledgePackSource.SYSTEM,
            tags=["system", "basics", "agent-first"],
            categories=["system", "documentation"],
            sections=[
                {
                    "title": "Agent-First Architecture",
                    "content": "MindSwarm follows an agent-first architecture where everything is driven by intelligent AI agents with their own loops and context. Agents sleep when idle and wake only when mail arrives."
                },
                {
                    "title": "Mail Communication", 
                    "content": "All agent communication happens via RFC2822-style mail protocol. Agents have mailboxes and send/receive mail explicitly."
                }
            ],
            quick_rules=[
                {
                    "name": "ONE Agent Pattern",
                    "content": "Agents start IDLE, wake ONLY on mail, process, return to IDLE. No exceptions."
                },
                {
                    "name": "Mail-Only Communication",
                    "content": "All communication uses mail protocol. No direct function calls between agents."
                }
            ]
        )
        
        ui_pack = KnowledgePack(
            id="ui_agent_knowledge",
            title="UI Agent Knowledge",
            summary="Knowledge specific to UI agents handling user interactions",
            source=KnowledgePackSource.SYSTEM,
            tags=["ui", "user-interaction", "websocket"],
            categories=["ui", "agents"],
            sections=[
                {
                    "title": "UI Agent Role",
                    "content": "UI agents serve as bridges between WebSocket connections and the mail system. They handle user requests and coordinate with other agents."
                },
                {
                    "title": "WebSocket Communication",
                    "content": "UI agents receive mail from the WebSocket layer and can send responses back through the same channel."
                }
            ],
            quick_rules=[
                {
                    "name": "User Request Handling",
                    "content": "Process user requests through mail and coordinate with appropriate agents"
                },
                {
                    "name": "Response Formatting",
                    "content": "Format responses appropriately for the UI layer"
                }
            ]
        )
        
        self.packs[basic_pack.id] = basic_pack
        self.packs[ui_pack.id] = ui_pack
        
        logger.info(f"Loaded {len(self.packs)} system knowledge packs")
    
    def load_pack(self, pack_id: str) -> Optional[KnowledgePack]:
        """Load a specific knowledge pack by ID."""
        return self.packs.get(pack_id)
    
    def get_packs_by_tags(self, tags: List[str]) -> List[KnowledgePack]:
        """Get knowledge packs that have any of the specified tags."""
        matching_packs = []
        for pack in self.packs.values():
            if any(pack.has_tag(tag) for tag in tags):
                matching_packs.append(pack)
        return matching_packs
    
    def get_packs_by_categories(self, categories: List[str]) -> List[KnowledgePack]:
        """Get knowledge packs that belong to any of the specified categories."""
        matching_packs = []
        for pack in self.packs.values():
            if any(pack.has_category(category) for category in categories):
                matching_packs.append(pack)
        return matching_packs
    
    def get_index_pack_for_agent(self, agent_type: str) -> Optional[IndexPack]:
        """Get the index pack for a specific agent type."""
        if agent_type in self.index_packs:
            return self.index_packs[agent_type]
        
        # Create a default index pack for this agent type
        available_knowledge = list(self.packs.keys())
        index_pack = IndexPack(
            id=f"{agent_type}_index",
            agent_type=agent_type,
            available_knowledge=available_knowledge,
            tags=["index", agent_type],
            sections=[
                {
                    "title": "Available Knowledge",
                    "content": f"Available knowledge packs: {', '.join(available_knowledge)}"
                }
            ]
        )
        
        self.index_packs[agent_type] = index_pack
        logger.info(f"Created index pack for agent type: {agent_type}")
        return index_pack
    
    def add_project_path(self, path: Path):
        """Add a project path for discovering project-specific knowledge packs."""
        self.project_paths.add(path)
        self._load_project_packs(path)
    
    def _load_project_packs(self, project_path: Path):
        """Load knowledge packs from a project directory."""
        knowledge_dir = project_path / ".mindswarm" / "knowledge"
        if not knowledge_dir.exists():
            return
        
        for pack_file in knowledge_dir.glob("*.yaml"):
            try:
                with open(pack_file, 'r') as f:
                    pack_data = yaml.safe_load(f)
                
                pack = KnowledgePack.from_yaml_dict(pack_data)
                pack.source = KnowledgePackSource.PROJECT
                self.packs[pack.id] = pack
                
                logger.info(f"Loaded project knowledge pack: {pack.id}")
            except Exception as e:
                logger.warning(f"Failed to load knowledge pack from {pack_file}: {e}")
    
    def create_agent_knowledge_context(self, 
                                     agent_type: str,
                                     knowledge_pack_ids: Optional[List[str]] = None,
                                     knowledge_tags: Optional[List[str]] = None,
                                     skip_index_pack: bool = False) -> str:
        """Create knowledge context for an agent."""
        context_parts = []
        
        # Add index pack unless skipped
        if not skip_index_pack:
            index_pack = self.get_index_pack_for_agent(agent_type)
            if index_pack:
                context_parts.append("# Available Knowledge")
                context_parts.append(index_pack.to_prompt_content())
        
        # Add specific packs by ID
        if knowledge_pack_ids:
            for pack_id in knowledge_pack_ids:
                pack = self.load_pack(pack_id)
                if pack:
                    context_parts.append(f"\n# Knowledge Pack: {pack.title}")
                    context_parts.append(pack.to_prompt_content())
        
        # Add packs by tags
        if knowledge_tags:
            tagged_packs = self.get_packs_by_tags(knowledge_tags)
            for pack in tagged_packs:
                context_parts.append(f"\n# Knowledge Pack: {pack.title}")
                context_parts.append(pack.to_prompt_content())
        
        return "\n".join(context_parts)
    
    def get_pack_count(self) -> int:
        """Get the total number of loaded packs."""
        return len(self.packs)
    
    def list_pack_ids(self) -> List[str]:
        """Get a list of all pack IDs."""
        return list(self.packs.keys())


# Global service instance
_knowledge_pack_service = None


def get_knowledge_pack_service() -> KnowledgePackService:
    """Get the global knowledge pack service instance."""
    global _knowledge_pack_service
    if _knowledge_pack_service is None:
        _knowledge_pack_service = KnowledgePackService()
    return _knowledge_pack_service