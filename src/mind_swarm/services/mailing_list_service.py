"""Mailing list service for subspaces.

This service manages mailing lists for subspaces, allowing broadcast
communication to all residents through a single email address.
"""


from mind_swarm.communication.mail_result import MailError
from mind_swarm.communication.mailbox import Mail, get_mailbox, make_email_address
from mind_swarm.core.logging import get_logger

logger = get_logger(__name__)


class MailingListService:
    """Service for managing subspace mailing lists."""

    def __init__(self) -> None:
        """Initialize the mailing list service."""
        self.mailbox = get_mailbox()
        self._mailing_lists: dict[
            str, list[str]
        ] = {}  # list_address -> member_addresses

    async def create_residents_list(
        self, subspace_name: str, initial_members: list[str]
    ) -> str:
        """Create a residents mailing list for a subspace.

        Args:
            subspace_name: Name of the subspace
            initial_members: List of agent IDs who are members

        Returns:
            The mailing list email address
        """
        # Create the mailing list address
        list_address = f"residents@{subspace_name}.local.mind-swarm.ai"

        # Convert agent IDs to full email addresses
        member_emails = [
            make_email_address(agent_id, subspace_name) for agent_id in initial_members
        ]

        # Store the member list
        self._mailing_lists[list_address] = member_emails

        # Register notification handler for this list
        # Using async lambda to properly await the handler
        async def list_mail_handler(mail: Mail) -> None:
            await self._handle_list_mail(list_address, mail)

        self.mailbox.register_notification_handler(
            list_address,
            list_mail_handler,
        )

        logger.info(
            f"Created mailing list {list_address} with {len(member_emails)} members"
        )

        return list_address

    async def _handle_list_mail(self, list_address: str, mail: Mail) -> None:
        """Handle mail sent to a mailing list by forwarding to all members.

        Args:
            list_address: The mailing list address that received the mail
            mail: The mail to forward
        """
        members = self._mailing_lists.get(list_address, [])

        if not members:
            logger.warning(f"No members found for mailing list {list_address}")
            return

        logger.info(
            f"Forwarding mail from {mail.from_address} to {len(members)} members of {list_address}"
        )

        # Forward the mail to each member
        for member_email in members:
            # Skip sending to the original sender to avoid loops
            if member_email == mail.from_address:
                continue

            # Create forwarded mail with list info
            forwarded_mail = Mail(
                to_address=member_email,
                from_address=list_address,  # Mail comes from the list
                subject=f"[{list_address}] {mail.subject}",
                body=f"From: {mail.from_address}\nVia: {list_address}\n\n{mail.body}",
                priority=mail.priority,
                # Keep original mail as parent for threading
                in_reply_to=mail.message_id if mail.message_id else None,
            )

            result = await self.mailbox.send_mail(forwarded_mail)
            if isinstance(result, MailError):
                logger.error(
                    f"Failed to forward mail to {member_email}: {result.message}"
                )

    def add_member(self, list_address: str, agent_id: str, subspace_name: str) -> bool:
        """Add a member to a mailing list.

        Args:
            list_address: The mailing list address
            agent_id: ID of the agent to add
            subspace_name: Name of the subspace

        Returns:
            True if added successfully
        """
        if list_address not in self._mailing_lists:
            logger.error(f"Mailing list {list_address} does not exist")
            return False

        member_email = make_email_address(agent_id, subspace_name)

        if member_email not in self._mailing_lists[list_address]:
            self._mailing_lists[list_address].append(member_email)
            logger.info(f"Added {member_email} to {list_address}")
            return True

        return False

    def remove_member(
        self, list_address: str, agent_id: str, subspace_name: str
    ) -> bool:
        """Remove a member from a mailing list.

        Args:
            list_address: The mailing list address
            agent_id: ID of the agent to remove
            subspace_name: Name of the subspace

        Returns:
            True if removed successfully
        """
        if list_address not in self._mailing_lists:
            logger.error(f"Mailing list {list_address} does not exist")
            return False

        member_email = make_email_address(agent_id, subspace_name)

        if member_email in self._mailing_lists[list_address]:
            self._mailing_lists[list_address].remove(member_email)
            logger.info(f"Removed {member_email} from {list_address}")
            return True

        return False

    def get_members(self, list_address: str) -> list[str]:
        """Get all members of a mailing list.

        Args:
            list_address: The mailing list address

        Returns:
            List of member email addresses
        """
        return self._mailing_lists.get(list_address, [])
