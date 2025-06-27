"""
Date and time utilities for MindSwarm.

This module provides functions for timestamp formatting, parsing, and UUID generation.
"""
import uuid
from datetime import datetime, timezone
from typing import Optional

from mindswarm.core.exceptions import MindSwarmError


class DateTimeError(MindSwarmError):
    """Raised when there's an issue with datetime operations."""
    pass


def generate_uuid() -> str:
    """
    Generate a new UUID string.
    
    Returns:
        String representation of a UUID4
    """
    return str(uuid.uuid4())


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """
    Format a datetime object as an ISO 8601 string in UTC.
    
    Args:
        dt: Datetime object to format (default: current UTC time)
        
    Returns:
        ISO 8601 formatted timestamp string
    """
    if dt is None:
        dt = datetime.now(timezone.utc)
    elif dt.tzinfo is None:
        # Assume naive datetime is UTC
        dt = dt.replace(tzinfo=timezone.utc)
    
    return dt.isoformat()


def parse_timestamp(timestamp_str: str) -> datetime:
    """
    Parse an ISO 8601 timestamp string to a datetime object.
    
    Args:
        timestamp_str: ISO 8601 formatted timestamp
        
    Returns:
        Datetime object (timezone-aware in UTC)
        
    Raises:
        DateTimeError: If timestamp format is invalid
    """
    try:
        dt = datetime.fromisoformat(timestamp_str)
        
        # If naive (no timezone), assume UTC
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
            
        return dt
        
    except ValueError as e:
        raise DateTimeError(f"Invalid timestamp format '{timestamp_str}': {e}")


def utc_now() -> datetime:
    """
    Get the current UTC time as a timezone-aware datetime.
    
    Returns:
        Current UTC datetime
    """
    return datetime.now(timezone.utc)


def timestamp_to_epoch(dt: datetime) -> float:
    """
    Convert a datetime to Unix epoch timestamp.
    
    Args:
        dt: Datetime object
        
    Returns:
        Seconds since Unix epoch
    """
    return dt.timestamp()


def epoch_to_timestamp(epoch: float) -> datetime:
    """
    Convert Unix epoch timestamp to datetime.
    
    Args:
        epoch: Seconds since Unix epoch
        
    Returns:
        Timezone-aware datetime in UTC
    """
    return datetime.fromtimestamp(epoch, tz=timezone.utc)
