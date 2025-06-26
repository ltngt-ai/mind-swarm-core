"""
Utility functions for mail operations.
"""

from typing import Dict, Any, Optional
from .mail_result import MailResult, MailSuccess, MailError


def handle_mail_result(result: MailResult, operation: str = "send mail") -> Dict[str, Any]:
    """
    Handle a MailResult and return a standardized response dictionary.
    
    Args:
        result: The MailResult from a mail operation
        operation: Description of the operation for error messages
        
    Returns:
        Dictionary with status and either success data or error information
    """
    if isinstance(result, MailError):
        return {
            "status": "error",
            "error": result.message,
            "error_type": result.error_type.value
        }
    elif isinstance(result, MailSuccess):
        return {
            "status": "success",
            "message_id": result.message_id
        }
    else:
        # Shouldn't happen, but handle gracefully
        return {
            "status": "error",
            "error": f"Unexpected result from {operation}"
        }


def extract_message_id(result: MailResult) -> Optional[str]:
    """
    Extract message ID from a MailResult.
    
    Args:
        result: The MailResult from a mail operation
        
    Returns:
        The message ID if successful, None if error
    """
    if isinstance(result, MailSuccess):
        return result.message_id
    return None