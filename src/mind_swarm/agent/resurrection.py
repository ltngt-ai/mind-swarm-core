"""
Agent Resurrection Service

Handles recreating agents from persisted state when projects are accessed.
This enables agents to survive server restarts and project rejoining.
"""

import logging
from datetime import datetime, timezone
from typing import Any

from mind_swarm.communication.mail_result import MailSuccess
from mind_swarm.communication.mailbox import (
    Mail,
    MessagePriority,
    make_email_address,
)
from mind_swarm.services.agents.agent_manager import get_agent_manager
from mind_swarm.services.project_service import ProjectService

logger = logging.getLogger(__name__)


class AgentResurrectionService:
    """Service for resurrecting agents from persisted state."""

    def __init__(self) -> None:
        self.agent_manager = get_agent_manager()

    async def resurrect_project_agents(self, project_id: str) -> dict[str, Any]:
        """
        Resurrect all agents for a project based on persisted state.

        Args:
            project_id: The project ID to resurrect agents for

        Returns:
            Dict with resurrection results
        """
        results: dict[str, Any] = {
            "project_id": project_id,
            "resurrected": [],
            "already_active": [],
            "failed": [],
            "total": 0,
        }

        try:
            # Get project service
            from mind_swarm.services.service_registry import get_service_registry

            project_service = get_service_registry().get(ProjectService)

            if not project_service:
                logger.error("ProjectService not available")
                return results

            # Get project
            project = project_service.get_project(project_id)
            if not project:
                logger.error(f"Project {project_id} not found")
                return results

            # Get all agents from project registry
            agents_registry = project.agents

            # Check each agent category
            for category in ["project_manager", "task_managers", "team_members"]:
                agents_in_category = agents_registry.get(category, {})

                for agent_id, agent_data in agents_in_category.items():
                    total = results.get("total", 0)
                    if isinstance(total, int):
                        results["total"] = total + 1

                    # Check if agent already exists in sessions
                    if (
                        self.agent_manager is not None
                        and project_id in self.agent_manager.sessions
                        and agent_id in self.agent_manager.sessions[project_id]
                    ):
                        already_active = results.get("already_active", [])
                        if isinstance(already_active, list):
                            already_active.append(agent_id)
                        logger.info(
                            f"Agent {agent_id} already active in project {project_id}"
                        )
                        continue

                    # Resurrect the agent
                    try:
                        await self._resurrect_single_agent(
                            project_id=project_id,
                            agent_id=agent_id,
                            agent_data=agent_data,
                            project_path=project.path,
                        )
                        resurrected = results.get("resurrected", [])
                        if isinstance(resurrected, list):
                            resurrected.append(agent_id)
                        logger.info(
                            f"Resurrected agent {agent_id} in project {project_id}"
                        )

                    except Exception as e:
                        logger.error(f"Failed to resurrect agent {agent_id}: {e}")
                        failed = results.get("failed", [])
                        if isinstance(failed, list):
                            failed.append({"agent_id": agent_id, "error": str(e)})

        except Exception as e:
            logger.error(
                f"Error during agent resurrection for project {project_id}: {e}"
            )
            results["error"] = str(e)

        return results

    async def _resurrect_single_agent(
        self,
        project_id: str,
        agent_id: str,
        agent_data: dict[str, Any],
        project_path: str,
    ) -> None:
        """
        Resurrect a single agent.

        Args:
            project_id: Project ID
            agent_id: Agent ID to resurrect
            agent_data: Persisted agent data
            project_path: Path to the project
        """
        agent_type = agent_data.get("agent_type")

        # Determine who should send the resurrection mail based on hierarchy
        # PM gets it from ROOT, TM from PM, team members from their TM
        if agent_type == "project_manager":
            from_address = (
                "ROOT@00000000-0000-0000-0000-000000000000.local.mind_swarm.ai"
            )
            sender_role = "ROOT (System Agent)"
        elif agent_type == "task_manager":
            from_address = make_email_address("project_manager", project_id)
            sender_role = "Project Manager"
        else:
            # Team members - need to find their task manager
            # For now, use PM as fallback (should be improved to find actual TM)
            from_address = make_email_address("project_manager", project_id)
            sender_role = "Project Manager"

        # Create resurrection mail with proper hierarchy
        resurrection_mail = Mail(
            from_address=from_address,
            to_address=make_email_address(agent_id, project_id),
            subject="System Restart - Resume Operations",
            body=f"""The system has been restarted. You are being brought back online.

Your previous state:
- Agent Type: {agent_type}
- Created: {agent_data.get('created_at', 'Unknown')}
- Last Active: {agent_data.get('last_active', 'Unknown')}
- Previous State: {agent_data.get('state', 'Unknown')}

Please resume your operations.""",
            priority=MessagePriority.NORMAL,
        )

Please check your mail for any pending tasks and continue where you left off.

This resurrection notice is from: {sender_role}
""",
            priority=MessagePriority.HIGH,
            metadata={
                "resurrection": True,
                "previous_state": agent_data,
                "resurrected_at": datetime.now(timezone.utc).isoformat(),
                "resurrection_sender": sender_role,
            },
        )

        # Prepare template_vars with any persisted context metadata
        template_vars: dict[str, str] = {
            "project_path": project_path,
            "resurrection_context": str(agent_data),
        }

        # Restore context metadata from persisted data
        # Skip known non-context fields
        known_fields = {
            "agent_id",
            "agent_type",
            "created_at",
            "last_active",
            "state",
            "template_id",
            "instance_id",
            "is_complete",
            "completion_reason",
            "error_count",
            "assigned_tasks",
        }

        for key, value in agent_data.items():
            if key not in known_fields and key not in template_vars:
                # Convert value to string for template_vars
                template_vars[key] = str(value)
                logger.debug(
                    f"Restoring context metadata for {agent_id}: {key}={value}"
                )

        # Create the agent with the same ID
        if self.agent_manager is None:
            raise Exception("Agent manager not available")

        session = await self.agent_manager.create_agent(
            project_id=project_id,
            agent_type=agent_type,
            agent_id=agent_id,  # Use the exact same ID
            instance_id=agent_data.get("instance_id", agent_id),
            template_vars=template_vars,
        )

        if not session:
            raise Exception("Failed to create agent session")

        # Send resurrection mail after agent creation
        from mind_swarm.communication.mailbox import get_mailbox
        mailbox = get_mailbox()
        result = mailbox.send_mail(resurrection_mail)
        if isinstance(result, MailError):
            logger.warning(f"Failed to send resurrection mail to {agent_id}: {result.message}")
        else:
            logger.info(f"Sent resurrection mail to {agent_id}")

        # If this is a task manager with assigned tasks, restore the assignments
        if agent_type == "task_manager" and "assigned_tasks" in agent_data:
            await self._restore_task_manager_assignments(
                agent_id=agent_id,
                project_id=project_id,
                task_ids=agent_data["assigned_tasks"],
            )

        # If this is a team member, they'll rejoin teams when they check mail

    async def check_and_resurrect_project_manager(self, project_id: str) -> bool:
        """
        Check if a project has a project manager and resurrect if needed.

        This is a convenience method specifically for ensuring PM exists.

        Args:
            project_id: Project ID to check

        Returns:
            True if PM exists or was successfully resurrected
        """
        # Check if PM already exists
        pm_id = "project_manager"
        if (
            self.agent_manager is not None
            and project_id in self.agent_manager.sessions
            and pm_id in self.agent_manager.sessions[project_id]
        ):
            return True

        # Try to resurrect just the PM
        results = await self.resurrect_project_agents(project_id)

        # Check if PM was resurrected
        return pm_id in results.get("resurrected", []) or pm_id in results.get(
            "already_active", []
        )

    async def _restore_task_manager_assignments(
        self, agent_id: str, project_id: str, task_ids: list[str]
    ) -> None:
        """
        Restore task assignments for a resurrected task manager.

        Args:
            agent_id: Task manager's agent ID
            project_id: Project ID
            task_ids: List of task IDs to restore
        """
        from mind_swarm.communication.mailbox import (
            Mail,
            MessagePriority,
            get_mailbox,
            make_email_address,
        )

        if not task_ids:
            return

        mailbox = get_mailbox()
        tm_email = make_email_address(agent_id, project_id)

        # Send a mail to the TM about their restored tasks
        task_list = "\n".join([f"- Task ID: {tid}" for tid in task_ids])

        restoration_mail = Mail(
            from_address="system@system.local.mind_swarm.ai",
            to_address=tm_email,
            subject="Restored Task Assignments",
            body=f"""Your task assignments have been restored after resurrection.

You were previously managing these tasks:
{task_list}

Please check the status of each task and continue coordination where you left off.
The task files are in .mindswarm/tasks/ directory.
""",
            priority=MessagePriority.HIGH,
            metadata={
                "restored_tasks": task_ids,
                "restoration_type": "task_manager_assignments",
            },
        )

        result = mailbox.send_mail(restoration_mail)
        if isinstance(result, MailSuccess):
            logger.info(
                f"Sent task restoration mail to {agent_id} for {len(task_ids)} tasks"
            )
        else:
            logger.error(
                f"Failed to send task restoration mail to {agent_id}: {result.message}"
            )


# Singleton instance
_resurrection_service: AgentResurrectionService | None = None


def get_resurrection_service() -> AgentResurrectionService:
    """Get or create the resurrection service singleton."""
    global _resurrection_service
    if _resurrection_service is None:
        _resurrection_service = AgentResurrectionService()
    return _resurrection_service
