"""
Tests for the core communication system.
"""

import pytest
from datetime import datetime, timezone

from mindswarm.core.communication import (
    Mail,
    MessagePriority,
    MessageStatus,
    get_mailbox,
    reset_mailbox,
    make_email_address,
    parse_email_address,
    validate_email_address,
    MailSuccess,
    MailError,
    MailErrorType,
)


class TestMail:
    """Test the Mail dataclass."""
    
    def test_mail_creation(self):
        """Test creating a mail message."""
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="agent-2@project.local.mindswarm.ltngt.ai",
            subject="Test Message",
            body="Hello, this is a test."
        )
        
        assert mail.from_address == "agent-1@project.local.mindswarm.ltngt.ai"
        assert mail.to_address == "agent-2@project.local.mindswarm.ltngt.ai"
        assert mail.subject == "Test Message"
        assert mail.body == "Hello, this is a test."
        assert mail.priority == MessagePriority.NORMAL
        assert mail.status == MessageStatus.UNREAD
        assert mail.message_id.startswith("<") and mail.message_id.endswith(">")
        
    def test_mail_to_dict(self):
        """Test converting mail to dictionary."""
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="agent-2@project.local.mindswarm.ltngt.ai",
            subject="Test",
            body="Body"
        )
        
        data = mail.to_dict()
        assert data["from"] == "agent-1@project.local.mindswarm.ltngt.ai"
        assert data["to"] == "agent-2@project.local.mindswarm.ltngt.ai"
        assert data["subject"] == "Test"
        assert data["body"] == "Body"
        assert "message_id" in data
        assert "timestamp" in data
        
    def test_mail_from_dict(self):
        """Test creating mail from dictionary."""
        data = {
            "from": "agent-1@project.local.mindswarm.ltngt.ai",
            "to": "agent-2@project.local.mindswarm.ltngt.ai",
            "subject": "Test",
            "body": "Body",
            "priority": "high",
            "status": "read"
        }
        
        mail = Mail.from_dict(data)
        assert mail.from_address == "agent-1@project.local.mindswarm.ltngt.ai"
        assert mail.to_address == "agent-2@project.local.mindswarm.ltngt.ai"
        assert mail.subject == "Test"
        assert mail.body == "Body"
        assert mail.priority == MessagePriority.HIGH
        assert mail.status == MessageStatus.READ


class TestEmailValidation:
    """Test email validation functions."""
    
    def test_validate_email_valid(self):
        """Test validating valid email addresses."""
        valid_emails = [
            "agent-1@project.local.mindswarm.ltngt.ai",
            "ui-agent@ui_agents.local.mindswarm.ltngt.ai",
            "test123@test_project.local.mindswarm.ltngt.ai",
            "a@b.local.mindswarm.ltngt.ai",
        ]
        
        for email in valid_emails:
            assert validate_email_address(email), f"Expected {email} to be valid"
            
    def test_validate_email_invalid(self):
        """Test validating invalid email addresses."""
        invalid_emails = [
            "",
            "not-an-email",
            "@project.local.mindswarm.ltngt.ai",
            "agent@",
            "agent @project.local.mindswarm.ltngt.ai",
            "agent@project",
            "agent..test@project.local.mindswarm.ltngt.ai",
            ".agent@project.local.mindswarm.ltngt.ai",
            "agent.@project.local.mindswarm.ltngt.ai",
        ]
        
        for email in invalid_emails:
            assert not validate_email_address(email), f"Expected {email} to be invalid"
            
    def test_parse_email_address(self):
        """Test parsing email addresses."""
        agent_id, project_id = parse_email_address("agent-51@test_project.local.mindswarm.ltngt.ai")
        assert agent_id == "agent-51"
        assert project_id == "test_project"
        
        agent_id, project_id = parse_email_address("ui-agent@ui_agents.local.mindswarm.ltngt.ai")
        assert agent_id == "ui-agent"
        assert project_id == "ui_agents"
        
    def test_make_email_address(self):
        """Test creating email addresses."""
        email = make_email_address("agent-99", "my_project")
        assert email == "agent-99@my_project.local.mindswarm.ltngt.ai"


class TestMailbox:
    """Test the mailbox system."""
    
    def setup_method(self):
        """Reset mailbox before each test."""
        reset_mailbox()
        self.mailbox = get_mailbox()
        # Register test mailboxes
        self.mailbox.register_mailbox(
            "agent-1@project.local.mindswarm.ltngt.ai",
            "agent-1",
            "project"
        )
        self.mailbox.register_mailbox(
            "agent-2@project.local.mindswarm.ltngt.ai",
            "agent-2",
            "project"
        )
        
    def test_send_mail_success(self):
        """Test sending mail successfully."""
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="agent-2@project.local.mindswarm.ltngt.ai",
            subject="Test",
            body="Hello"
        )
        
        result = self.mailbox.send_mail(mail)
        assert isinstance(result, MailSuccess)
        assert result.message_id == mail.message_id
        
    def test_send_mail_invalid_recipient(self):
        """Test sending mail to invalid recipient."""
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="invalid-email",
            subject="Test",
            body="Hello"
        )
        
        result = self.mailbox.send_mail(mail)
        assert isinstance(result, MailError)
        assert result.error_type == MailErrorType.INVALID_FORMAT
        
    def test_send_mail_unregistered_recipient(self):
        """Test sending mail to unregistered recipient."""
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="unknown@project.local.mindswarm.ltngt.ai",
            subject="Test",
            body="Hello"
        )
        
        result = self.mailbox.send_mail(mail)
        assert isinstance(result, MailError)
        assert result.error_type == MailErrorType.RECIPIENT_NOT_FOUND
        
    def test_check_mail(self):
        """Test checking mail."""
        # Send a mail
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="agent-2@project.local.mindswarm.ltngt.ai",
            subject="Test",
            body="Hello"
        )
        self.mailbox.send_mail(mail)
        
        # Check mail for agent-2
        unread = self.mailbox.check_mail("agent-2@project.local.mindswarm.ltngt.ai")
        assert len(unread) == 1
        assert unread[0].subject == "Test"
        assert unread[0].body == "Hello"
        assert unread[0].status == MessageStatus.READ
        
        # Check again - should be no unread
        unread = self.mailbox.check_mail("agent-2@project.local.mindswarm.ltngt.ai")
        assert len(unread) == 0
        
    def test_has_unread_mail(self):
        """Test checking for unread mail."""
        assert not self.mailbox.has_unread_mail("agent-2@project.local.mindswarm.ltngt.ai")
        
        # Send mail
        mail = Mail(
            from_address="agent-1@project.local.mindswarm.ltngt.ai",
            to_address="agent-2@project.local.mindswarm.ltngt.ai",
            subject="Test",
            body="Hello"
        )
        self.mailbox.send_mail(mail)
        
        assert self.mailbox.has_unread_mail("agent-2@project.local.mindswarm.ltngt.ai")
        assert self.mailbox.get_unread_count("agent-2@project.local.mindswarm.ltngt.ai") == 1
        
        # Read mail
        self.mailbox.check_mail("agent-2@project.local.mindswarm.ltngt.ai")
        assert not self.mailbox.has_unread_mail("agent-2@project.local.mindswarm.ltngt.ai")
        assert self.mailbox.get_unread_count("agent-2@project.local.mindswarm.ltngt.ai") == 0