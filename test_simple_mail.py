#!/usr/bin/env python3
"""Test simple mail sending through the system."""

from mindswarm.core.communication.mailbox import get_mailbox, Mail, MessagePriority


def test_mail_system():
    """Test the mail system basics."""
    print("Testing mail system...")
    
    # Get mailbox
    mailbox = get_mailbox()
    
    # Create test mail
    mail = Mail(
        from_address="test@example.com",
        to_address="list_projects@tools.local.mindswarm.ltngt.ai",
        subject="Test Mail",
        body="Hello World",
        priority=MessagePriority.NORMAL
    )
    
    print(f"Created mail: {mail}")
    print(f"Mail ID: {mail.message_id}")
    
    # Send mail
    result = mailbox.send_mail(mail)
    print(f"Send result: {result}")
    print(f"Result type: {type(result)}")
    
    # Check mailbox status
    print(f"Mailbox type: {type(mailbox)}")
    print(f"Mailbox methods: {[m for m in dir(mailbox) if not m.startswith('_')]}")


if __name__ == "__main__":
    test_mail_system()