"""
Prompt and Agent Configuration File Watcher

Watches for changes to prompt files and agent configurations, automatically reloading
them without requiring a server restart. This enables rapid prompt development
and testing, especially for agents like UI Agent that are created per session.

Note: Watchdog debug logs are suppressed in core/logging.py. To enable them for
debugging file watching issues, temporarily comment out the watchdog log
suppression lines in setup_basic_logging().
"""

import os
import asyncio
import logging
from pathlib import Path
from typing import Dict, Set, Optional, Callable
from datetime import datetime
import yaml
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler, FileModifiedEvent

from mindswarm.core.logging import get_logger

logger = get_logger(__name__)


class PromptFileHandler(FileSystemEventHandler):
    """Handles file system events for prompt and config files."""
    
    def __init__(self, callback: Callable[[str], None]):
        """
        Initialize the handler.
        
        Args:
            callback: Function to call when files change, receives the file path
        """
        self.callback = callback
        self._last_modified: Dict[str, float] = {}
        
    def on_modified(self, event: FileModifiedEvent) -> None:
        """Handle file modification events."""
        if event.is_directory:
            return
            
        # Only watch .yaml files
        path = Path(event.src_path)
        if path.suffix not in ['.yaml', '.yml']:
            return
            
        # Debounce - some editors trigger multiple events
        now = datetime.now().timestamp()
        last_modified = self._last_modified.get(event.src_path, 0)
        if now - last_modified < 0.5:  # Within 500ms
            return
            
        self._last_modified[event.src_path] = now
        
        logger.info(f"Detected change in: {event.src_path}")
        self.callback(event.src_path)


class PromptWatcher:
    """
    Watches prompt files and agent configurations for changes.
    
    This enables hot-reloading of prompts during development without
    restarting the server. Particularly useful for UI Agent testing
    where new sessions get fresh agent instances.
    """
    
    def __init__(self, app_path: Optional[Path] = None):
        """
        Initialize the prompt watcher.
        
        Args:
            app_path: Root path of the application. If not provided, 
                     will be determined from file location.
        """
        if app_path is None:
            # Determine app path from this file's location
            # This file is in src/mindswarm/services/agents/
            app_path = Path(__file__).parent.parent.parent.parent.parent
            
        self.app_path = app_path.resolve()
        self.config_dir = self.app_path / "config"
        self.tools_config_dir = self.config_dir / "tools"
        self.prompts_config_dir = self.config_dir / "prompts"
        self.agents_config_dir = self.config_dir / "agents"
        
        # Cache for loaded content
        self._prompt_cache: Dict[str, str] = {}
        self._agent_config_cache: Optional[Dict] = None
        
        # File watchers
        self._observer: Optional[Observer] = None
        self._running = False
        
        # Listeners for prompt changes
        # Key: (category, name) tuple, Value: Set of callbacks
        self._prompt_listeners: Dict[tuple, Set[Callable[[str], None]]] = {}
        
        # Listeners for agent config changes
        # Key: agent_id, Value: Set of callbacks
        self._agent_config_listeners: Dict[str, Set[Callable[[Dict], None]]] = {}
        
        logger.info(f"PromptWatcher initialized with app path: {self.app_path}")
        
    def start(self) -> None:
        """Start watching for file changes."""
        if self._running:
            logger.warning("PromptWatcher already running")
            return
            
        self._observer = Observer()
        
        # Watch prompts config directory
        if self.prompts_config_dir.exists():
            handler = PromptFileHandler(self._handle_file_change)
            self._observer.schedule(handler, str(self.prompts_config_dir), recursive=True)
            logger.info(f"Watching prompts config directory: {self.prompts_config_dir}")
        else:
            logger.warning(f"Prompts config directory not found: {self.prompts_config_dir}")
            
        # Watch config directory
        if self.config_dir.exists():
            handler = PromptFileHandler(self._handle_file_change)
            self._observer.schedule(handler, str(self.config_dir), recursive=True)
            logger.info(f"Watching config directory: {self.config_dir}")
        else:
            logger.warning(f"Config directory not found: {self.config_dir}")
            
        # Ensure tools config directory exists and watch it specifically
        if self.tools_config_dir.exists():
            logger.info(f"Watching tools config directory: {self.tools_config_dir}")
        else:
            # Create it if it doesn't exist
            try:
                self.tools_config_dir.mkdir(parents=True, exist_ok=True)
                logger.info(f"Created tools config directory: {self.tools_config_dir}")
            except Exception as e:
                logger.warning(f"Could not create tools config directory: {e}")
            
        self._observer.start()
        self._running = True
        logger.info("PromptWatcher started")
        
    def stop(self) -> None:
        """Stop watching for file changes."""
        if not self._running:
            return
            
        if self._observer:
            self._observer.stop()
            self._observer.join()
            self._observer = None
            
        self._running = False
        logger.info("PromptWatcher stopped")
        
    def _handle_file_change(self, file_path: str) -> None:
        """
        Handle a file change event.
        
        Args:
            file_path: Path to the changed file
        """
        path = Path(file_path)
        
        # Handle agent YAML changes (individual agent configs or shared components)
        if path.suffix in [".yaml", ".yml"] and self.agents_config_dir in path.parents:
            self._reload_agent_yaml(path)
            
        # Handle prompt YAML changes
        elif path.suffix in [".yaml", ".yml"] and self.prompts_config_dir in path.parents:
            self._reload_prompt_yaml(path)
            
        # Handle tool YAML changes
        elif path.suffix in [".yaml", ".yml"] and self.tools_config_dir in path.parents:
            self._reload_tool_config(path)
            
    def _reload_agent_config(self) -> None:
        """Reload all agent configurations from individual YAML files."""
        try:
            # Load all agent configs from individual YAML files
            new_config = {'agents': {}}
            agents_dir = self.config_dir / "agents"
            
            for yaml_file in agents_dir.glob('*.yaml'):
                # Skip shared components and README
                if yaml_file.stem in ['README'] or yaml_file.parent.name == 'shared':
                    continue
                    
                try:
                    with open(yaml_file, 'r', encoding='utf-8') as f:
                        agent_data = yaml.safe_load(f)
                    
                    # Extract agent type as the ID
                    agent_type = agent_data.get('agent_type', '')
                    if not agent_type:
                        continue
                    
                    # Map agent_type to ID format expected by rest of system
                    agent_id = agent_type.replace('_agent', '').upper()
                    
                    # Build agent config
                    new_config['agents'][agent_id] = {
                        'agent_type': agent_type,
                        'name': agent_data.get('display_name', agent_type.replace('_', ' ').title()),
                        'description': agent_data.get('description', ''),
                        'prompt_file': yaml_file.name,
                        'color': agent_data.get('color', '#888888'),
                        'icon': agent_data.get('icon', '🤖'),
                        'tool_sets': agent_data.get('tool_sets', []),
                        'ai_config': agent_data.get('ai_config')
                    }
                    
                except Exception as e:
                    logger.error(f"Failed to load agent config from {yaml_file}: {e}")
                    
            self._agent_config_cache = new_config
            logger.info(f"✅ Reloaded {len(new_config['agents'])} agent configurations")
            
            # Log what changed for debugging
            for agent_id, config in new_config['agents'].items():
                model = config.get('ai_config', {}).get('model', 'unknown')
                logger.debug(f"  {agent_id}: model={model}")
                    
            # Notify listeners about the change
            self._notify_agent_config_change()
                    
        except Exception as e:
            logger.error(f"❌ Failed to reload agent configs: {e}")
            
    def _reload_shared_component(self, component_path: Path) -> None:
        """
        Reload a specific shared component YAML file.
        
        Args:
            component_path: Path to the shared component YAML file
        """
        try:
            with open(component_path, 'r', encoding='utf-8') as f:
                yaml_content = yaml.safe_load(f)
                
            if not yaml_content or 'content' not in yaml_content:
                logger.error(f"Invalid shared component YAML format in {component_path}")
                return
                
            # Extract the actual prompt content
            content = yaml_content['content']
            
            # Store in cache with relative path as key
            # For agents/shared/agent_identity.yaml -> "shared/agent_identity"
            rel_path = component_path.relative_to(self.agents_config_dir)
            cache_key = "agents/" + str(rel_path.with_suffix(''))  # Remove .yaml extension
            
            logger.debug(f"Reloading shared component: {component_path}")
            logger.debug(f"Cache key: {cache_key}")
            
            # Check if content actually changed
            old_content = self._prompt_cache.get(cache_key)
            if old_content == content:
                logger.debug(f"No actual change in {cache_key}")
                return
                
            self._prompt_cache[cache_key] = content
            logger.info(f"✅ Reloaded shared component: {cache_key}")
            
            # Log first 100 chars of new content for debugging
            preview = content[:100].replace('\n', ' ')
            if len(content) > 100:
                preview += "..."
            logger.debug(f"  Preview: {preview}")
            
            # Notify listeners about the change
            self._notify_prompt_change(cache_key, content)
            
        except Exception as e:
            logger.error(f"❌ Failed to reload shared component {component_path}: {e}")
            
    def _reload_agent_yaml(self, agent_path: Path) -> None:
        """
        Reload a specific YAML file from config/agents (agent config or shared component).
        
        Args:
            agent_path: Path to the YAML file in config/agents
        """
        try:
            if not agent_path.exists():
                logger.error(f"Agent YAML file not found: {agent_path}")
                return
                
            # Check if this is a shared component
            if 'shared' in agent_path.parts:
                # Handle as a shared component
                self._reload_shared_component(agent_path)
                return
                
            # Otherwise, it's an individual agent config
            # Reload all agent configs to update the cache
            self._reload_agent_config()
            return
                
        except Exception as e:
            logger.error(f"❌ Failed to handle agent YAML change {agent_path}: {e}")

    def _reload_prompt_yaml(self, prompt_path: Path) -> None:
        """
        Reload a specific YAML prompt file from config/prompts.
        
        Args:
            prompt_path: Path to the YAML prompt file
        """
        try:
            if not prompt_path.exists():
                logger.error(f"Prompt YAML file not found: {prompt_path}")
                return
                
            with open(prompt_path, 'r', encoding='utf-8') as f:
                yaml_content = yaml.safe_load(f)
                
            if not yaml_content or 'content' not in yaml_content:
                logger.error(f"Invalid prompt YAML format in {prompt_path}")
                return
                
            # Extract the actual prompt content
            content = yaml_content['content']
            
            # Store in cache with relative path as key (e.g., "agents/ui.yaml" -> "agents/ui")
            rel_path = prompt_path.relative_to(self.prompts_config_dir)
            cache_key = str(rel_path.with_suffix(''))  # Remove .yaml extension
            
            logger.debug(f"Reloading YAML prompt file: {prompt_path}")
            logger.debug(f"Cache key: {cache_key}")
            
            # Check if content actually changed
            old_content = self._prompt_cache.get(cache_key)
            if old_content == content:
                logger.debug(f"No actual change in {cache_key}")
                return
                
            self._prompt_cache[cache_key] = content
            logger.info(f"✅ Reloaded YAML prompt: {cache_key}")
            
            # Log first 100 chars of new content for debugging
            preview = content[:100].replace('\n', ' ')
            if len(content) > 100:
                preview += "..."
            logger.debug(f"  Preview: {preview}")
            
            # Notify listeners about the change
            self._notify_prompt_change(cache_key, content)
            
        except Exception as e:
            logger.error(f"❌ Failed to reload prompt YAML {prompt_path}: {e}")
            
    def _reload_tool_config(self, tool_config_path: Path) -> None:
        """
        Reload a specific tool configuration file.
        
        Args:
            tool_config_path: Path to the tool YAML file
        """
        try:
            if not tool_config_path.exists():
                logger.error(f"Tool config file not found: {tool_config_path}")
                return
                
            with open(tool_config_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            # Extract tool name from filename (e.g., read_file.yaml -> read_file)
            tool_name = tool_config_path.stem
            cache_key = f"tools/{tool_name}"
            
            logger.debug(f"Reloading tool config: {tool_config_path}")
            logger.debug(f"Tool cache key: {cache_key}")
            
            # Check if content actually changed
            old_content = self._prompt_cache.get(cache_key)
            if old_content == content:
                logger.debug(f"No actual change in tool config {tool_name}")
                return
                
            self._prompt_cache[cache_key] = content
            logger.info(f"✅ Reloaded tool config: {tool_name}")
            
            # Parse YAML to log what changed
            try:
                config = yaml.safe_load(content)
                if config and 'ai_prompt' in config:
                    preview = config['ai_prompt'][:100].replace('\n', ' ')
                    if len(config['ai_prompt']) > 100:
                        preview += "..."
                    logger.debug(f"  AI Prompt preview: {preview}")
            except Exception as e:
                logger.debug(f"Could not parse tool YAML for preview: {e}")
            
            # Notify listeners about the change
            self._notify_prompt_change(cache_key, content)
            
        except Exception as e:
            logger.error(f"❌ Failed to reload tool config {tool_config_path}: {e}")
            
    def get_prompt(self, prompt_file: str) -> Optional[str]:
        """
        Get a prompt from cache or load it.
        
        Args:
            prompt_file: Relative path to prompt file (e.g., "agents/ui")
            
        Returns:
            Prompt content or None if not found
        """
        # Remove any file extension if provided
        if prompt_file.endswith('.yaml'):
            prompt_file = prompt_file[:-5]
        elif prompt_file.endswith('.yml'):
            prompt_file = prompt_file[:-4]
            
        # Check cache first
        if prompt_file in self._prompt_cache:
            return self._prompt_cache[prompt_file]
            
        # Try to load it from YAML - first check agents dir, then prompts dir
        if prompt_file.startswith("agents/"):
            yaml_path = self.config_dir / f"{prompt_file}.yaml"
            if yaml_path.exists():
                self._reload_agent_yaml(yaml_path)
                return self._prompt_cache.get(prompt_file)
        else:
            yaml_path = self.prompts_config_dir / f"{prompt_file}.yaml"
            if yaml_path.exists():
                self._reload_prompt_yaml(yaml_path)
                return self._prompt_cache.get(prompt_file)
            
        return None
        
    def get_agent_config(self) -> Optional[Dict]:
        """
        Get the current agent configuration.
        
        Returns:
            Agent configuration dict or None if not loaded
        """
        if self._agent_config_cache is None:
            self._reload_agent_config()
            
        return self._agent_config_cache
        
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
        
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()
        
    def register_prompt_listener(self, category: str, name: str, callback: Callable[[str], None]) -> None:
        """
        Register a callback to be notified when a specific prompt changes.
        
        Args:
            category: Prompt category (e.g., "agents")
            name: Prompt name (e.g., "ui")
            callback: Function to call with new prompt content
        """
        key = (category, name)
        if key not in self._prompt_listeners:
            self._prompt_listeners[key] = set()
        self._prompt_listeners[key].add(callback)
        logger.debug(f"Registered prompt listener for {category}/{name}")
        
    def unregister_prompt_listener(self, category: str, name: str, callback: Callable[[str], None]) -> None:
        """
        Unregister a prompt change callback.
        
        Args:
            category: Prompt category
            name: Prompt name
            callback: Callback to remove
        """
        key = (category, name)
        if key in self._prompt_listeners:
            self._prompt_listeners[key].discard(callback)
            if not self._prompt_listeners[key]:
                del self._prompt_listeners[key]
            logger.debug(f"Unregistered prompt listener for {category}/{name}")
            
    def register_agent_config_listener(self, agent_id: str, callback: Callable[[Dict], None]) -> None:
        """
        Register a callback to be notified when an agent's config changes.
        
        Args:
            agent_id: Agent ID (e.g., "ui")
            callback: Function to call with new agent config
        """
        if agent_id not in self._agent_config_listeners:
            self._agent_config_listeners[agent_id] = set()
        self._agent_config_listeners[agent_id].add(callback)
        logger.debug(f"Registered agent config listener for {agent_id}")
        
    def unregister_agent_config_listener(self, agent_id: str, callback: Callable[[Dict], None]) -> None:
        """
        Unregister an agent config change callback.
        
        Args:
            agent_id: Agent ID
            callback: Callback to remove
        """
        if agent_id in self._agent_config_listeners:
            self._agent_config_listeners[agent_id].discard(callback)
            if not self._agent_config_listeners[agent_id]:
                del self._agent_config_listeners[agent_id]
            logger.debug(f"Unregistered agent config listener for {agent_id}")
            
    def _notify_prompt_change(self, cache_key: str, content: str) -> None:
        """
        Notify registered listeners about a prompt change.
        
        Args:
            cache_key: Relative path like "agents/ui"
            content: New prompt content
        """
        # Parse cache key to get category and name
        parts = cache_key.split('/')
        if len(parts) >= 2:
            category = parts[0]
            name = parts[-1]
            
            key = (category, name)
            if key in self._prompt_listeners:
                logger.info(f"🔔 Notifying {len(self._prompt_listeners[key])} listeners about {category}/{name} change")
                for callback in list(self._prompt_listeners[key]):  # Copy to avoid modification during iteration
                    try:
                        callback(content)
                    except Exception as e:
                        logger.error(f"Error in prompt listener callback: {e}")
                        
    def _notify_agent_config_change(self) -> None:
        """
        Notify registered listeners about agent config changes.
        """
        if not self._agent_config_cache or 'agents' not in self._agent_config_cache:
            return
            
        agents = self._agent_config_cache['agents']
        for agent_id, config in agents.items():
            if agent_id in self._agent_config_listeners:
                logger.info(f"🔔 Notifying {len(self._agent_config_listeners[agent_id])} listeners about {agent_id} config change")
                for callback in list(self._agent_config_listeners[agent_id]):  # Copy to avoid modification during iteration
                    try:
                        callback(config)
                    except Exception as e:
                        logger.error(f"Error in agent config listener callback: {e}")


# Global instance
_prompt_watcher: Optional[PromptWatcher] = None


def get_prompt_watcher() -> PromptWatcher:
    """Get the global prompt watcher instance."""
    global _prompt_watcher
    if _prompt_watcher is None:
        _prompt_watcher = PromptWatcher()
        _prompt_watcher.start()
    return _prompt_watcher


def stop_prompt_watcher() -> None:
    """Stop the global prompt watcher."""
    global _prompt_watcher
    if _prompt_watcher:
        _prompt_watcher.stop()
        _prompt_watcher = None