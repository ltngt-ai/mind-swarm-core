"""
Tests for the core communication system.
"""

from mind_swarm.communication import (
    Mail,
    MailError,
    MailErrorType,
    MailSuccess,
    MessagePriority,
    MessageStatus,
    get_mailbox,
    make_email_address,
    parse_email_address,
    reset_mailbox,
    validate_email_address,
)
from mind_swarm.utils.constants import get_mindswarm_domain


def get_test_domain():
    """Get the configured mindswarm domain for tests."""
    return get_mindswarm_domain()


class TestMail:
    """Test the Mail dataclass."""

    def test_mail_creation(self):
        """Test creating a mail message."""
        domain = get_test_domain()
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address=f"agent-2@project.{domain}",
            subject="Test Message",
            body="Hello, this is a test.",
        )

        assert mail.from_address == f"agent-1@project.{domain}"
        assert mail.to_address == f"agent-2@project.{domain}"
        assert mail.subject == "Test Message"
        assert mail.body == "Hello, this is a test."
        assert mail.priority == MessagePriority.NORMAL
        assert mail.status == MessageStatus.UNREAD
        assert mail.message_id.startswith("<") and mail.message_id.endswith(">")

    def test_mail_to_dict(self):
        """Test converting mail to dictionary."""
        domain = get_test_domain()
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address=f"agent-2@project.{domain}",
            subject="Test",
            body="Body",
        )

        data = mail.to_dict()
        assert data["from"] == f"agent-1@project.{domain}"
        assert data["to"] == f"agent-2@project.{domain}"
        assert data["subject"] == "Test"
        assert data["body"] == "Body"
        assert "message_id" in data
        assert "timestamp" in data

    def test_mail_from_dict(self):
        """Test creating mail from dictionary."""
        domain = get_test_domain()
        data = {
            "from": f"agent-1@project.{domain}",
            "to": f"agent-2@project.{domain}",
            "subject": "Test",
            "body": "Body",
            "priority": "high",
            "status": "read",
        }

        mail = Mail.from_dict(data)
        assert mail.from_address == f"agent-1@project.{domain}"
        assert mail.to_address == f"agent-2@project.{domain}"
        assert mail.subject == "Test"
        assert mail.body == "Body"
        assert mail.priority == MessagePriority.HIGH
        assert mail.status == MessageStatus.READ


class TestEmailValidation:
    """Test email validation functions."""

    def test_validate_email_valid(self):
        """Test validating valid email addresses."""
        domain = get_test_domain()
        valid_emails = [
            f"agent-1@project.{domain}",
            f"ui-agent@ui_agents.{domain}",
            f"test123@test_project.{domain}",
            f"a@b.{domain}",
        ]

        for email in valid_emails:
            assert validate_email_address(email), f"Expected {email} to be valid"

    def test_validate_email_invalid(self):
        """Test validating invalid email addresses."""
        invalid_emails = [
            "",
            "not-an-email",
            f"@project.{get_test_domain()}",
            "agent@",
            f"agent @project.{get_test_domain()}",
            "agent@project",
            f"agent..test@project.{get_test_domain()}",
            f".agent@project.{get_test_domain()}",
            f"agent.@project.{get_test_domain()}",
        ]

        for email in invalid_emails:
            assert not validate_email_address(email), f"Expected {email} to be invalid"

    def test_parse_email_address(self):
        """Test parsing email addresses."""
        # Test with default domain
        from mind_swarm.utils.constants import get_mindswarm_domain

        domain = get_mindswarm_domain()
        agent_id, project_id = parse_email_address(f"agent-51@test_project.{domain}")
        assert agent_id == "agent-51"
        assert project_id == "test_project"

        agent_id, project_id = parse_email_address(f"ui-agent@ui_agents.{domain}")
        assert agent_id == "ui-agent"
        assert project_id == "ui_agents"

    def test_make_email_address(self):
        """Test creating email addresses."""
        domain = get_test_domain()
        email = make_email_address("agent-99", "my_project")
        assert email == f"agent-99@my_project.{domain}"


class TestMailbox:
    """Test the mailbox system."""

    def setup_method(self):
        """Reset mailbox before each test."""
        reset_mailbox()
        self.mailbox = get_mailbox()
        # Register test mailboxes
        from mind_swarm.utils.constants import get_mindswarm_domain

        domain = get_mindswarm_domain()
        self.mailbox.register_mailbox(f"agent-1@project.{domain}", "agent-1", "project")
        self.mailbox.register_mailbox(f"agent-2@project.{domain}", "agent-2", "project")

    def test_send_mail_success(self):
        """Test sending mail successfully."""
        domain = get_test_domain()
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address=f"agent-2@project.{domain}",
            subject="Test",
            body="Hello",
        )

        result = self.mailbox.send_mail(mail)
        assert isinstance(result, MailSuccess)
        assert result.message_id == mail.message_id

    def test_send_mail_invalid_recipient(self):
        """Test sending mail to invalid recipient."""
        domain = get_test_domain()
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address="invalid-email",
            subject="Test",
            body="Hello",
        )

        result = self.mailbox.send_mail(mail)
        assert isinstance(result, MailError)
        assert result.error_type == MailErrorType.INVALID_FORMAT

    def test_send_mail_unregistered_recipient(self):
        """Test sending mail to unregistered recipient."""
        domain = get_test_domain()
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address=f"unknown@project.{domain}",
            subject="Test",
            body="Hello",
        )

        result = self.mailbox.send_mail(mail)
        assert isinstance(result, MailError)
        assert result.error_type == MailErrorType.RECIPIENT_NOT_FOUND

    def test_check_mail(self):
        """Test checking mail."""
        domain = get_test_domain()
        # Send a mail
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address=f"agent-2@project.{domain}",
            subject="Test",
            body="Hello",
        )
        self.mailbox.send_mail(mail)

        # Check mail for agent-2
        unread = self.mailbox.check_mail(f"agent-2@project.{domain}")
        assert len(unread) == 1
        assert unread[0].subject == "Test"
        assert unread[0].body == "Hello"
        assert unread[0].status == MessageStatus.READ

        # Check again - should be no unread
        unread = self.mailbox.check_mail(f"agent-2@project.{domain}")
        assert len(unread) == 0

    def test_has_unread_mail(self):
        """Test checking for unread mail."""
        domain = get_test_domain()
        assert not self.mailbox.has_unread_mail(f"agent-2@project.{domain}")

        # Send mail
        mail = Mail(
            from_address=f"agent-1@project.{domain}",
            to_address=f"agent-2@project.{domain}",
            subject="Test",
            body="Hello",
        )
        self.mailbox.send_mail(mail)

        assert self.mailbox.has_unread_mail(f"agent-2@project.{domain}")
        assert self.mailbox.get_unread_count(f"agent-2@project.{domain}") == 1

        # Read mail
        self.mailbox.check_mail(f"agent-2@project.{domain}")
        assert not self.mailbox.has_unread_mail(f"agent-2@project.{domain}")
        assert self.mailbox.get_unread_count(f"agent-2@project.{domain}") == 0
