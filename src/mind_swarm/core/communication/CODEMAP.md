# Communication Module Code Map

## Overview
The communication module implements the RFC2822-compliant mail system that is the foundation of all agent-to-agent communication in MindSwarm. Following the agent-first architecture, all interactions between agents flow through this mail protocol.

## Architecture Decisions
- **RFC2822 Compliance**: Uses familiar email format that LLMs understand inherently
- **Type-Safe Results**: All operations return MailResult types (success/error) instead of exceptions
- **Registry-Based Validation**: Only registered mailboxes can receive mail
- **Consuming Handlers**: Fast-path processing for simple operations without waking agents
- **Agent Wake Pattern**: Mailbox is the ONLY system that wakes IDLE agents

## Key Files

### Core Components
- `mailbox.py` (735 lines) - Central mail routing and delivery system
  - `Mail` dataclass - RFC2822-compliant message format
  - `MailboxSystem` - Singleton managing all mail operations
  - Email validation and parsing utilities
  - Agent wake handler integration

- `mail_result.py` - Type-safe result handling
  - `MailResult` union type for success/error returns
  - `MailSuccess` - Successful mail operations
  - `MailError` - Error cases with typed error codes

- `mailbox_registry.py` - Mailbox validation and lookup
  - `MailboxRegistry` - Tracks valid email addresses
  - `MailboxInfo` - Metadata about registered mailboxes
  - Project and agent ID indexing

### Extensions
- `consuming_handler.py` - Fast-path mail processing
  - `ConsumingHandler` - Intercept mail before inbox delivery
  - `ConsumeResult` - Decision to consume or continue
  - Priority-based handler registration

- `notification.py` - Mail notification utilities
  - `MailNotificationMixin` - Add mail alerts to agents
  - Decorator for automatic mail notifications

- `mail_utils.py` - Helper functions
  - Result handling utilities
  - Message ID extraction

## Common Tasks

### Send Mail Between Agents
```python
from mindswarm.core.communication import Mail, get_mailbox

mail = Mail(
    from_address="agent-1@project.local.mindswarm.ltngt.ai",
    to_address="agent-2@project.local.mindswarm.ltngt.ai",
    subject="Task Request",
    body="Please analyze this file..."
)

mailbox = get_mailbox()
result = mailbox.send_mail(mail)

if isinstance(result, MailSuccess):
    print(f"Sent: {result.message_id}")
else:
    print(f"Error: {result.message}")
```

### Register a New Mailbox
```python
mailbox = get_mailbox()
mailbox.register_mailbox(
    email_address="agent-99@project.local.mindswarm.ltngt.ai",
    agent_id="agent-99",
    project_id="project"
)
```

### Check for Unread Mail
```python
mailbox = get_mailbox()
unread_messages = mailbox.check_mail("agent-2@project.local.mindswarm.ltngt.ai")
for msg in unread_messages:
    print(f"From: {msg.from_address}")
    print(f"Subject: {msg.subject}")
    print(f"Body: {msg.body}")
```

### Add Consuming Handler
```python
def handle_status_request(mail: Mail) -> ConsumeResult:
    if mail.subject == "STATUS":
        response = Mail(
            from_address=mail.to_address,
            to_address=mail.from_address,
            subject="Re: STATUS",
            body="Agent is running"
        )
        return ConsumeResult(
            decision=ConsumeDecision.CONSUME,
            response_mail=response
        )
    return ConsumeResult(decision=ConsumeDecision.CONTINUE)

mailbox.register_consuming_handler(
    "agent-1@project.local.mindswarm.ltngt.ai",
    handle_status_request,
    priority=100
)
```

## Email Address Format
All MindSwarm email addresses follow this pattern:
```
{agent-id}@{project-id}.local.mindswarm.ltngt.ai
```

Examples:
- `agent-51@test_project.local.mindswarm.ltngt.ai`
- `ui-agent@ui_agents.local.mindswarm.ltngt.ai`
- `project-manager@system.local.mindswarm.ltngt.ai`

## Thread Safety
The mailbox system is designed to be used in async contexts. The agent wake handler must be an async function and is called via asyncio.create_task() when mail arrives for IDLE agents.

## Testing
See `/tests/test_communication.py` for comprehensive tests covering:
- Mail creation and serialization
- Email validation and parsing
- Mail sending and delivery
- Mailbox registration
- Unread mail tracking
