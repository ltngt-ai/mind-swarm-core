"""Permission checking for Mind-Swarm authentication."""

from .models import SecurityLevel


class PermissionChecker:
    """Handles permission checking for tools and resources."""

    # Tool permissions by security level
    TOOL_PERMISSIONS: dict[SecurityLevel, list[str]] = {
        SecurityLevel.AGENT: [
            # Basic agent tools
            "get_file_content",
            "write_file",
            "list_directory",
            "search_files",
            "execute_code",
            "send_mail",
            "receive_mail",
            # Project-specific tools
            "create_task",
            "update_task",
            "query_project_data",
        ],
        SecurityLevel.PRIVILEGED_AGENT: [
            # All AGENT permissions plus:
            "cross_project_mail",
            "query_all_projects",
            "system_status",
            "agent_management",
        ],
        SecurityLevel.USER: [
            # All AGENT permissions plus:
            "create_project",
            "delete_project",
            "manage_agents",
            "view_logs",
            "export_data",
        ],
        SecurityLevel.ADMIN: [
            # All permissions
            "*",
        ],
    }

    # Resource access patterns
    RESOURCE_ACCESS: dict[str, SecurityLevel] = {
        "system_config": SecurityLevel.ADMIN,
        "user_management": SecurityLevel.ADMIN,
        "cross_project_data": SecurityLevel.PRIVILEGED_AGENT,
        "project_data": SecurityLevel.AGENT,
        "public_data": SecurityLevel.AGENT,
    }

    def __init__(self) -> None:
        """Initialize permission checker."""
        # Build cumulative permissions for each level
        self._cumulative_permissions = self._build_cumulative_permissions()

    def _build_cumulative_permissions(self) -> dict[SecurityLevel, set]:
        """Build cumulative permissions for each security level."""
        cumulative = {}

        # Start with AGENT level
        cumulative[SecurityLevel.AGENT] = set(
            self.TOOL_PERMISSIONS[SecurityLevel.AGENT]
        )

        # PRIVILEGED_AGENT gets AGENT + its own
        cumulative[SecurityLevel.PRIVILEGED_AGENT] = cumulative[
            SecurityLevel.AGENT
        ].copy()
        cumulative[SecurityLevel.PRIVILEGED_AGENT].update(
            self.TOOL_PERMISSIONS[SecurityLevel.PRIVILEGED_AGENT]
        )

        # USER gets PRIVILEGED_AGENT + its own
        cumulative[SecurityLevel.USER] = cumulative[
            SecurityLevel.PRIVILEGED_AGENT
        ].copy()
        cumulative[SecurityLevel.USER].update(self.TOOL_PERMISSIONS[SecurityLevel.USER])

        # ADMIN gets everything
        cumulative[SecurityLevel.ADMIN] = {"*"}

        return cumulative

    def has_tool_permission(
        self, security_level: SecurityLevel, tool_name: str
    ) -> bool:
        """Check if a security level has permission to use a tool.

        Args:
            security_level: Security level to check
            tool_name: Name of the tool

        Returns:
            True if permission granted, False otherwise
        """
        permissions = self._cumulative_permissions.get(security_level, set())

        # Admin has access to everything
        if "*" in permissions:
            return True

        return tool_name in permissions

    def has_resource_access(
        self, security_level: SecurityLevel, resource_type: str
    ) -> bool:
        """Check if a security level has access to a resource type.

        Args:
            security_level: Security level to check
            resource_type: Type of resource

        Returns:
            True if access granted, False otherwise
        """
        required_level = self.RESOURCE_ACCESS.get(resource_type, SecurityLevel.ADMIN)
        return security_level.can_access_level(required_level)

    def filter_tools_by_permission(
        self, security_level: SecurityLevel, tools: list[str]
    ) -> list[str]:
        """Filter a list of tools by what the security level can access.

        Args:
            security_level: Security level to check
            tools: List of tool names

        Returns:
            Filtered list of tools the user can access
        """
        return [
            tool for tool in tools if self.has_tool_permission(security_level, tool)
        ]

    def check_project_access(
        self,
        security_level: SecurityLevel,
        user_project: str | None,
        target_project: str | None,
    ) -> bool:
        """Check if a user can access a specific project.

        Args:
            security_level: User's security level
            user_project: User's assigned project (if any)
            target_project: Project being accessed

        Returns:
            True if access allowed, False otherwise
        """
        # Admin can access any project
        if security_level == SecurityLevel.ADMIN:
            return True

        # User level can access any of their projects
        if security_level == SecurityLevel.USER:
            return True

        # Privileged agents can access any project
        if security_level == SecurityLevel.PRIVILEGED_AGENT:
            return True

        # Regular agents can only access their assigned project
        if security_level == SecurityLevel.AGENT:
            return user_project == target_project

        # This should never be reached given current SecurityLevel enum
        raise ValueError(f"Unknown security level: {security_level}")

    def get_permission_context(self, security_level: SecurityLevel) -> dict:
        """Get full permission context for a security level.

        Args:
            security_level: Security level to check

        Returns:
            Dictionary with permission details
        """
        return {
            "security_level": security_level.name,
            "security_value": security_level.value,
            "allowed_tools": list(
                self._cumulative_permissions.get(security_level, set())
            ),
            "resource_access": {
                resource: self.has_resource_access(security_level, resource)
                for resource in self.RESOURCE_ACCESS
            },
            "cross_project_access": security_level >= SecurityLevel.PRIVILEGED_AGENT,
        }
