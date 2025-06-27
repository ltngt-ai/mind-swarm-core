"""
Unified Template Engine for MindSwarm

Provides a single, consistent templating system using Jinja2 for all
prompt generation needs including static prompts, dynamic prompts, and
inline template rendering.
"""

import os
from pathlib import Path
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
import jinja2
from jinja2 import Environment, FileSystemLoader, TemplateNotFound, Template
import logging
from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class UnifiedTemplateEngine:
    """Central template engine for all MindSwarm templating needs."""
    
    def __init__(self, template_dirs: Union[List[Path], Path]):
        """Initialize the template engine.
        
        Args:
            template_dirs: Directory or list of directories containing templates
        """
        if isinstance(template_dirs, Path):
            template_dirs = [template_dirs]
        
        # Convert to strings for Jinja2
        template_paths = [str(d) for d in template_dirs]
        
        # Create Jinja2 environment
        self.env = Environment(
            loader=FileSystemLoader(template_paths),
            autoescape=False,  # We're not generating HTML
            trim_blocks=True,
            lstrip_blocks=True,
            cache_size=1000,
            enable_async=False  # Disable async rendering to prevent asyncio.run() errors
        )
        
        # Register custom filters and functions
        self._register_filters()
        self._register_functions()
        self._register_tests()
        
        logger.info(f"Initialized template engine with paths: {template_paths}")
    
    def _register_filters(self):
        """Register custom Jinja2 filters."""
        
        def number_format(value: int) -> str:
            """Format number with thousands separator."""
            return f"{value:,}"
        
        def currency(value: float, symbol: str = "$") -> str:
            """Format as currency."""
            return f"{symbol}{value:.2f}"
        
        def email_to_name(email: str) -> str:
            """Extract agent name from email."""
            if '@' in email:
                return email.split('@')[0]
            return email
        
        def truncate_middle(text: str, length: int = 50) -> str:
            """Truncate text in the middle."""
            if len(text) <= length:
                return text
            # Calculate halves accounting for the ellipsis
            left_half = (length - 3) // 2
            right_half = length - 3 - left_half
            return f"{text[:left_half]}...{text[-right_half:]}"
        
        def format_timestamp(dt: Union[str, datetime], fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
            """Format datetime or ISO string."""
            if isinstance(dt, str):
                dt = datetime.fromisoformat(dt.replace('Z', '+00:00'))
            return dt.strftime(fmt)
        
        def pluralize(count: int, singular: str, plural: Optional[str] = None) -> str:
            """Pluralize word based on count."""
            if count == 1:
                return singular
            return plural or f"{singular}s"
        
        # Register all filters
        self.env.filters['number_format'] = number_format
        self.env.filters['currency'] = currency
        self.env.filters['email_to_name'] = email_to_name
        self.env.filters['truncate_middle'] = truncate_middle
        self.env.filters['format_timestamp'] = format_timestamp
        self.env.filters['pluralize'] = pluralize
        
        logger.debug("Registered custom filters")
    
    def _register_functions(self):
        """Register custom Jinja2 functions."""
        
        def now() -> datetime:
            """Get current datetime."""
            return datetime.now()
        
        def env_var(name: str, default: str = "") -> str:
            """Get environment variable."""
            return os.environ.get(name, default)
        
        # Register all functions
        self.env.globals['now'] = now
        self.env.globals['env_var'] = env_var
        
        logger.debug("Registered custom functions")
    
    def _register_tests(self):
        """Register custom Jinja2 tests."""
        
        def external_email(email: str) -> bool:
            """Test if email is external (user) address."""
            return '@external.' in email
        
        def agent_email(email: str) -> bool:
            """Test if email is agent address."""
            return '@external.' not in email and '@' in email
        
        # Register all tests
        self.env.tests['external_email'] = external_email
        self.env.tests['agent_email'] = agent_email
        
        logger.debug("Registered custom tests")
    
    def render_static_prompt(self, template_name: str, context: Dict[str, Any]) -> str:
        """Render a static agent prompt.
        
        Args:
            template_name: Name of the template file (e.g., 'static/agents/project_manager.j2')
            context: Template context variables
            
        Returns:
            Rendered prompt string
            
        Raises:
            TemplateNotFound: If template doesn't exist
        """
        try:
            template = self.env.get_template(template_name)
            return template.render(**context)
        except TemplateNotFound:
            logger.error(f"Template not found: {template_name}")
            raise
        except Exception as e:
            logger.error(f"Error rendering static prompt {template_name}: {e}")
            raise
    
    def render_dynamic_prompt(self, agent_type: str, context: Dict[str, Any]) -> str:
        """Render a dynamic prompt for an agent.
        
        Args:
            agent_type: Type of agent (used to find template)
            context: Template context variables
            
        Returns:
            Rendered dynamic prompt string
        """
        # Try agent-specific template first, fall back to default
        template_names = [
            f"dynamic/{agent_type}.j2",
            "dynamic/default.j2"
        ]
        
        for name in template_names:
            try:
                template = self.env.get_template(name)
                return template.render(**context)
            except TemplateNotFound:
                continue
        
        # If no template found, return a simple status
        logger.warning(f"No dynamic template found for agent type: {agent_type}")
        return self._render_fallback_dynamic(context)
    
    def render_template(self, template_str: str, context: Dict[str, Any]) -> str:
        """Render an inline template string.
        
        Args:
            template_str: Template string to render
            context: Template context variables
            
        Returns:
            Rendered string
        """
        try:
            template = self.env.from_string(template_str)
            return template.render(**context)
        except Exception as e:
            logger.error(f"Error rendering inline template: {e}")
            raise
    
    async def render_static_prompt_async(self, template_name: str, context: Dict[str, Any]) -> str:
        """Async version of render_static_prompt."""
        try:
            template = self.env.get_template(template_name)
            return await template.render_async(**context)
        except Exception as e:
            logger.error(f"Error rendering static prompt async {template_name}: {e}")
            raise
    
    def _render_fallback_dynamic(self, context: Dict[str, Any]) -> str:
        """Render a fallback dynamic prompt when no template is found."""
        lines = ["=== CURRENT STATUS ==="]
        
        if "timestamp" in context:
            lines.append(f"Time: {context['timestamp']}")
        
        if "unread_count" in context:
            count = context["unread_count"]
            lines.append(f"Unread Messages: {count}")
        
        lines.append("===================")
        return "\n".join(lines)
    
    def list_templates(self, pattern: Optional[str] = None) -> List[str]:
        """List available templates.
        
        Args:
            pattern: Optional glob pattern to filter templates
            
        Returns:
            List of template paths
        """
        templates = []
        for loader in self.env.loader.loaders if hasattr(self.env.loader, 'loaders') else [self.env.loader]:
            if hasattr(loader, 'list_templates'):
                templates.extend(loader.list_templates())
        
        if pattern:
            import fnmatch
            templates = [t for t in templates if fnmatch.fnmatch(t, pattern)]
        
        return sorted(templates)
    
    def validate_template(self, template_name: str) -> bool:
        """Check if a template exists and is valid.
        
        Args:
            template_name: Name of the template to check
            
        Returns:
            True if template exists and is valid
        """
        try:
            self.env.get_template(template_name)
            return True
        except TemplateNotFound:
            return False
        except Exception as e:
            logger.error(f"Template validation error for {template_name}: {e}")
            return False


class PromptContext:
    """Unified context object for all prompt rendering."""
    
    def __init__(self, agent_id: str, project_id: str, agent_type: Optional[str] = None):
        """Initialize prompt context.
        
        Args:
            agent_id: Agent identifier
            project_id: Project identifier
            agent_type: Optional agent type
        """
        self.agent_id = agent_id
        self.project_id = project_id
        self.agent_type = agent_type
        
        # Static context - set once at creation
        self.static_context = {
            "agent_id": agent_id,
            "project_id": project_id,
            "agent_type": agent_type
        }
        
        # Dynamic context - updates during runtime
        self.dynamic_context = {}
        
        # Add email if we have the info
        if agent_id and project_id:
            from mindswarm.core.communication.mailbox import make_email_address
            self.static_context["agent_email"] = make_email_address(agent_id, project_id)
    
    def update_static(self, **kwargs):
        """Update static context values."""
        self.static_context.update(kwargs)
    
    def update_dynamic(self, **kwargs):
        """Update dynamic context values."""
        self.dynamic_context.update(kwargs)
    
    def get_full_context(self) -> Dict[str, Any]:
        """Get merged static and dynamic context."""
        # Dynamic values override static ones
        return {**self.static_context, **self.dynamic_context}
    
    def clear_dynamic(self):
        """Clear all dynamic context."""
        self.dynamic_context.clear()