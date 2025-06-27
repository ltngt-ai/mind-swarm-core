"""
Agent-centric narrative logging for MindSwarm agents.

This module provides a narrative-style logging system that tracks what agents
are thinking and doing in a human-readable format. It focuses on the agent's
perspective rather than system internals.
"""

import os
import re
from datetime import datetime, timedelta
from typing import Dict, Optional, Any
from pathlib import Path


class AgentNarrativeLogger:
    """Provides agent-centric narrative logging."""
    
    def __init__(self, log_dir: Optional[str] = None):
        """
        Initialize the narrative logger.
        
        Args:
            log_dir: Directory for agent logs. Defaults to logs/agents/ or logs/agents_port{PORT}/
        """
        if log_dir is None:
            # Check if we have a specific port
            server_port = os.environ.get("MINDSWARM_PORT", "8000")
            if server_port != "8000":
                log_dir = os.path.join(os.getcwd(), "logs", f"agents_port{server_port}")
            else:
                log_dir = os.path.join(os.getcwd(), "logs", "agents")
        
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # Store file handles for each agent
        self.agent_files: Dict[str, Any] = {}
        
        # Session timestamp for this run
        self.session_timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Track last timestamp shown for each agent
        self.last_timestamp: Dict[str, datetime] = {}
        
        # Track agent status information
        self.agent_status: Dict[str, Dict[str, Any]] = {}
        
    def _get_agent_file(self, agent_id: str, agent_name: Optional[str] = None):
        """Get or create the file handle for an agent."""
        if agent_id in self.agent_files:
            return self.agent_files[agent_id]
        
        # Create log file name
        if agent_name:
            # Clean the agent name for filename
            clean_name = re.sub(r'\bthe\b', '', agent_name.lower())
            # Replace spaces and special chars with underscores
            clean_name = re.sub(r'[^a-z0-9]+', '_', clean_name).strip('_')
            # Only use clean_name if it's different from agent_id (to avoid duplicates)
            if clean_name != agent_id.replace('-', '_'):
                filename = f"agent_{agent_id}_{clean_name}_{self.session_timestamp}.narrative.log"
            else:
                filename = f"agent_{agent_id}_{self.session_timestamp}.narrative.log"
        else:
            filename = f"agent_{agent_id}_{self.session_timestamp}.narrative.log"
        
        filepath = self.log_dir / filename
        
        # Open file for writing
        file_handle = open(filepath, 'w', encoding='utf-8')
        self.agent_files[agent_id] = file_handle
        
        # Write header
        file_handle.write(f"=== Agent Narrative Log ===\n")
        file_handle.write(f"Agent: {agent_name or agent_id}\n")
        file_handle.write(f"Session: {self.session_timestamp}\n")
        file_handle.write(f"{'=' * 40}\n\n")
        file_handle.flush()
        
        return file_handle
    
    def _should_show_timestamp(self, agent_id: str) -> bool:
        """Determine if we should show a timestamp (once per minute max)."""
        now = datetime.now()
        
        if agent_id not in self.last_timestamp:
            self.last_timestamp[agent_id] = now
            return True
        
        # Show timestamp if more than a minute has passed
        if now - self.last_timestamp[agent_id] > timedelta(minutes=1):
            self.last_timestamp[agent_id] = now
            return True
        
        return False
    
    def log_agent_prompt(self, agent_id: str, prompt: str, agent_name: Optional[str] = None):
        """Log the prompt sent to an agent."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"📨 PROMPT: {prompt}", agent_name)
    
    def log_agent_monologue(self, agent_id: str, monologue: str, agent_name: Optional[str] = None, 
                           token_usage: Optional[Dict[str, Any]] = None, reasoning: Optional[str] = None,
                           reasoning_trace_id: Optional[str] = None):
        """Log the agent's internal monologue (AI response)."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"💭 {monologue}", agent_name)
        
        # Log reasoning if provided
        if reasoning:
            self._log_reasoning(agent_id, reasoning, agent_name, reasoning_trace_id)
        
        # Log token usage if provided
        if token_usage:
            self._log_token_usage_inline(agent_id, token_usage, agent_name)
    
    def log_token_usage(self, agent_id: str, token_usage: Dict[str, Any], context: str = "", agent_name: Optional[str] = None):
        """
        Log token usage information for an agent.
        
        Args:
            agent_id: The agent's identifier
            token_usage: Dictionary containing token usage data
            context: Optional context for when this usage occurred
            agent_name: Optional agent name
        """
        self._write_status_if_needed(agent_id, agent_name)
        
        if context:
            self._write_line(agent_id, f"\n📊 TOKEN USAGE ({context}):", agent_name)
        else:
            self._write_line(agent_id, f"\n📊 TOKEN USAGE:", agent_name)
        
        self._log_token_usage_details(agent_id, token_usage, agent_name)
    
    def _log_token_usage_inline(self, agent_id: str, token_usage: Dict[str, Any], agent_name: Optional[str] = None):
        """Log token usage information inline (compact format)."""
        # Format token usage in a compact single line
        usage_parts = []
        
        if 'prompt_tokens' in token_usage and token_usage['prompt_tokens'] > 0:
            usage_parts.append(f"prompt:{token_usage['prompt_tokens']}")
        if 'completion_tokens' in token_usage and token_usage['completion_tokens'] > 0:
            usage_parts.append(f"completion:{token_usage['completion_tokens']}")
        if 'reasoning_tokens' in token_usage and token_usage['reasoning_tokens'] > 0:
            usage_parts.append(f"reasoning:{token_usage['reasoning_tokens']}")
        if 'cached_tokens' in token_usage and token_usage['cached_tokens'] > 0:
            usage_parts.append(f"cached:{token_usage['cached_tokens']}")
        if 'total_tokens' in token_usage:
            usage_parts.append(f"total:{token_usage['total_tokens']}")
        
        if usage_parts:
            usage_line = f"📊 Tokens: {' | '.join(usage_parts)}"
            self._write_line(agent_id, f"   {usage_line}", agent_name)
    
    def _log_token_usage_details(self, agent_id: str, token_usage: Dict[str, Any], agent_name: Optional[str] = None):
        """Log detailed token usage information."""
        # Log individual token types
        if 'prompt_tokens' in token_usage:
            self._write_line(agent_id, f"   Input tokens: {token_usage['prompt_tokens']:,}", agent_name)
        if 'completion_tokens' in token_usage:
            self._write_line(agent_id, f"   Output tokens: {token_usage['completion_tokens']:,}", agent_name)
        if 'reasoning_tokens' in token_usage and token_usage['reasoning_tokens'] > 0:
            self._write_line(agent_id, f"   Reasoning tokens: {token_usage['reasoning_tokens']:,}", agent_name)
        if 'image_tokens' in token_usage and token_usage['image_tokens'] > 0:
            self._write_line(agent_id, f"   Image tokens: {token_usage['image_tokens']:,}", agent_name)
        if 'cached_tokens' in token_usage and token_usage['cached_tokens'] > 0:
            self._write_line(agent_id, f"   Cached tokens: {token_usage['cached_tokens']:,}", agent_name)
        if 'total_tokens' in token_usage:
            self._write_line(agent_id, f"   Total tokens: {token_usage['total_tokens']:,}", agent_name)
        
        # Log cost if available (calculate from token counts and pricing)
        total_cost = self._calculate_cost_from_usage(token_usage)
        if total_cost > 0:
            self._write_line(agent_id, f"   Cost: ${total_cost:.6f}", agent_name)
    
    def _log_reasoning(self, agent_id: str, reasoning: str, agent_name: Optional[str] = None,
                       reasoning_trace_id: Optional[str] = None):
        """Log reasoning/thinking information."""
        if not reasoning:
            return
        
        # Add reasoning header
        header = "🧠 REASONING:"
        if reasoning_trace_id:
            header += f" (trace: {reasoning_trace_id[:8]}...)"
        
        self._write_line(agent_id, f"\n{header}", agent_name)
        self._write_line(agent_id, f"{'─' * 50}", agent_name)
        
        # Split reasoning into lines and log each one
        reasoning_lines = reasoning.split('\n')
        for line in reasoning_lines:
            if line.strip():  # Skip empty lines
                self._write_line(agent_id, f"   {line}", agent_name)
        
        self._write_line(agent_id, f"{'─' * 50}", agent_name)
        
    def log_reasoning_summary(self, agent_id: str, step_count: int, total_length: int,
                             duration_seconds: Optional[float] = None, agent_name: Optional[str] = None):
        """Log a summary of reasoning activity."""
        summary_parts = [f"{step_count} steps", f"{total_length} chars"]
        
        if duration_seconds:
            summary_parts.append(f"{duration_seconds:.1f}s")
        
        summary = f"🧠 Reasoning: {', '.join(summary_parts)}"
        self._write_line(agent_id, f"   {summary}", agent_name)
    
    def _calculate_cost_from_usage(self, token_usage: Dict[str, Any]) -> float:
        """
        Calculate total cost from token usage and pricing information.
        
        Args:
            token_usage: Token usage dictionary that may contain:
                - Token counts: prompt_tokens, completion_tokens, reasoning_tokens, etc.
                - Pricing: pricing dict with per-token costs
                - Pre-calculated cost: cost field
                
        Returns:
            Total cost in USD
        """
        # Check if cost is already calculated
        if 'cost' in token_usage and isinstance(token_usage['cost'], (int, float)):
            return float(token_usage['cost'])
        
        # Calculate from token counts and pricing
        total_cost = 0.0
        pricing = token_usage.get('pricing', {})
        
        # Standard token types and their pricing keys
        token_cost_mapping = [
            ('prompt_tokens', 'prompt'),
            ('completion_tokens', 'completion'),
            ('reasoning_tokens', 'completion'),  # Reasoning usually priced as completion
            ('image_tokens', 'image'),
            ('cached_tokens', 'prompt'),  # Cached usually priced as prompt (often discounted)
        ]
        
        for token_key, price_key in token_cost_mapping:
            token_count = token_usage.get(token_key, 0)
            if token_count > 0 and price_key in pricing:
                try:
                    # OpenRouter prices can be strings or arrays
                    price_value = pricing[price_key]
                    
                    # Extract price from various formats
                    if isinstance(price_value, (int, float)):
                        price_per_token = float(price_value)
                    elif isinstance(price_value, str):
                        price_per_token = float(price_value)
                    elif isinstance(price_value, list) and len(price_value) > 0:
                        # OpenRouter sometimes returns prices as arrays
                        price_per_token = float(price_value[0])
                    else:
                        continue
                    
                    cost = token_count * price_per_token
                    total_cost += cost
                except (ValueError, TypeError, IndexError):
                    continue
        
        return total_cost

    def update_agent_status(self, agent_id: str, unread_messages: int = 0, custom_info: Optional[Dict[str, Any]] = None):
        """
        Update the status information for an agent.
        
        Args:
            agent_id: The agent's identifier
            unread_messages: Number of unread messages
            custom_info: Additional custom information
        """
        if agent_id not in self.agent_status:
            self.agent_status[agent_id] = {}
        
        self.agent_status[agent_id]['unread_messages'] = unread_messages
        if custom_info:
            self.agent_status[agent_id]['custom_info'] = custom_info
    
    def _write_line(self, agent_id: str, content: str, agent_name: Optional[str] = None):
        """Write a line to the agent's log."""
        file_handle = self._get_agent_file(agent_id, agent_name)
        
        # Add timestamp if needed
        if self._should_show_timestamp(agent_id):
            timestamp = datetime.now().strftime("%H:%M")
            file_handle.write(f"\n[{timestamp}]\n")
        
        file_handle.write(f"{content}\n")
        file_handle.flush()
    
    def _write_status_if_needed(self, agent_id: str, agent_name: Optional[str] = None):
        """Write status bar if agent has status info."""
        status_info = self.agent_status.get(agent_id, {})
        if not status_info:
            return
            
        unread = status_info.get('unread_messages', 0)
        custom_info = status_info.get('custom_info', {})
        
        # Only write status if there's something to show
        if unread > 0 or custom_info:
            file_handle = self._get_agent_file(agent_id, agent_name)
            
            status_parts = []
            if unread > 0:
                status_parts.append(f"{unread} unread 📧")
            
            for key, value in custom_info.items():
                status_parts.append(f"{key}: {value}")
            
            if status_parts:
                status_line = "📊 Status: " + " | ".join(status_parts)
                file_handle.write(f"{status_line}\n")
                file_handle.flush()
    
    def log_system_prompt(self, agent_id: str, system_prompt: str, agent_name: Optional[str] = None):
        """Log the agent's system prompt for complete transparency."""
        self._write_line(agent_id, f"📋 SYSTEM PROMPT:", agent_name)
        self._write_line(agent_id, f"{'─' * 50}")
        # Log the full system prompt with proper formatting
        for line in system_prompt.split('\n'):
            self._write_line(agent_id, f"{line}")
        self._write_line(agent_id, f"{'─' * 50}")
        self._write_line(agent_id, "")
    
    def log_hot_reload(self, agent_id: str, system_prompt: str, agent_name: Optional[str] = None):
        """Log a hot-reloaded system prompt update."""
        timestamp = datetime.now().strftime("%H:%M:%S")
        self._write_line(agent_id, f"\n🔥 HOT RELOAD DETECTED at {timestamp}", agent_name)
        self._write_line(agent_id, f"{'═' * 60}")
        self._write_line(agent_id, f"📋 SYSTEM PROMPT UPDATED (hot-reload):", agent_name)
        self._write_line(agent_id, f"{'─' * 60}")
        # Log the full updated system prompt
        for line in system_prompt.split('\n'):
            self._write_line(agent_id, f"{line}")
        self._write_line(agent_id, f"{'═' * 60}")
        self._write_line(agent_id, "")
    
    def log_model_config(self, agent_id: str, model_name: str, provider: Optional[str] = None,
                        temperature: Optional[float] = None, max_tokens: Optional[int] = None, 
                        capabilities: Optional[Dict[str, Any]] = None, agent_name: Optional[str] = None,
                        context_limit: Optional[int] = None):
        """Log the model configuration for an agent."""
        self._write_line(agent_id, f"\n🤖 MODEL CONFIGURATION:", agent_name)
        self._write_line(agent_id, f"{'─' * 50}")
        
        # Show provider and model prominently
        if provider:
            self._write_line(agent_id, f"Provider: {provider}")
            self._write_line(agent_id, f"Model: {model_name}")
        else:
            self._write_line(agent_id, f"Model: {model_name}")
        
        # Log parameters if provided
        if temperature is not None:
            self._write_line(agent_id, f"Temperature: {temperature}")
        if max_tokens is not None:
            self._write_line(agent_id, f"Max Tokens: {max_tokens}")
        
        # Log context size information if provided
        if context_limit is not None:
            self._write_line(agent_id, f"Context Limit: {context_limit:,} tokens")
            
        # Log capabilities if provided
        if capabilities:
            self._write_line(agent_id, f"\nCapabilities:")
            for cap, value in capabilities.items():
                if isinstance(value, bool):
                    self._write_line(agent_id, f"  • {cap}: {'✓' if value else '✗'}")
                else:
                    self._write_line(agent_id, f"  • {cap}: {value}")
                    
        self._write_line(agent_id, f"{'─' * 50}")
        self._write_line(agent_id, "")
    
    def log_agent_awakening(self, agent_id: str, agent_name: str, reason: str):
        """Log when an agent wakes up."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"💡 I'm awake! {reason}", agent_name)
    
    def log_mail_received(self, agent_id: str, from_entity: str, subject: str, content: str, agent_name: Optional[str] = None):
        """Log when an agent receives mail."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"\n📬 Received mail from {from_entity}", agent_name)
        if subject:
            self._write_line(agent_id, f"   Subject: {subject}")
        
        # Log full content without truncation
        self._write_line(agent_id, f"   \"{content}\"")
    
    def log_agent_thinking(self, agent_id: str, thought: str, agent_name: Optional[str] = None):
        """Log what the agent is thinking."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"\n🤔 {thought}", agent_name)
    
    def log_tool_use(self, agent_id: str, tool_name: str, purpose: str, args: Dict[str, Any], agent_name: Optional[str] = None):
        """Log when an agent uses a tool."""
        self._write_status_if_needed(agent_id, agent_name)
        # Format tool use in a narrative way
        tool_descriptions = {
            "write_file": "Creating file",
            "get_file_content": "Reading",
            "execute_command": "Running command",
            "send_mail": "Sending mail to",
            "workspace_validator": "Checking workspace",
            "list_files": "Listing files in",
            "edit_file": "Editing",
            "delete_file": "Deleting",
            "search_files": "Searching for"
        }
        
        description = tool_descriptions.get(tool_name, f"Using {tool_name}")
        
        # Add purpose/index if provided
        if purpose:
            description = f"{purpose} {description}"
        
        # Extract key information from args for narrative
        if tool_name == "write_file":
            self._write_line(agent_id, f"\n🛠️ {description} '{args.get('path', 'unknown')}'", agent_name)
            content_preview = args.get('content', '')[:100]
            if content_preview:
                self._write_line(agent_id, f"   Preview: {content_preview}...")
        elif tool_name == "get_file_content":
            self._write_line(agent_id, f"\n🛠️ {description} '{args.get('path', 'unknown')}'", agent_name)
        elif tool_name == "send_mail":
            to = args.get('to', args.get('to_address', ''))  # Support both 'to' and 'to_address' for compatibility
            if not to:
                raise ValueError(f"send_mail requires 'to' parameter, got: {args}")
            subject = args.get('subject', '')
            body = args.get('body', '')
            self._write_line(agent_id, f"\n🛠️ {description} '{to}'", agent_name)
            if subject:
                self._write_line(agent_id, f"   Subject: {subject}")
            if body:
                # Show full body content without truncation
                # Indent body content
                body_lines = body.split('\n')
                for line in body_lines:
                    self._write_line(agent_id, f"   Body: {line}")
        elif tool_name == "execute_command":
            command = args.get('command', 'unknown')
            self._write_line(agent_id, f"\n🛠️ {description}: {command}", agent_name)
        else:
            self._write_line(agent_id, f"\n🛠️ {description}", agent_name)
            # Show first few args
            if args:
                arg_strs = []
                for k, v in list(args.items())[:3]:
                    if not k.startswith('_'):  # Skip internal args
                        # Log full argument values without truncation
                        arg_strs.append(f"{k}={repr(v)}")
                if arg_strs:
                    self._write_line(agent_id, f"   Args: {', '.join(arg_strs)}")
    
    def log_tool_result(self, agent_id: str, tool_name: str, success: bool, result: Any, agent_name: Optional[str] = None):
        """Log the result of a tool use."""
        if success:
            if isinstance(result, dict) and 'content' in result:
                # File read results - log full content
                content = result['content']
                self._write_line(agent_id, f"   ✓ Got: {content}", agent_name)
            elif isinstance(result, str):
                # Log full result
                self._write_line(agent_id, f"   ✓ Result: {result}", agent_name)
            elif isinstance(result, dict):
                # Log full dict results as JSON
                try:
                    import json
                    result_json = json.dumps(result, indent=2)
                    self._write_line(agent_id, f"   ✓ Result: {result_json}", agent_name)
                except Exception:
                    # Fallback to str representation if JSON serialization fails
                    self._write_line(agent_id, f"   ✓ Result: {result}", agent_name)
            elif isinstance(result, (list, tuple)):
                # Log list/tuple results as JSON
                try:
                    import json
                    result_json = json.dumps(result, indent=2)
                    self._write_line(agent_id, f"   ✓ Result: {result_json}", agent_name)
                except Exception:
                    # Fallback to str representation if JSON serialization fails
                    self._write_line(agent_id, f"   ✓ Result: {result}", agent_name)
            else:
                # For any other type, convert to string
                self._write_line(agent_id, f"   ✓ Result: {result}", agent_name)
        else:
            error_msg = str(result) if result else "Unknown error"
            self._write_line(agent_id, f"   ✗ Failed: {error_msg}", agent_name)
    
    
    def log_agent_sleeping(self, agent_id: str, reason: str, agent_name: Optional[str] = None):
        """Log when an agent goes to sleep."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"\n😴 Going to sleep. {reason}", agent_name)
    
    def log_agent_state_change(self, agent_id: str, old_state: str, new_state: str, reason: str, agent_name: Optional[str] = None):
        """Log when an agent changes state."""
        self._write_status_if_needed(agent_id, agent_name)
        state_icons = {
            "IDLE": "💤",
            "ACTIVE": "⚡",
            "STOPPED": "🛑"
        }
        old_icon = state_icons.get(old_state, "❓")
        new_icon = state_icons.get(new_state, "❓")
        self._write_line(agent_id, f"\n{old_icon} → {new_icon} State change: {old_state} → {new_state} ({reason})", agent_name)
    
    def log_error(self, agent_id: str, error: str, agent_name: Optional[str] = None):
        """Log an error."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"\n❌ Error: {error}", agent_name)
    
    def log_task_received(self, agent_id: str, task_description: str, task_id: str, agent_name: Optional[str] = None):
        """Log when a task is received."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"\n📋 New task received (ID: {task_id}):", agent_name)
        self._write_line(agent_id, f"   \"{task_description}\"")
    
    def log_task_completed(self, agent_id: str, task_id: str, agent_name: Optional[str] = None):
        """Log when a task is completed."""
        self._write_status_if_needed(agent_id, agent_name)
        self._write_line(agent_id, f"\n✅ Task completed (ID: {task_id})", agent_name)
    
    def log_context_event(self, agent_id: str, event_type: str, details: Dict[str, Any], agent_name: Optional[str] = None):
        """Log context management events.
        
        Args:
            agent_id: The agent's identifier
            event_type: Type of context event ('compaction', 'reset', 'policy_update')
            details: Event-specific details
            agent_name: Optional agent name
        """
        self._write_status_if_needed(agent_id, agent_name)
        
        if event_type == 'compaction':
            self._write_line(agent_id, f"\n🗜️ CONTEXT COMPACTION TRIGGERED", agent_name)
            if 'strategy' in details:
                self._write_line(agent_id, f"   Strategy: {details['strategy']}")
            if 'original_count' in details:
                self._write_line(agent_id, f"   Original messages: {details['original_count']}")
            if 'final_count' in details:
                self._write_line(agent_id, f"   After compaction: {details['final_count']}")
            if 'compression_ratio' in details:
                self._write_line(agent_id, f"   Compression ratio: {details['compression_ratio']}x")
            if 'preserve_recent' in details:
                self._write_line(agent_id, f"   Preserved recent: {details['preserve_recent']} messages")
        
        elif event_type == 'reset':
            self._write_line(agent_id, f"\n🔄 CONTEXT RESET TRIGGERED BY POLICY", agent_name)
            if 'agent_type' in details:
                self._write_line(agent_id, f"   Agent type: {details['agent_type']}")
            if 'message_count' in details:
                self._write_line(agent_id, f"   Messages before reset: {details['message_count']}")
            if 'reset_count' in details:
                self._write_line(agent_id, f"   Reset count: {details['reset_count']}")
            if 'reason' in details:
                self._write_line(agent_id, f"   Reason: {details['reason']}")
        
        elif event_type == 'policy_update':
            self._write_line(agent_id, f"\n⚙️ CONTEXT POLICY UPDATED", agent_name)
            if 'old_strategy' in details and 'new_strategy' in details:
                if details['old_strategy'] != details['new_strategy']:
                    self._write_line(agent_id, f"   Strategy: {details['old_strategy']} → {details['new_strategy']}")
                else:
                    self._write_line(agent_id, f"   Strategy: {details['new_strategy']}")
            elif 'strategy' in details:
                self._write_line(agent_id, f"   Strategy: {details['strategy']}")
            
            if 'parameter_changes' in details:
                for key, (old_val, new_val) in details['parameter_changes'].items():
                    if old_val != new_val:
                        self._write_line(agent_id, f"   {key}: {old_val} → {new_val}")
                    else:
                        self._write_line(agent_id, f"   {key}: {new_val}")
        
        else:
            # Generic context event
            self._write_line(agent_id, f"\n📋 CONTEXT EVENT: {event_type}", agent_name)
            for key, value in details.items():
                self._write_line(agent_id, f"   {key}: {value}")
    
    def close(self):
        """Close all open file handles."""
        for file_handle in self.agent_files.values():
            if not file_handle.closed:
                file_handle.close()
        self.agent_files.clear()
    
    def __del__(self):
        """Ensure files are closed on deletion."""
        self.close()


# Global instance
_narrative_logger: Optional[AgentNarrativeLogger] = None


def get_narrative_logger() -> AgentNarrativeLogger:
    """Get the global narrative logger instance."""
    global _narrative_logger
    if _narrative_logger is None:
        _narrative_logger = AgentNarrativeLogger()
    return _narrative_logger