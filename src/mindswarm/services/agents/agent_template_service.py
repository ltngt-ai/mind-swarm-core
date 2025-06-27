"""
Agent Template service for MindSwarm API.
Provides CRUD operations for agent template management.
Note: This manages templates/blueprints, NOT live agents. Live agents are managed by AgentManager.
"""

import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from mindswarm.server.models.agent import Agent, AgentCreate, AgentUpdate, AgentTemplate


class AgentTemplateService:
    """Service for managing agent templates (blueprints for creating live agents)."""

    def __init__(self, data_dir: Path):
        """Initialize the agent template service."""
        self.data_dir = Path(data_dir).expanduser()
        self.templates_file = self.data_dir / "agent_templates.json"
        self.templates: Dict[str, Agent] = {}
        self._load_templates()

    def _load_templates(self) -> None:
        """Load agent templates from storage."""
        if self.templates_file.exists():
            try:
                with open(self.templates_file, "r") as f:
                    data = json.load(f)
                    self.templates = {
                        template_id: Agent.model_validate(template_data)
                        for template_id, template_data in data.items()
                    }
            except (json.JSONDecodeError, Exception):
                # Start with empty templates if file is corrupted
                self.templates = {}

    def _save_templates(self) -> None:
        """Save agent templates to storage."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with open(self.templates_file, "w") as f:
            template_data = {
                template_id: template.model_dump_json(indent=2)
                for template_id, template in self.templates.items()
            }
            f.write(json.dumps(template_data, indent=2))

    def list_templates(self) -> List[Agent]:
        """List all agent templates."""
        return list(self.templates.values())

    def create_template(self, template_data: AgentCreate) -> Agent:
        """Create a new agent template."""
        template = Agent.create_from_data(template_data)
        self.templates[template.id] = template
        self._save_templates()
        return template

    def get_template(self, template_id: str) -> Optional[Agent]:
        """Get an agent template by ID."""
        return self.templates.get(template_id)

    def update_template(
        self, template_id: str, template_data: AgentUpdate
    ) -> Optional[Agent]:
        """Update an existing agent template."""
        template = self.templates.get(template_id)
        if not template:
            return None

        updated_template = template.update(template_data)
        self.templates[template_id] = updated_template
        self._save_templates()
        return updated_template

    def delete_template(self, template_id: str) -> bool:
        """Delete an agent template."""
        if template_id in self.templates:
            del self.templates[template_id]
            self._save_templates()
            return True
        return False

    def get_agent_templates(self) -> List[AgentTemplate]:
        """Get available agent templates."""
        # For now, return some built-in templates
        return [
            AgentTemplate(
                id="research-agent",
                name="Research Agent",
                description="Agent specialized in research tasks and information gathering",
                config_schema={
                    "max_tokens": {"type": "integer", "default": 2000},
                    "temperature": {"type": "number", "default": 0.7},
                    "search_depth": {"type": "integer", "default": 3},
                },
            ),
            AgentTemplate(
                id="coding-agent",
                name="Coding Agent",
                description="Agent specialized in software development and code analysis",
                config_schema={
                    "max_tokens": {"type": "integer", "default": 4000},
                    "temperature": {"type": "number", "default": 0.3},
                    "languages": {
                        "type": "array",
                        "default": ["python", "javascript", "typescript"],
                    },
                },
            ),
            AgentTemplate(
                id="writing-agent",
                name="Writing Agent",
                description="Agent specialized in content creation and writing tasks",
                config_schema={
                    "max_tokens": {"type": "integer", "default": 3000},
                    "temperature": {"type": "number", "default": 0.8},
                    "style": {"type": "string", "default": "professional"},
                },
            ),
        ]
