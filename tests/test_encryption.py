"""
Tests for storage encryption functionality.
"""

import os
import pytest

from mindswarm.storage.encryption import (
    EncryptedData,
    EncryptionService,
    decrypt_secret,
    encrypt_secret,
)


class TestEncryption:
    """Test encryption and decryption functionality."""

    def test_encrypt_decrypt_cycle(self):
        """Test basic encrypt/decrypt cycle."""
        # Set a test encryption key
        os.environ["MINDSWARM_ENCRYPTION_KEY"] = "test-key-for-encryption-12345"
        
        # Test data
        original_secret = "super-secret-api-key-12345"
        
        # Encrypt
        encrypted_data = encrypt_secret(original_secret)
        
        # Verify encrypted data structure
        assert isinstance(encrypted_data, EncryptedData)
        assert encrypted_data.algorithm == "Fernet"
        assert encrypted_data.encrypted_value != original_secret
        assert encrypted_data.salt
        
        # Decrypt
        decrypted_secret = decrypt_secret(encrypted_data)
        
        # Verify round trip
        assert decrypted_secret == original_secret

    def test_different_salts_produce_different_ciphertext(self):
        """Test that same plaintext with different salts produces different ciphertext."""
        os.environ["MINDSWARM_ENCRYPTION_KEY"] = "test-key-for-encryption-12345"
        
        secret = "same-secret-value"
        
        # Encrypt same value twice
        encrypted1 = encrypt_secret(secret)
        encrypted2 = encrypt_secret(secret)
        
        # Should have different salts and encrypted values
        assert encrypted1.salt != encrypted2.salt
        assert encrypted1.encrypted_value != encrypted2.encrypted_value
        
        # But both should decrypt to same value
        assert decrypt_secret(encrypted1) == secret
        assert decrypt_secret(encrypted2) == secret

    def test_encryption_service_with_custom_key(self):
        """Test EncryptionService with custom key."""
        custom_key = "my-custom-encryption-key-67890"
        service = EncryptionService(master_key=custom_key)
        
        secret = "api-key-with-custom-encryption"
        
        # Encrypt and decrypt
        encrypted = service.encrypt(secret)
        decrypted = service.decrypt(encrypted)
        
        assert decrypted == secret

    def test_encryption_service_without_key_raises_error(self):
        """Test that EncryptionService raises error without key."""
        # Clear environment variable
        if "MINDSWARM_ENCRYPTION_KEY" in os.environ:
            del os.environ["MINDSWARM_ENCRYPTION_KEY"]
        
        with pytest.raises(ValueError, match="No encryption master key available"):
            EncryptionService()

    def test_invalid_algorithm_raises_error(self):
        """Test that invalid encryption algorithm raises error."""
        os.environ["MINDSWARM_ENCRYPTION_KEY"] = "test-key-for-encryption-12345"
        service = EncryptionService()
        
        # Create invalid encrypted data
        invalid_data = EncryptedData(
            encrypted_value="fake-encrypted-value",
            salt="fake-salt",
            algorithm="InvalidAlgorithm"
        )
        
        with pytest.raises(ValueError, match="Unsupported encryption algorithm"):
            service.decrypt(invalid_data)

    def test_unicode_and_special_characters(self):
        """Test encryption with unicode and special characters."""
        os.environ["MINDSWARM_ENCRYPTION_KEY"] = "test-key-for-encryption-12345"
        
        # Test various special characters and unicode
        test_secrets = [
            "password with spaces and symbols: !@#$%^&*()",
            "unicode: 你好世界 🔐 émojis",
            "json-like: {\"api_key\": \"abc123\", \"secret\": true}",
            "multiline\\nsecret\\nwith\\ttabs",
        ]
        
        for secret in test_secrets:
            encrypted = encrypt_secret(secret)
            decrypted = decrypt_secret(encrypted)
            assert decrypted == secret

    def teardown_method(self):
        """Clean up environment after each test."""
        if "MINDSWARM_ENCRYPTION_KEY" in os.environ:
            del os.environ["MINDSWARM_ENCRYPTION_KEY"]