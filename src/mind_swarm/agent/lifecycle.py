"""
Agent lifecycle management functions.

This module contains functions for managing agent lifecycle including
start, stop, pause, resume, wake operations, and state transitions.
"""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from mind_swarm.agent import AgentSession, AgentState
from mind_swarm.ai_models.model_capabilities import has_quirk
from mind_swarm.communication.mail_result import MailSuccess
from mind_swarm.communication.mailbox import (
    Mail,
    MessagePriority,
    get_mailbox,
    make_email_address,
)
from mind_swarm.core.logging import get_logger
from mind_swarm.utils.constants import get_context_manager_email

logger = get_logger(__name__)

# Maximum number of wake iterations to prevent infinite loops
MAX_WAKE_ITERATIONS = 100


async def _save_mbrain_journal_if_present(session: AgentSession) -> None:
    """Save MBrain journal if the agent has one.

    This is called when an agent goes idle to ensure the journal is saved
    at a safe checkpoint rather than mid-execution.
    """
    try:
        # Check if agent has an MBrain enhancement with a journal
        if (
            session.enhancement
            and hasattr(session.enhancement, "hierarchical_logger")
            and session.enhancement.hierarchical_logger
            and hasattr(session.enhancement.hierarchical_logger, "journal")
        ):
            journal = session.enhancement.hierarchical_logger.journal
            if hasattr(journal, "_save_current_state"):
                # Force save at this safe checkpoint
                journal._save_current_state(force=True)
                logger.info(
                    f"Saved MBrain journal for agent {session.agent_id} when going idle"
                )
    except Exception as e:
        # Don't fail agent operations if journal save fails
        logger.warning(f"Failed to save MBrain journal for {session.agent_id}: {e}")


async def agent_processor(session: AgentSession) -> None:
    """
    Background processor for an agent following agent-first principles.

    The agent has two states:
    - IDLE: Waiting for mail (checking periodically)
    - ACTIVE: Processing (agent decides when to return to IDLE)
    """
    logger.debug(f"Starting processor for agent {session.agent_id}")

    # AGENT PATTERN: Agent starts IDLE - NO initial prompts or state changes
    # The agent will be woken by the mailbox when mail arrives
    if hasattr(session.agent, "log_awakening"):
        session.agent.log_awakening("Created and waiting for mail")

    try:
        while session.state != AgentState.STOPPED:
            session.last_active = datetime.now()

            if session.state == AgentState.IDLE:
                # AGENT PATTERN: IDLE agents just sleep
                # They will be woken by the mailbox when mail arrives
                await asyncio.sleep(1.0)  # Small sleep to prevent tight loop
            elif session.state == AgentState.ACTIVE:
                # AGENT PATTERN: ACTIVE agents decide what to do
                # They can check mail, process, and return to IDLE when done
                # This is handled by the agent itself, not the processor
                await asyncio.sleep(0.1)  # Very small sleep to yield control
            elif session.state == AgentState.PAUSED:
                # PAUSED agents wait until resumed
                # They don't process mail or do any work
                await asyncio.sleep(1.0)
            elif session.state == AgentState.RESUMING:
                # Transition back to IDLE so mail can wake the agent
                session.state = AgentState.IDLE
                await sync_agent_state(session)
                logger.info(f"Agent {session.agent_id} resumed to IDLE state")

                # Save journal if we have an MBrain enhancement
                await _save_mbrain_journal_if_present(session)

            # Small delay to prevent tight loops
            await asyncio.sleep(0.1)

    except asyncio.CancelledError:
        logger.debug(f"Agent {session.agent_id} processor was cancelled")
        raise
    except Exception as e:
        logger.error(
            f"Fatal error in agent {session.agent_id} processor: {e}", exc_info=True
        )
        session.error_count += 1
    finally:
        session.state = AgentState.STOPPED

        # Save journal one last time before stopping
        await _save_mbrain_journal_if_present(session)

        logger.debug(f"Processor stopped for agent {session.agent_id}")


async def sync_agent_state(session: AgentSession) -> None:
    """Synchronize agent state to project.json.

    This method updates the agent's state in the project registry
    whenever the agent's state changes. This enables agent resurrection
    after server restarts.
    """
    try:
        from mind_swarm.services.project_service import ProjectService
        from mind_swarm.services.service_registry import get_service_registry

        project_service = get_service_registry().get(ProjectService)
        if not project_service:
            logger.debug(
                f"No project service available for state sync of agent {session.agent_id}"
            )
            return

        # Get agent type
        agent_type = session.metadata.get("agent_type", session.agent_type)

        # Build agent data
        agent_data = {
            "agent_id": session.agent_id,
            "agent_type": agent_type,
            "created_at": (
                session.created_at.isoformat()
                if session.created_at
                else datetime.now(timezone.utc).isoformat()
            ),
            "last_active": (
                session.last_active.isoformat()
                if session.last_active
                else datetime.now(timezone.utc).isoformat()
            ),
            "state": session.state.value,
            "template_id": session.metadata.get("template_id", agent_type),
            "instance_id": session.metadata.get("instance_id", session.agent_id),
            "is_complete": session.is_complete,
            "completion_reason": session.completion_reason,
            "error_count": session.error_count,
        }

        # Add any assigned tasks from metadata
        assigned_tasks = session.metadata.get("assigned_tasks", [])
        if assigned_tasks:
            agent_data["assigned_tasks"] = assigned_tasks

        # Add template_vars if available (needed for resurrection)
        if hasattr(session.context, "template_vars") and session.context.template_vars:
            agent_data["template_vars"] = session.context.template_vars

        # Add context metadata (e.g., task_id for task managers)
        # This ensures important context like task_id survives resurrection
        if hasattr(session.context, "_metadata") and session.context._metadata:
            # Include relevant context metadata
            for key, value in session.context._metadata.items():
                # Skip keys that are already in agent_data or are complex objects
                if key not in agent_data and isinstance(
                    value, str | int | float | bool | list
                ):
                    agent_data[key] = value
                    logger.debug(
                        f"Including context metadata in persistence: {key}={value}"
                    )

        # Update the project registry
        project_service.update_agent_registry(
            session.project_id, agent_type, agent_data
        )

        logger.debug(
            f"Synced state for agent {session.agent_id} (state={session.state.value})"
        )

    except Exception as e:
        # Don't fail the operation if sync fails
        logger.warning(f"Failed to sync agent state for {session.agent_id}: {e}")


async def pause_agent(
    session: AgentSession,
    reason: str = "Maintenance",
    send_notification_func: Any = None,
) -> bool:
    """
    Pause an agent for maintenance operations like context management.

    Args:
        session: The agent session to pause
        reason: Reason for pausing
        send_notification_func: Function to send notifications

    Returns:
        True if successfully paused, False otherwise
    """
    # Can only pause agents that are IDLE or ACTIVE
    if session.state not in [AgentState.IDLE, AgentState.ACTIVE]:
        logger.warning(
            f"Cannot pause agent {session.agent_id} in state {session.state.value}"
        )
        return False

    # Store pre-pause state and reason
    session.metadata["pause_reason"] = reason
    session.metadata["pre_pause_state"] = session.state.value
    session.metadata["paused_at"] = datetime.now(timezone.utc).isoformat()

    # Transition to PAUSED
    previous_state = session.state.value
    session.state = AgentState.PAUSED
    await sync_agent_state(session)

    # Log state change
    if hasattr(session.agent, "_narrative_logger") and session.agent._narrative_logger:
        session.agent._narrative_logger.log_agent_state_change(
            session.agent_id, previous_state, "PAUSED", f"Paused for: {reason}"
        )

    logger.info(f"Paused agent {session.agent_id} (was {previous_state}) for: {reason}")

    # Send notification if function provided
    if send_notification_func:
        await send_notification_func(
            "agent.paused",
            {
                "agent_id": session.agent_id,
                "project_id": session.project_id,
                "email": make_email_address(session.agent_id, session.project_id),
                "reason": reason,
                "previous_state": previous_state,
            },
        )

    return True


async def resume_agent(
    session: AgentSession,
    send_notification_func: Any = None,
) -> bool:
    """
    Resume a paused agent after maintenance operations.

    Args:
        session: The agent session to resume
        send_notification_func: Function to send notifications

    Returns:
        True if successfully resumed, False otherwise
    """
    # Can only resume PAUSED agents
    if session.state != AgentState.PAUSED:
        logger.warning(
            f"Cannot resume agent {session.agent_id} - not in PAUSED state (currently {session.state.value})"
        )
        return False

    # Get pause metadata
    pause_reason = session.metadata.get("pause_reason", "Unknown")
    paused_at = session.metadata.get("paused_at")

    # Clear pause metadata
    session.metadata.pop("pause_reason", None)
    session.metadata.pop("pre_pause_state", None)
    session.metadata.pop("paused_at", None)

    # Transition to RESUMING (will go to IDLE in processor)
    session.state = AgentState.RESUMING
    await sync_agent_state(session)

    # Calculate pause duration
    pause_duration = "unknown"
    if paused_at:
        try:
            paused_time = datetime.fromisoformat(paused_at.replace("Z", "+00:00"))
            duration = datetime.now(timezone.utc) - paused_time
            pause_duration = str(duration)
        except Exception:
            pass

    # Log state change
    if hasattr(session.agent, "_narrative_logger") and session.agent._narrative_logger:
        session.agent._narrative_logger.log_agent_state_change(
            session.agent_id, "PAUSED", "RESUMING", f"Resumed after {pause_duration}"
        )

    logger.info(f"Resumed agent {session.agent_id} after pause of {pause_duration}")

    # Send notification if function provided
    if send_notification_func:
        await send_notification_func(
            "agent.resumed",
            {
                "agent_id": session.agent_id,
                "project_id": session.project_id,
                "email": make_email_address(session.agent_id, session.project_id),
                "pause_duration": pause_duration,
                "pause_reason": pause_reason,
            },
        )

    # Send resume notification mail to the agent
    resume_mail = Mail(
        from_address=get_context_manager_email(),
        to_address=make_email_address(session.agent_id, session.project_id),
        subject="Context Management Complete",
        body=f"Your context has been optimized during the pause. Reason for pause: {pause_reason}. You may now continue with your tasks.",
        priority=MessagePriority.NORMAL,
    )
    mailbox = get_mailbox()
    result = mailbox.send_mail(resume_mail)

    if isinstance(result, MailSuccess):
        logger.info(f"Sent resume notification to {session.agent_id}")
    else:
        logger.warning(
            f"Failed to send resume notification to {session.agent_id}: {result.message if hasattr(result, 'message') else 'Unknown error'}"
        )

    return True


def should_wake_agent(session: AgentSession) -> tuple[bool, str]:
    """Check if agent should be woken up.

    Args:
        session: Agent session to check

    Returns:
        Tuple of (should_wake, reason)
    """
    session.metadata.get("email", "")

    # Don't wake agents that have completed their purpose
    if session.is_complete:
        return False, f"Agent is complete ({session.completion_reason})"

    # Don't wake paused agents
    if session.state == AgentState.PAUSED:
        return False, "Agent is PAUSED"

    # Only wake IDLE agents
    if session.state != AgentState.IDLE:
        return False, f"Agent is not IDLE (state={session.state.value})"

    return True, "Agent is IDLE and can be woken"


async def get_wake_prompts(session: AgentSession) -> tuple[str, str]:
    """Get wake and continuation prompts based on model.

    Automatically calls check_mail and includes results in wake prompt.

    Args:
        session: Agent session

    Returns:
        Tuple of (wake_prompt, continuation_prompt)
    """
    # Check if model needs continuation markers
    model_name = None
    if (
        session.agent
        and session.agent.config
        and hasattr(session.agent.config, "model_name")
    ):
        model_name = session.agent.config.model_name

    # Determine continuation prompt based on model quirks
    uses_empty = model_name and has_quirk(model_name, "uses_empty_for_continuation")
    continuation_prompt = "" if uses_empty else "~~__ SYSTEM: CONTINUE_REQUESTED __~~"

    # Get agent's email address
    email_address = session.metadata.get("email", "")
    if not email_address:
        # Fallback to basic wake prompt if no email
        return "You have mail", continuation_prompt

    # Automatically check mail for the agent
    try:
        mailbox = get_mailbox()
        # Run synchronous check_mail in thread pool to avoid blocking event loop
        loop = asyncio.get_event_loop()
        messages = await loop.run_in_executor(None, mailbox.check_mail, email_address)

        if not messages:
            # No mail found - this shouldn't happen since we're waking on mail
            logger.warning(f"Wake called but no unread mail for {email_address}")
            return "You have mail (but mailbox appears empty)", continuation_prompt

        # Use enhancement from session if available
        enhancement = session.enhancement
        logger.info(f"Wake prompt enhancement available: {enhancement is not None}")

        # Format the mail results like check_mail tool would
        formatted_messages = []
        for mail in messages[:10]:  # Limit to 10 like check_mail default
            message_info = {
                "message_id": mail.message_id,
                "from": mail.from_address,
                "to": mail.to_address,
                "subject": mail.subject,
                "body": str(mail.body),
                "timestamp": mail.timestamp.isoformat() if mail.timestamp else None,
                "priority": mail.priority.value if mail.priority else "NORMAL",
                "status": mail.status.value if mail.status else "UNREAD",
                "reply_to": mail.reply_to,
                "in_reply_to": mail.in_reply_to,
            }

            # Enhance individual messages if enhancement available
            if enhancement:
                message_info = enhancement.enhance_mail_message(message_info)

            formatted_messages.append(message_info)

        # Create wake prompt with mail results
        base_wake_prompt = f"""You have mail - here are your unread messages:

{json.dumps(formatted_messages, indent=2)}

Total unread messages: {len(messages)}"""

        # Let enhancement modify the wake prompt if available
        if enhancement:
            wake_prompt = enhancement.enhance_wake_prompt(
                formatted_messages, base_wake_prompt
            )
        else:
            wake_prompt = base_wake_prompt

        logger.info(
            f"Wake prompt includes {len(formatted_messages)} messages for {email_address}"
        )

        return wake_prompt, continuation_prompt

    except Exception as e:
        logger.error(f"Failed to check mail during wake: {e}")
        # Fallback to basic prompt on error
        return "You have mail", continuation_prompt


async def process_wake_iteration(
    session: AgentSession,
    wake_prompt: str,
    iteration: int,
) -> tuple[bool, str]:
    """Process a single wake iteration.

    Args:
        session: Agent session
        wake_prompt: Prompt to send to agent
        iteration: Current iteration number

    Returns:
        Tuple of (should_continue, next_prompt)
    """
    email_address = session.metadata.get("email", "")

    if hasattr(session.agent, "_narrative_logger") and session.agent._narrative_logger:
        session.agent._narrative_logger.log_agent_thinking(
            session.agent_id, f"Processing wake prompt: {wake_prompt}"
        )

    try:
        # Process the wake prompt
        result = await session.agent.process_message(wake_prompt)

        # Log agent's internal monologue
        if result:
            monologue = result.get("response", str(result))
            if (
                hasattr(session.agent, "_narrative_logger")
                and session.agent._narrative_logger
            ):
                session.agent._narrative_logger.log_agent_monologue(
                    session.agent_id,
                    monologue,
                )

        # Check if agent decided to stop
        if result and isinstance(result, dict):
            finish_reason = result.get("finish_reason", "")
            agent_state = result.get("agent_state", "WAIT_FOR_MAIL")

            # Only go idle if finish_reason is 'stop' AND agent didn't say CONTINUE
            if finish_reason == "stop" and agent_state == "WAIT_FOR_MAIL":
                # Agent has finished processing
                session.state = AgentState.IDLE
                await sync_agent_state(session)

                # Check context policy when going idle
                await check_context_policy(session)

                # Save journal if we have an MBrain enhancement
                await _save_mbrain_journal_if_present(session)

                if (
                    hasattr(session.agent, "_narrative_logger")
                    and session.agent._narrative_logger
                ):
                    session.agent._narrative_logger.log_agent_state_change(
                        session.agent_id,
                        "ACTIVE",
                        "IDLE",
                        "Finished processing - waiting for mail",
                    )
                    session.agent._narrative_logger.log_agent_sleeping(
                        session.agent_id,
                        "No more mail to process. I'll wait for new mail to arrive.",
                    )
                logger.info(f"Agent '{email_address}' returned to IDLE state")
                return False, ""  # Stop processing

            elif agent_state == "CONTINUE":
                # Agent wants to continue
                logger.info(
                    f"Agent '{email_address}' wants to CONTINUE (iteration {iteration})"
                )
                if (
                    hasattr(session.agent, "_narrative_logger")
                    and session.agent._narrative_logger
                ):
                    session.agent._narrative_logger.log_agent_state_change(
                        session.agent_id,
                        "ACTIVE",
                        "ACTIVE",
                        f"Continuing to process (iteration {iteration + 1})",
                    )
                return True, "continuation"  # Continue with continuation prompt

            else:
                # No explicit CONTINUE but finish_reason isn't 'stop'
                logger.info(
                    f"Agent '{email_address}' staying ACTIVE (finish_reason={finish_reason})"
                )
                # Default to IDLE to avoid infinite loops
                session.state = AgentState.IDLE
                await sync_agent_state(session)

                # Check context policy when going idle
                await check_context_policy(session)

                # Save journal if we have an MBrain enhancement
                await _save_mbrain_journal_if_present(session)

                if (
                    hasattr(session.agent, "_narrative_logger")
                    and session.agent._narrative_logger
                ):
                    session.agent._narrative_logger.log_agent_state_change(
                        session.agent_id,
                        "ACTIVE",
                        "IDLE",
                        "No explicit state, defaulting to IDLE",
                    )
                    session.agent._narrative_logger.log_agent_sleeping(
                        session.agent_id,
                        "Finished current processing. Waiting for new mail.",
                    )
                return False, ""
        else:
            # No result or not a dict - go idle
            session.state = AgentState.IDLE
            await sync_agent_state(session)

            # Check context policy when going idle
            await check_context_policy(session)

            if (
                hasattr(session.agent, "_narrative_logger")
                and session.agent._narrative_logger
            ):
                session.agent._narrative_logger.log_agent_state_change(
                    session.agent_id,
                    "ACTIVE",
                    "IDLE",
                    "No valid result - going idle",
                )
            return False, ""

    except Exception as e:
        logger.error(f"Error in wake iteration {iteration} for '{email_address}': {e}")
        if (
            hasattr(session.agent, "_narrative_logger")
            and session.agent._narrative_logger
        ):
            session.agent._narrative_logger.log_error(
                session.agent_id,
                f"Failed to process wake prompt (iteration {iteration}): {e}",
            )
        # On error, return to IDLE
        session.state = AgentState.IDLE
        await sync_agent_state(session)

        # Check context policy when going idle
        await check_context_policy(session)

        if (
            hasattr(session.agent, "_narrative_logger")
            and session.agent._narrative_logger
        ):
            session.agent._narrative_logger.log_agent_state_change(
                session.agent_id,
                "ACTIVE",
                "IDLE",
                "Error occurred - returning to idle",
            )
        return False, ""


async def check_context_policy(session: AgentSession) -> None:
    """
    Check if an agent's context should be reset based on its policy.

    Args:
        session: The agent session to check
    """
    context = session.context

    # Get context management config from metadata
    context_mgmt = context.get_metadata("context_management")
    if not context_mgmt:
        return

    strategy = context_mgmt.get("strategy", "normal")
    params = context_mgmt.get("parameters", {})

    # Check based on strategy
    should_reset = False
    reason = ""

    if strategy == "entries":
        max_entries = params.get("max_entries")
        if max_entries:
            message_count = len(context.get_conversation_history())
            if message_count > max_entries:
                should_reset = True
                reason = f"Max entries exceeded ({message_count} > {max_entries})"

    elif strategy == "timed":
        max_age_str = params.get("max_age")
        if max_age_str:
            # Parse duration string (e.g., "2m", "1h", "7d")
            import re

            match = re.match(r"(\d+)([mhd])", max_age_str)
            if match:
                value = int(match.group(1))
                unit = match.group(2)

                if unit == "m":
                    max_age = timedelta(minutes=value)
                elif unit == "h":
                    max_age = timedelta(hours=value)
                elif unit == "d":
                    max_age = timedelta(days=value)
                else:
                    max_age = timedelta(minutes=5)  # Default fallback

                created_at = context.get_metadata("created_at")
                if created_at:
                    if isinstance(created_at, str):
                        created_at = datetime.fromisoformat(
                            created_at.replace("Z", "+00:00")
                        )
                    age = datetime.now(timezone.utc) - created_at
                    if age > max_age:
                        should_reset = True
                        reason = f"Max age exceeded ({age} > {max_age})"

    elif strategy == "tokens":
        max_tokens = params.get("max_tokens")
        if max_tokens:
            # Get model info from agent config
            model_name = None
            if hasattr(session.agent, "config") and hasattr(
                session.agent.config, "model_name"
            ):
                model_name = session.agent.config.model_name

            if model_name:
                from mind_swarm.agent.memory.context_size_manager import (
                    get_context_size_manager,
                )

                size_manager = get_context_size_manager()
                # Create a UnifiedContext wrapper for compatibility
                from mind_swarm.agent.memory.unified_context import (
                    Message,
                    UnifiedContext,
                )

                # Convert messages to proper Message type
                messages = []
                for msg in context.get_conversation_history():
                    messages.append(
                        Message(
                            role=msg.get("role", "user"),
                            content=msg.get("content", ""),
                            id=msg.get("id"),
                            metadata=msg.get("metadata"),
                        )
                    )

                unified_context = UnifiedContext(
                    agent_id=session.agent_id,
                    project_id=getattr(context, "project_id", "unknown"),
                    messages=messages,
                )

                size_info = size_manager.get_context_size_info(
                    unified_context, model_name
                )

                if size_info.estimated_tokens > max_tokens:
                    should_reset = True
                    reason = f"Token limit exceeded ({size_info.estimated_tokens} > {max_tokens})"
            else:
                logger.warning(
                    f"No model name available for agent {session.agent_id}, cannot check token limit"
                )

    elif strategy == "automatic":
        # Automatic strategy - request context compaction from context_manager
        compact_at = params.get("compact_at", 0.8)  # Default 80% threshold

        # Get model info and check usage
        model_name = None
        if hasattr(session.agent, "config") and hasattr(
            session.agent.config, "model_name"
        ):
            model_name = session.agent.config.model_name

        if model_name:
            from mind_swarm.agent.memory.context_size_manager import (
                get_context_size_manager,
            )
            from mind_swarm.agent.memory.unified_context import Message, UnifiedContext

            size_manager = get_context_size_manager()

            # Convert messages for size calculation
            messages = []
            for msg in context.get_conversation_history():
                messages.append(
                    Message(
                        role=msg.get("role", "user"),
                        content=msg.get("content", ""),
                        id=msg.get("id"),
                        metadata=msg.get("metadata"),
                    )
                )

            unified_context = UnifiedContext(
                agent_id=session.agent_id,
                project_id=getattr(context, "project_id", "unknown"),
                messages=messages,
            )

            size_info = size_manager.get_context_size_info(unified_context, model_name)

            # Check if we're approaching the threshold
            if size_info.usage_percentage and size_info.usage_percentage >= (
                compact_at * 100
            ):
                # Send mail to context_manager requesting compaction
                from mind_swarm.communication.mailbox import get_mailbox

                try:
                    mailbox = get_mailbox()

                    # Get agent's email for the request
                    agent_email = f"{session.agent_id}@{getattr(context, 'project_id', 'system')}.local.mind_swarm.ai"

                    # Send request to context manager
                    from mind_swarm.communication.mailbox import Mail

                    mail = Mail(
                        from_address=agent_email,
                        to_address=get_context_manager_email(),
                        subject="Context compaction needed",
                        body=f"Agent {session.agent_id} is at {size_info.usage_percentage:.1f}% context capacity ({size_info.estimated_tokens}/{size_info.model_context_limit} tokens). Please compact the context.",
                        metadata={
                            "request_type": "context_compaction",
                            "agent_id": session.agent_id,
                            "project_id": getattr(context, "project_id", "unknown"),
                            "usage_percentage": size_info.usage_percentage,
                            "preserve_recent": params.get("preserve_recent", 10),
                        },
                    )

                    # Offload synchronous send_mail to avoid blocking event loop
                    await asyncio.to_thread(mailbox.send_mail, mail)

                    logger.info(
                        f"Sent context compaction request for {session.agent_id} at {size_info.usage_percentage:.1f}% capacity",
                        extra={
                            "agent_id": session.agent_id,
                            "usage_percentage": size_info.usage_percentage,
                        },
                    )

                    # Log to narrative
                    if (
                        hasattr(session.agent, "_narrative_logger")
                        and session.agent._narrative_logger
                    ):
                        session.agent._narrative_logger.log_agent_thinking(
                            session.agent_id,
                            f"Requesting context compaction - currently at {size_info.usage_percentage:.1f}% capacity.",
                        )

                except Exception as e:
                    logger.error(f"Failed to send context compaction request: {e}")
        else:
            logger.warning(
                f"No model name available for agent {session.agent_id}, cannot check automatic threshold"
            )

    # Perform reset if needed
    if should_reset:
        logger.info(
            f"Resetting context for {session.agent_id} based on {strategy} strategy",
            extra={
                "agent_id": session.agent_id,
                "strategy": strategy,
                "reason": reason,
            },
        )

        # Log to narrative
        if (
            hasattr(session.agent, "_narrative_logger")
            and session.agent._narrative_logger
        ):
            session.agent._narrative_logger.log_agent_thinking(
                session.agent_id,
                f"Context reset triggered: {strategy} strategy - {reason}.",
            )

        # Clear messages and update metadata
        context.clear_messages()
        context.set_metadata("reset_count", context.get_metadata("reset_count", 0) + 1)
        context.set_metadata("last_reset", datetime.now(timezone.utc).isoformat())
        context.set_metadata("created_at", datetime.now(timezone.utc))


def check_and_wake_agent_if_mail_exists(email_address: str) -> None:
    """
    Check if agent has unread mail and wake them if they do.

    This helper prevents race conditions where mail arrives just as
    an agent is transitioning to IDLE state.

    Args:
        email_address: The agent's email address
    """
    mailbox = get_mailbox()
    unread_count = mailbox.get_unread_count(email_address)
    logger.info(
        f"[RACE_CHECK] Checking unread mail for '{email_address}': unread_count={unread_count}"
    )

    if mailbox.has_unread_mail(email_address):
        logger.info(
            f"[RACE_CHECK] Agent '{email_address}' has {unread_count} unread mail - waking immediately"
        )

        # Create wake task - no pending tracking needed since we check agent state
        async def wake_task() -> None:
            logger.info(f"[RACE_CHECK] Executing wake for '{email_address}'")
            # Get the agent manager and wake the agent
            from mind_swarm.services.agents.agent_manager import get_agent_manager

            agent_manager = get_agent_manager()
            if agent_manager:
                await agent_manager._wake_agent_if_idle(email_address)
                logger.info(f"[RACE_CHECK] Wake completed for '{email_address}'")
            else:
                logger.error(
                    f"[RACE_CHECK] No agent manager available to wake '{email_address}'"
                )

        asyncio.create_task(wake_task())
    else:
        logger.info(f"[RACE_CHECK] No unread mail for '{email_address}' - not waking")
