"""Password hashing and validation for MindSwarm authentication."""

import secrets
from typing import Tuple

try:
    import argon2
except ImportError:
    raise ImportError(
        "argon2-cffi is required for password hashing. "
        "Install with: pip install argon2-cffi"
    )


class PasswordManager:
    """Handles password hashing and validation using Argon2."""
    
    def __init__(self):
        """Initialize password hasher with secure defaults."""
        self.hasher = argon2.PasswordHasher(
            time_cost=2,           # Number of iterations
            memory_cost=102400,    # Memory usage in KiB (100 MiB)
            parallelism=8,         # Number of parallel threads
            hash_len=32,           # Length of the hash in bytes
            salt_len=16,           # Length of the salt in bytes
        )
    
    def hash_password(self, password: str) -> str:
        """Hash a password using Argon2.
        
        Args:
            password: Plain text password to hash
            
        Returns:
            Hashed password string
        """
        return self.hasher.hash(password)
    
    def verify_password(self, password: str, hash: str) -> bool:
        """Verify a password against a hash.
        
        Args:
            password: Plain text password to verify
            hash: Password hash to check against
            
        Returns:
            True if password matches, False otherwise
        """
        try:
            self.hasher.verify(hash, password)
            return True
        except argon2.exceptions.VerifyMismatchError:
            return False
        except Exception:
            return False
    
    def needs_rehash(self, hash: str) -> bool:
        """Check if a password hash needs to be updated.
        
        Args:
            hash: Password hash to check
            
        Returns:
            True if hash needs update, False otherwise
        """
        return self.hasher.check_needs_rehash(hash)
    
    def validate_password_strength(self, password: str) -> Tuple[bool, str]:
        """Validate password meets minimum security requirements.
        
        Args:
            password: Password to validate
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        if len(password) < 8:
            return False, "Password must be at least 8 characters long"
        
        if not any(c.isupper() for c in password):
            return False, "Password must contain at least one uppercase letter"
        
        if not any(c.islower() for c in password):
            return False, "Password must contain at least one lowercase letter"
        
        if not any(c.isdigit() for c in password):
            return False, "Password must contain at least one number"
        
        if not any(c in "!@#$%^&*()-_=+[]{}|;:'\",.<>?/`~" for c in password):
            return False, "Password must contain at least one special character"
        
        return True, ""
    
    def generate_secure_password(self, length: int = 16) -> str:
        """Generate a cryptographically secure random password.
        
        Args:
            length: Length of password to generate
            
        Returns:
            Secure random password
        """
        if length < 8:
            raise ValueError("Password length must be at least 8 characters")
        
        # Define character sets
        lowercase = "abcdefghijklmnopqrstuvwxyz"
        uppercase = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        digits = "0123456789"
        special = "!@#$%^&*()-_=+"
        
        # Ensure at least one character from each required set
        password = [
            secrets.choice(lowercase),
            secrets.choice(uppercase),
            secrets.choice(digits),
            secrets.choice(special),
        ]
        
        # Fill the rest with random characters from all sets
        all_chars = lowercase + uppercase + digits + special
        for _ in range(length - 4):
            password.append(secrets.choice(all_chars))
        
        # Shuffle to avoid predictable patterns
        secrets.SystemRandom().shuffle(password)
        
        return ''.join(password)
    
    def generate_api_key(self) -> str:
        """Generate a secure API key.
        
        Returns:
            Secure API key string
        """
        # Generate 32 random bytes and encode as hex
        return secrets.token_hex(32)