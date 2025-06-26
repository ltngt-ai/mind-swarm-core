"""JWT token management for MindSwarm authentication."""

import os
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple

try:
    from jose import jwt, JWTError
    from jose.exceptions import ExpiredSignatureError
except ImportError:
    raise ImportError(
        "python-jose is required for token management. "
        "Install with: pip install python-jose[cryptography]"
    )

from .models import SecurityLevel


class TokenManager:
    """Handles JWT token generation and validation."""
    
    def __init__(self, secret_key: Optional[str] = None):
        """Initialize token manager with secret key.
        
        Args:
            secret_key: Secret key for signing tokens. If not provided, uses environment variable.
        """
        self.secret_key = secret_key or os.environ.get("MINDSWARM_JWT_SECRET", "")
        
        if not self.secret_key:
            raise ValueError(
                "JWT secret key is required. Set MINDSWARM_JWT_SECRET environment variable."
            )
        
        self.algorithm = "HS256"
        self.access_token_expiry = timedelta(minutes=15)  # 15 minutes
        self.refresh_token_expiry = timedelta(days=7)     # 7 days
    
    def generate_access_token(self, user_id: str, username: str, security_level: SecurityLevel) -> str:
        """Generate a JWT access token.
        
        Args:
            user_id: User ID to encode in token
            username: Username to encode in token
            security_level: User's security level
            
        Returns:
            JWT access token string
        """
        payload = {
            "user_id": user_id,
            "username": username,
            "security_level": security_level.value,
            "type": "access",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + self.access_token_expiry,
        }
        
        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
    
    def generate_refresh_token(self, user_id: str) -> str:
        """Generate a JWT refresh token.
        
        Args:
            user_id: User ID to encode in token
            
        Returns:
            JWT refresh token string
        """
        payload = {
            "user_id": user_id,
            "type": "refresh",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + self.refresh_token_expiry,
        }
        
        return jwt.encode(payload, self.secret_key, algorithm=self.algorithm)
    
    def verify_access_token(self, token: str) -> Tuple[bool, Optional[Dict]]:
        """Verify and decode a JWT access token.
        
        Args:
            token: JWT token to verify
            
        Returns:
            Tuple of (is_valid, payload)
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            
            # Verify it's an access token
            if payload.get("type") != "access":
                return False, None
            
            return True, payload
            
        except ExpiredSignatureError:
            return False, {"error": "Token has expired"}
        except JWTError:
            return False, {"error": "Invalid token"}
        except Exception as e:
            return False, {"error": str(e)}
    
    def verify_refresh_token(self, token: str) -> Tuple[bool, Optional[Dict]]:
        """Verify and decode a JWT refresh token.
        
        Args:
            token: JWT token to verify
            
        Returns:
            Tuple of (is_valid, payload)
        """
        try:
            payload = jwt.decode(token, self.secret_key, algorithms=[self.algorithm])
            
            # Verify it's a refresh token
            if payload.get("type") != "refresh":
                return False, None
            
            return True, payload
            
        except ExpiredSignatureError:
            return False, {"error": "Token has expired"}
        except JWTError:
            return False, {"error": "Invalid token"}
        except Exception as e:
            return False, {"error": str(e)}
    
    def extract_user_info(self, token: str) -> Optional[Dict]:
        """Extract user information from a token without full verification.
        
        Args:
            token: JWT token to decode
            
        Returns:
            User info dict or None if invalid
        """
        try:
            # Decode without verification for quick access
            # Should only be used after token is already verified
            payload = jwt.decode(
                token, 
                self.secret_key,
                algorithms=[self.algorithm],
                options={"verify_signature": False, "verify_exp": False}
            )
            return {
                "user_id": payload.get("user_id"),
                "username": payload.get("username", ""),
                "security_level": SecurityLevel(payload.get("security_level", SecurityLevel.USER.value)),
            }
        except Exception:
            return None
    
    def rotate_refresh_token(self, old_token: str) -> Optional[str]:
        """Rotate a refresh token by generating a new one.
        
        Args:
            old_token: Current refresh token
            
        Returns:
            New refresh token or None if old token is invalid
        """
        is_valid, payload = self.verify_refresh_token(old_token)
        if not is_valid or not payload:
            return None
        
        return self.generate_refresh_token(payload["user_id"])