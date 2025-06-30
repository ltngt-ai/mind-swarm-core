"""
Encryption utilities for secure storage of sensitive data.

Provides encryption/decryption for secrets, API keys, and other sensitive information
stored in the MindSwarm storage system.
"""

import base64
import os
from typing import Optional

from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from pydantic import BaseModel

from ..core.logging import get_logger

logger = get_logger(__name__)


class EncryptedData(BaseModel):
    """Encrypted data container."""

    encrypted_value: str
    salt: str
    algorithm: str = "Fernet"


class EncryptionService:
    """Service for encrypting and decrypting sensitive data."""

    def __init__(self, master_key: str | None = None):
        """
        Initialize encryption service.

        Args:
            master_key: Optional master key. If not provided, will look for environment variable.
        """
        self._master_key = master_key or self._get_master_key()
        if not self._master_key:
            raise ValueError(
                "No encryption master key available. Set MINDSWARM_ENCRYPTION_KEY environment variable."
            )

    def _get_master_key(self) -> str | None:
        """Get master key from environment or generate one."""
        # Try to get from environment first
        env_key = os.getenv("MINDSWARM_ENCRYPTION_KEY")
        if env_key:
            return env_key

        # For development/testing, we could generate a key, but this is not recommended for production
        logger.warning(
            "No MINDSWARM_ENCRYPTION_KEY found in environment. Consider setting one for production."
        )
        return None

    def _derive_key(self, salt: bytes) -> bytes:
        """Derive encryption key from master key using salt."""
        if not self._master_key:
            raise ValueError("No master key available for encryption")
        master_bytes = self._master_key.encode("utf-8")
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=100000,
        )
        return base64.urlsafe_b64encode(kdf.derive(master_bytes))

    def encrypt(self, plaintext: str) -> EncryptedData:
        """
        Encrypt plaintext data.

        Args:
            plaintext: The data to encrypt

        Returns:
            EncryptedData containing encrypted value and metadata
        """
        try:
            # Generate random salt
            salt = os.urandom(16)

            # Derive key from master key + salt
            key = self._derive_key(salt)
            fernet = Fernet(key)

            # Encrypt the data
            encrypted_bytes = fernet.encrypt(plaintext.encode("utf-8"))

            return EncryptedData(
                encrypted_value=base64.b64encode(encrypted_bytes).decode("ascii"),
                salt=base64.b64encode(salt).decode("ascii"),
                algorithm="Fernet",
            )

        except Exception as e:
            logger.error(f"Failed to encrypt data: {e}")
            raise

    def decrypt(self, encrypted_data: EncryptedData) -> str:
        """
        Decrypt encrypted data.

        Args:
            encrypted_data: The encrypted data to decrypt

        Returns:
            Decrypted plaintext string
        """
        try:
            if encrypted_data.algorithm != "Fernet":
                raise ValueError(
                    f"Unsupported encryption algorithm: {encrypted_data.algorithm}"
                )

            # Decode salt and encrypted value
            salt = base64.b64decode(encrypted_data.salt.encode("ascii"))
            encrypted_bytes = base64.b64decode(
                encrypted_data.encrypted_value.encode("ascii")
            )

            # Derive key and decrypt
            key = self._derive_key(salt)
            fernet = Fernet(key)

            decrypted_bytes = fernet.decrypt(encrypted_bytes)
            plaintext: str = decrypted_bytes.decode("utf-8")
            return plaintext

        except Exception as e:
            logger.error(f"Failed to decrypt data: {e}")
            raise


# Global encryption service instance
_encryption_service: EncryptionService | None = None


def get_encryption_service() -> EncryptionService:
    """Get or create encryption service instance."""
    global _encryption_service
    if _encryption_service is None:
        _encryption_service = EncryptionService()
    return _encryption_service


def encrypt_secret(value: str) -> EncryptedData:
    """Encrypt a secret value."""
    service = get_encryption_service()
    return service.encrypt(value)


def decrypt_secret(encrypted_data: EncryptedData) -> str:
    """Decrypt a secret value."""
    service = get_encryption_service()
    return service.decrypt(encrypted_data)
