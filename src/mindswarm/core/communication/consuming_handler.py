"""
Consuming notification handlers for the mailbox system.

These handlers can intercept and consume mail before it reaches the agent's inbox,
allowing for fast-path processing of simple operations.
"""

from typing import Callable, Optional, Dict, Any, TYPE_CHECKING, List, Tuple
from dataclasses import dataclass
from enum import Enum
import logging

from .mail_result import MailResult, MailSuccess, MailError

if TYPE_CHECKING:
    from .mailbox import Mail

logger = logging.getLogger(__name__)


class ConsumeDecision(Enum):
    """Decision on whether to consume a mail message."""
    CONSUME = "consume"      # Handler processed the mail, don't deliver to inbox
    CONTINUE = "continue"    # Handler saw the mail but wants normal delivery
    

@dataclass
class ConsumeResult:
    """Result of a consuming handler."""
    decision: ConsumeDecision
    response_mail: Optional[Any] = None  # Optional response to send back (Mail object)
    metadata: Optional[Dict[str, Any]] = None  # Optional metadata for logging


# Type alias for consuming handler function
# Using Any here to avoid circular import
ConsumingHandler = Callable[[Any], ConsumeResult]


class ConsumingHandlerRegistry:
    """Registry for consuming notification handlers."""
    
    def __init__(self):
        # Maps email address to list of (priority, handler) tuples (in priority order)
        self._handlers: Dict[str, List[Tuple[int, ConsumingHandler]]] = {}
        
    def register(self, email_address: str, handler: ConsumingHandler, priority: int = 0) -> None:
        """Register a consuming handler for an email address.
        
        Args:
            email_address: The email address to intercept mail for
            handler: The consuming handler function
            priority: Handler priority (higher runs first)
        """
        if email_address not in self._handlers:
            self._handlers[email_address] = []
            
        # Insert handler in priority order
        handlers = self._handlers[email_address]
        inserted = False
        for i, (p, h) in enumerate(handlers):
            if priority > p:
                handlers.insert(i, (priority, handler))
                inserted = True
                break
                
        if not inserted:
            handlers.append((priority, handler))
            
        logger.info(f"Registered consuming handler for {email_address} with priority {priority}")
        
    def unregister(self, email_address: str, handler: ConsumingHandler) -> bool:
        """Unregister a specific handler.
        
        Args:
            email_address: The email address
            handler: The handler to remove
            
        Returns:
            True if handler was found and removed
        """
        if email_address not in self._handlers:
            return False
            
        handlers = self._handlers[email_address]
        initial_count = len(handlers)
        
        # Remove all instances of this handler
        self._handlers[email_address] = [(p, h) for p, h in handlers if h != handler]
        
        # Check if we removed anything
        final_count = len(self._handlers[email_address])
        
        # Clean up empty lists
        if not self._handlers[email_address]:
            del self._handlers[email_address]
            
        return final_count != initial_count
        
    def process(self, email_address: str, mail: Any) -> Optional[ConsumeResult]:
        """Process mail through consuming handlers.
        
        Args:
            email_address: Recipient email address
            mail: The mail to process
            
        Returns:
            ConsumeResult if mail was consumed, None if it should continue normally
        """
        if email_address not in self._handlers:
            return None
            
        # Try each handler in priority order
        for priority, handler in self._handlers[email_address]:
            try:
                result = handler(mail)
                
                if result.decision == ConsumeDecision.CONSUME:
                    logger.info(f"Mail consumed by handler for {email_address}: {mail.subject}")
                    return result
                    
            except Exception as e:
                logger.error(f"Error in consuming handler for {email_address}: {e}")
                # Continue to next handler on error
                
        # No handler consumed the mail
        return None
        
    def clear(self) -> None:
        """Clear all registered handlers."""
        self._handlers.clear()