"""
Tag-based Dynamic Prompt Provider for Mind-Swarm

This module provides focused data gathering for different agent roles
based on tags rather than hard-coded agent types, making it extensible
without core code changes.
"""

from datetime import datetime
from typing import Any

import yaml

from mind_swarm.communication.mailbox import get_mailbox
from mind_swarm.core.logging import get_logger
from mind_swarm.services.project_service import ProjectService
from mind_swarm.services.service_registry import get_service_registry

logger = get_logger(__name__)


class TagBasedDynamicPromptProvider:
    """Provides data for dynamic prompts based on agent tags."""

    def __init__(self) -> None:
        """Initialize the provider and load tag mappings."""
        self.tag_mapping = self._load_tag_mapping()

    def _load_tag_mapping(self) -> dict[str, Any]:
        """Load the tag mapping configuration."""
        try:
            import os

            runtime_path = os.environ.get(
                "MIND_SWARM_RUNTIME_PATH", "/home/deano/projects/mind-swarm-runtime"
            )
            mapping_path = f"{runtime_path}/templates/dynamic/tag_mapping.yaml"

            with open(mapping_path) as f:
                loaded = yaml.safe_load(f)
                return loaded if isinstance(loaded, dict) else {}
        except Exception as e:
            logger.warning(f"Failed to load tag mapping: {e}")
            return {"default_template": "base.j2", "tag_mappings": []}

    def get_template_for_tags(self, tags: list[str]) -> str:
        """
        Get the appropriate template name based on agent tags.

        Args:
            tags: List of tags from the agent type definition

        Returns:
            Template filename to use
        """
        # Check tags in priority order
        for mapping in self.tag_mapping.get("tag_mappings", []):
            if mapping.get("tag") in tags:
                template = mapping.get("template", "base.j2")
                return str(template)

        # No matching tag found, use default
        default = self.tag_mapping.get("default_template", "base.j2")
        return str(default)

    async def get_base_data(self, agent_id: str, agent_email: str) -> dict[str, Any]:
        """Get base data that all agents need."""
        data: dict[str, Any] = {
            "timestamp": datetime.now().isoformat(),
            "unread_count": 0,
            "context_usage": None,
        }

        # Get unread count
        try:
            if agent_email:
                mailbox = get_mailbox()
                data["unread_count"] = mailbox.get_unread_count(agent_email)
        except Exception as e:
            logger.debug(f"Failed to get unread count: {e}")

        return data

    async def gather_dynamic_data(
        self,
        agent_id: str,
        agent_type: str,
        agent_tags: list[str],
        agent_email: str | None,
        project_id: str | None,
        context_metadata: dict[str, Any],
        context_usage: dict[str, Any] | None = None,
    ) -> tuple[str, dict[str, Any]]:
        """
        Gather all dynamic data for an agent based on its tags.

        Args:
            agent_id: The agent's ID
            agent_type: The agent's type (for backwards compatibility)
            agent_tags: List of tags from agent type definition
            agent_email: The agent's email address
            project_id: Current project ID if any
            context_metadata: Metadata from agent context
            context_usage: Token usage information

        Returns:
            Tuple of (template_name, context_data)
        """
        # Get the appropriate template based on tags
        template_name = f"dynamic/{self.get_template_for_tags(agent_tags)}"

        # Start with base data
        context = await self.get_base_data(agent_id, agent_email or "")
        context.update(
            {
                "agent_id": agent_id,
                "agent_type": agent_type,
                "agent_tags": agent_tags,
                "agent_email": agent_email,
                "project_id": project_id,
            }
        )

        if context_usage:
            context["context_usage"] = context_usage

        # Add data based on tags (multiple tags can add different data)
        if "council" in agent_tags or "project_governance" in agent_tags:
            context.update(await self._get_council_data(project_id))

        if "team_member" in agent_tags or "task_worker" in agent_tags:
            task_id = context_metadata.get("task_id")
            context.update(await self._get_team_data(task_id, project_id, agent_id))

        if "user_facing" in agent_tags or "ui" in agent_tags:
            context.update(await self._get_ui_data(context_metadata))

        if "project_management" in agent_tags:
            context.update(
                await self._get_project_manager_data(project_id, context_metadata)
            )

        if "security" in agent_tags:
            context.update(await self._get_security_data(agent_id))

        if "knowledge_management" in agent_tags or "librarian" in agent_tags:
            context.update(await self._get_knowledge_data(agent_id))

        return template_name, context

    def _extract_role_from_email(self, email: str) -> str:
        """
        Extract role from council member email format.

        Args:
            email: Email in format like "project_speaker_123@project.server.mind-swarm.ai"

        Returns:
            Role name like "Speaker" or "Unknown" if parsing fails
        """
        try:
            if "@" not in email:
                return "Unknown"

            agent_part = email.split("@")[0]

            # Handle format like "project_speaker_123" or "project_speaker"
            if "_" in agent_part:
                parts = agent_part.split("_")
                # Find the role part (skip "project" prefix and numeric suffix)
                for part in parts:
                    if part != "project" and not part.isdigit():
                        return part.replace("project_", "").title()
            else:
                # Handle simple format without underscores
                return agent_part.replace("project_", "").title()

            return "Unknown"
        except Exception:
            return "Unknown"

    async def _get_council_data(self, project_id: str | None) -> dict[str, Any]:
        """Get data specific to council members."""
        data: dict[str, Any] = {
            "project_goals": [],
            "council_members": [],
            "council_member_emails": [],
            "pending_decisions": [],
        }

        if not project_id:
            return data

        try:
            registry = get_service_registry()
            project_service = registry.get(ProjectService)
            council_emails = []

            if project_service:
                project = project_service.get_project(project_id)
                if project:
                    # Get project owner email
                    if project.owner_email:
                        data["project_owner_email"] = project.owner_email

                    # Get council emails from settings (preferred method)
                    if project.settings:
                        council_emails = project.settings.get("council_emails", [])

            # Fallback to mailbox registry if no council emails in settings
            if not council_emails:
                logger.debug(
                    "No council emails in project settings, falling back to mailbox registry"
                )
                mailbox = get_mailbox()
                registry_mb = mailbox.get_registry()

                council_roles = [
                    "project_minister",
                    "project_speaker",
                    "project_scribe",
                    "project_foreman",
                    "project_librarian",
                ]

                for email in registry_mb.list_project_mailboxes(project_id):
                    info = registry_mb.get_mailbox_info(email)
                    if (
                        info
                        and hasattr(info, "metadata")
                        and info.metadata
                        and info.metadata.get("agent_type") in council_roles
                    ):
                        council_emails.append(email)

            # Populate council data
            data["council_member_emails"] = council_emails
            for email in council_emails:
                role = self._extract_role_from_email(email)
                data["council_members"].append(
                    {
                        "role": role,
                        "email": email,
                    }
                )

            # TODO: Get project goals from project service
            # TODO: Get pending decisions from consensus service

        except Exception as e:
            logger.debug(f"Failed to get council data: {e}")

        return data

    async def _get_team_data(
        self, task_id: str | None, project_id: str | None, agent_id: str
    ) -> dict[str, Any]:
        """Get data specific to team members."""
        data: dict[str, Any] = {
            "task_info": None,
            "task_manager_email": None,
            "project_manager_email": None,
            "team_members": [],
        }

        try:
            # Set project manager email if in a project
            if project_id:
                data[
                    "project_manager_email"
                ] = f"project_manager@{project_id}.local.mind_swarm.ai"

            # TODO: Get task info from task service
            # TODO: Get team members from task service

        except Exception as e:
            logger.debug(f"Failed to get team data: {e}")

        return data

    async def _get_ui_data(self, context_metadata: dict[str, Any]) -> dict[str, Any]:
        """Get data specific to UI agents."""
        data: dict[str, Any] = {
            "user_email": None,
            "session_duration": None,
            "user_preferences": {},
        }

        try:
            # Get user email from context metadata
            data["user_email"] = context_metadata.get("user_email")

            # Calculate session duration if session start time is available
            session_start = context_metadata.get("session_start")
            if session_start:
                start_time = datetime.fromisoformat(session_start)
                duration = (datetime.now() - start_time).total_seconds() / 60
                data["session_duration"] = int(duration)

            # TODO: Get user preferences from user service

        except Exception as e:
            logger.debug(f"Failed to get UI data: {e}")

        return data

    async def _get_project_manager_data(
        self, project_id: str | None, context_metadata: dict[str, Any]
    ) -> dict[str, Any]:
        """Get data specific to project managers."""
        data: dict[str, Any] = {
            "user_email": context_metadata.get("user_email"),
            "project_stats": {
                "total_agents": 0,
                "active_agents": 0,
                "tasks_completed": 0,
                "tasks_in_progress": 0,
            },
            "active_teams": [],
            "blocked_items": [],
        }

        if not project_id:
            return data

        try:
            # Count agents in project
            mailbox = get_mailbox()
            registry = mailbox.get_registry()
            project_emails = registry.list_project_mailboxes(project_id)
            data["project_stats"]["total_agents"] = len(project_emails)

            # TODO: Get active agent count from agent service
            # TODO: Get task statistics from task service
            # TODO: Get active teams from task service
            # TODO: Get blocked items from issue tracker

        except Exception as e:
            logger.debug(f"Failed to get project manager data: {e}")

        return data

    async def _get_security_data(self, agent_id: str) -> dict[str, Any]:
        """Get data specific to security agents."""
        data: dict[str, Any] = {
            "security_alerts": [],
            "monitored_agents": [],
            "recent_violations": [],
        }

        try:
            # TODO: Get security alerts from security service
            # TODO: Get monitored agents from security service
            # TODO: Get recent violations from audit log
            pass
        except Exception as e:
            logger.debug(f"Failed to get security data: {e}")

        return data

    async def _get_knowledge_data(self, agent_id: str) -> dict[str, Any]:
        """Get data specific to knowledge/library agents."""
        data: dict[str, Any] = {
            "recent_queries": [],
            "popular_topics": [],
            "knowledge_gaps": [],
        }

        try:
            # TODO: Get recent queries from knowledge service
            # TODO: Get popular topics from analytics
            # TODO: Get knowledge gaps from feedback system
            pass
        except Exception as e:
            logger.debug(f"Failed to get knowledge data: {e}")

        return data
