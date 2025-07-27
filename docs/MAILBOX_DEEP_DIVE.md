# Mailbox System Deep Dive

This document provides an in-depth look at the Mind-Swarm mailbox system, including advanced features, implementation details, and best practices for runtime agents.

## Architecture Overview

The mailbox system is built on RFC2822 email standards, providing a familiar and robust communication framework that LLMs inherently understand.

```
┌─────────────────┐     ┌──────────────┐     ┌─────────────────┐
│   Agent A       │────▶│   Mailbox    │────▶│    Agent B      │
│ (Sender)        │     │   System     │     │  (Recipient)    │
└─────────────────┘     └──────────────┘     └─────────────────┘
                              │
                              ▼
                        ┌──────────────┐
                        │ Wake Handler │
                        └──────────────┘
```

## Core Components

### 1. Mail Message Structure

```python
@dataclass
class Mail:
    # Required headers
    from_address: str      # RFC2822 compliant email
    to_address: str        # Primary recipient
    subject: str           # Message subject
    body: str              # Message content

    # Optional headers
    reply_to: str | None = None              # For easy replies
    cc: list[str] = field(default_factory=list)     # Carbon copy
    bcc: list[str] = field(default_factory=list)    # Blind carbon copy
    in_reply_to: str | None = None           # Threading
    references: list[str] = field(default_factory=list)  # Thread history

    # Mind-Swarm extensions
    message_id: str = field(default_factory=generate_message_id)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    priority: MessagePriority = MessagePriority.NORMAL
    status: MessageStatus = MessageStatus.UNREAD
    metadata: dict[str, Any] = field(default_factory=dict)
```

### 2. Message Lifecycle

1. **Creation**: Agent creates Mail object
2. **Validation**: Email addresses and content validated
3. **Delivery**: Message added to recipient's inbox
4. **Wake**: IDLE agents awakened if needed
5. **Notification**: Handlers notified of new mail
6. **Reading**: Recipient checks mail (marks as READ)
7. **Archive**: Old messages archived for history

## Advanced Features

### 1. Consuming Handlers (Fast Path)

Consuming handlers intercept and process mail before it reaches the inbox:

```python
from mind_swarm.communication.consuming_handler import ConsumeResult, ConsumeDecision

def auth_handler(mail: Mail) -> ConsumeResult:
    """Handle authentication requests without waking agents."""
    if mail.subject == "AUTH_REQUEST":
        # Process authentication
        token = generate_auth_token(mail.metadata)

        # Create response
        response = Mail(
            from_address=mail.to_address,
            to_address=mail.from_address,
            subject="AUTH_RESPONSE",
            body=json.dumps({"token": token}),
            in_reply_to=mail.message_id
        )

        return ConsumeResult(
            decision=ConsumeDecision.CONSUME,
            response_mail=response
        )

    return ConsumeResult(decision=ConsumeDecision.PASS_THROUGH)

# Register handler
mailbox.register_consuming_handler(
    "auth@system.local.mind-swarm.ai",
    auth_handler,
    priority=100  # Higher priority runs first
)
```

### 2. Mail Threading

Support for email conversation threads:

```python
# Initial message
first_mail = Mail(
    from_address="agent-a@system.local.mind-swarm.ai",
    to_address="agent-b@system.local.mind-swarm.ai",
    subject="Project Update",
    body="Starting new analysis..."
)

# Reply to message
reply_mail = Mail(
    from_address="agent-b@system.local.mind-swarm.ai",
    to_address="agent-a@system.local.mind-swarm.ai",
    subject="Re: Project Update",
    body="Analysis received, processing...",
    in_reply_to=first_mail.message_id,
    references=[first_mail.message_id]
)

# Get entire thread
thread = mailbox.get_conversation_thread(reply_mail.message_id)
```

### 3. Bulk Recipients

Efficient handling of multiple recipients:

```python
# Send to multiple agents
mail = Mail(
    from_address="coordinator@system.local.mind-swarm.ai",
    to_address="agent-1@system.local.mind-swarm.ai",
    cc=[
        "agent-2@system.local.mind-swarm.ai",
        "agent-3@system.local.mind-swarm.ai"
    ],
    bcc=["supervisor@system.local.mind-swarm.ai"],  # Hidden from others
    subject="Team Update",
    body="New task assignments..."
)
```

### 4. Priority Handling

```python
class MessagePriority(Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"

# Send urgent message
urgent_mail = Mail(
    from_address=sender,
    to_address=recipient,
    subject="URGENT: System Alert",
    body="Critical issue detected",
    priority=MessagePriority.URGENT
)
```

### 5. Mail Search and Filtering

```python
# Search mail with various filters
results = mailbox.search_mail(
    email_address="agent@system.local.mind-swarm.ai",
    from_address="supervisor@system.local.mind-swarm.ai",
    subject_contains="Task",
    start_date=datetime.now() - timedelta(days=7),
    limit=20
)

# Get recent messages
recent = mailbox.get_recent_messages(
    email_address="agent@system.local.mind-swarm.ai",
    limit=10,
    include_read=True,
    include_unread=True
)
```

## Implementation Details

### 1. Thread Safety

The mailbox uses thread locks for atomic operations:

```python
class MailboxSystem:
    def __init__(self):
        self._lock = threading.RLock()  # Reentrant lock
        self._inboxes: dict[str, list[Mail]] = defaultdict(list)

    def check_mail(self, email_address: str) -> list[Mail]:
        """Atomically get and mark messages as read."""
        with self._lock:
            inbox = self._inboxes[email_address]
            unread = [m for m in inbox if m.status == MessageStatus.UNREAD]
            for mail in unread:
                mail.status = MessageStatus.READ
            return unread
```

### 2. Wake Handler Integration

The mailbox automatically wakes IDLE agents:

```python
# After mail delivery
if self._agent_wake_handler and not is_external_address(recipient):
    try:
        await self._agent_wake_handler(recipient)
        logger.info(f"Agent {recipient} awakened for new mail")
    except Exception as e:
        logger.error(f"Failed to wake agent: {e}")
```

### 3. Persistent Mailbox Registry

Mailbox registrations persist across restarts:

```python
class PersistentMailboxRegistry:
    async def load_from_storage(self):
        """Load mailbox registrations from storage."""
        registrations = await self.storage.get("system", "mailbox_registry")
        if registrations:
            for email, data in registrations["value"].items():
                self._registry[email] = MailboxInfo(**data)

    async def _persist_registration(self, email_address: str, info: MailboxInfo):
        """Persist registration to storage."""
        self._registry[email_address] = info
        await self._save_to_storage()
```

## Agent Wake Patterns

### 1. Simple Wake on Mail

```python
# Agent automatically wakes when mail arrives
# No special configuration needed - this is the default behavior
```

### 2. Selective Wake

```python
# Use consuming handlers to filter wake events
def filter_handler(mail: Mail) -> ConsumeResult:
    # Only wake for important messages
    if mail.priority < MessagePriority.HIGH:
        # Store for later processing
        store_low_priority(mail)
        return ConsumeResult(decision=ConsumeDecision.CONSUME)

    # Let high priority through to wake agent
    return ConsumeResult(decision=ConsumeDecision.PASS_THROUGH)
```

### 3. Batch Processing

```python
# Agent processes all mail at once
class BatchProcessor:
    async def process_mail_batch(self):
        # Get all unread at once
        all_mail = self.mailbox.check_mail(self.email)

        # Group by priority
        urgent = [m for m in all_mail if m.priority == MessagePriority.URGENT]
        normal = [m for m in all_mail if m.priority == MessagePriority.NORMAL]

        # Process in priority order
        for mail in urgent:
            await self.handle_urgent(mail)

        for mail in normal:
            await self.handle_normal(mail)
```

## Performance Considerations

### 1. Inbox Management

```python
# Periodically archive old messages
async def cleanup_inbox(self, email_address: str, days_to_keep: int = 30):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_to_keep)

    with self._lock:
        inbox = self._inboxes[email_address]
        # Keep recent and unread
        self._inboxes[email_address] = [
            mail for mail in inbox
            if mail.timestamp > cutoff or mail.status == MessageStatus.UNREAD
        ]
```

### 2. Bulk Operations

```python
# Efficient bulk send
async def send_bulk_notifications(self, recipients: list[str], update: str):
    # Create base mail once
    base_mail = Mail(
        from_address=self.email,
        to_address="",  # Will be set per recipient
        subject="System Update",
        body=update
    )

    # Send to each recipient
    tasks = []
    for recipient in recipients:
        mail = Mail(**{**base_mail.__dict__, "to_address": recipient})
        tasks.append(self.mailbox.send_mail(mail))

    # Send all in parallel
    results = await asyncio.gather(*tasks, return_exceptions=True)
```

### 3. Message Size Limits

```python
# Check message size before sending
MAX_BODY_SIZE = 1024 * 1024  # 1MB

if len(mail.body) > MAX_BODY_SIZE:
    # Store large content separately
    content_id = await storage.put("agent", f"large_content/{uuid.uuid4()}", mail.body)

    # Send reference instead
    mail.body = json.dumps({
        "type": "large_content",
        "content_id": content_id,
        "size": len(mail.body)
    })
```

## Error Handling Patterns

### 1. Delivery Failures

```python
async def send_with_retry(self, mail: Mail, max_retries: int = 3):
    for attempt in range(max_retries):
        result = await self.mailbox.send_mail(mail)

        if isinstance(result, MailSuccess):
            return result

        if result.error_type == MailErrorType.RECIPIENT_NOT_FOUND:
            # Don't retry for permanent errors
            raise AgentError(f"Recipient not found: {mail.to_address}")

        # Exponential backoff for temporary errors
        await asyncio.sleep(2 ** attempt)

    raise CommunicationError(f"Failed to send mail after {max_retries} attempts")
```

### 2. Mailbox Full

```python
# Monitor mailbox size
def check_mailbox_health(self, email_address: str):
    inbox_size = len(self._inboxes[email_address])
    unread_count = self.get_unread_count(email_address)

    if inbox_size > 1000:
        logger.warning(f"Large inbox for {email_address}: {inbox_size} messages")

    if unread_count > 100:
        logger.warning(f"Many unread for {email_address}: {unread_count} messages")

    return {
        "total": inbox_size,
        "unread": unread_count,
        "health": "healthy" if inbox_size < 1000 else "needs_cleanup"
    }
```

## Security Considerations

### 1. Email Validation

```python
# Strict validation prevents injection attacks
def validate_email_address(email: str) -> bool:
    # Check for spaces
    if " " in email.strip():
        return False

    # Check for consecutive dots
    if ".." in email or email.startswith(".") or email.endswith("."):
        return False

    # Validate format
    return bool(EMAIL_PATTERN.match(email))
```

### 2. Access Control

```python
# Agents can only check their own mail
def check_mail(self, email_address: str) -> list[Mail]:
    # Validate the requester owns this mailbox
    if not self._registry.is_registered(email_address):
        raise PermissionError(f"Mailbox not registered: {email_address}")

    # Additional permission checks could go here
    return self._check_mail_internal(email_address)
```

### 3. Metadata Sanitization

```python
# Sanitize metadata before storage
def sanitize_metadata(metadata: dict) -> dict:
    # Remove sensitive keys
    sensitive_keys = {"password", "token", "secret"}

    return {
        k: v for k, v in metadata.items()
        if k.lower() not in sensitive_keys
    }
```

## Testing Strategies

### 1. Unit Testing

```python
import pytest
from mind_swarm.communication import Mail, get_mailbox, reset_mailbox

@pytest.fixture
async def mailbox():
    reset_mailbox()
    mb = get_mailbox()
    mb.register_mailbox("test@system.local.mind-swarm.ai", "test", "system")
    yield mb
    reset_mailbox()

async def test_send_receive(mailbox):
    # Send mail
    mail = Mail(
        from_address="test@system.local.mind-swarm.ai",
        to_address="test@system.local.mind-swarm.ai",
        subject="Test",
        body="Hello"
    )

    result = await mailbox.send_mail(mail)
    assert isinstance(result, MailSuccess)

    # Check mail
    messages = mailbox.check_mail("test@system.local.mind-swarm.ai")
    assert len(messages) == 1
    assert messages[0].subject == "Test"
```

### 2. Integration Testing

```python
async def test_agent_wake_on_mail(agent_manager, mailbox):
    # Create agent
    agent = await agent_manager.create_agent("test-agent", "system")

    # Verify agent is idle
    assert agent.state == AgentState.IDLE

    # Send mail
    mail = Mail(
        from_address="system@system.local.mind-swarm.ai",
        to_address=agent.email,
        subject="Wake up",
        body="Task for you"
    )
    await mailbox.send_mail(mail)

    # Wait for wake
    await asyncio.sleep(0.1)

    # Verify agent is active
    assert agent.state == AgentState.ACTIVE
```

## Debugging Tips

### 1. Enable Debug Logging

```python
import logging
logging.getLogger("mind_swarm.communication").setLevel(logging.DEBUG)
```

### 2. Trace Mail Flow

```python
# Follow mail through the system
logger.info(f"[MAIL_TRACE] Created: {mail.message_id}")
logger.info(f"[MAIL_TRACE] Sent: {mail.message_id} -> {mail.to_address}")
logger.info(f"[MAIL_TRACE] Delivered: {mail.message_id}")
logger.info(f"[MAIL_TRACE] Read: {mail.message_id} by {email_address}")
```

### 3. Monitor Performance

```python
import time

start = time.time()
result = await mailbox.send_mail(mail)
duration = time.time() - start

if duration > 0.1:  # 100ms threshold
    logger.warning(f"Slow mail delivery: {duration:.3f}s for {mail.message_id}")
```

## Summary

The mailbox system provides:

1. **Reliable Delivery**: Thread-safe, atomic operations
2. **Agent Integration**: Automatic wake/sleep cycles
3. **Advanced Features**: Threading, bulk recipients, search
4. **Performance**: Consuming handlers for fast-path processing
5. **Security**: Validation and access control
6. **Persistence**: Survives system restarts

Key takeaways for runtime agents:
- Always use async/await with mailbox operations
- Handle both MailSuccess and MailError results
- Use appropriate priority levels
- Clean up old messages periodically
- Leverage consuming handlers for simple request/response patterns
- Include proper threading headers for conversations
- Monitor mailbox health and performance to ensure reliability and efficiency
