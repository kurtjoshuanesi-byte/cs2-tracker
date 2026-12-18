"""
Cryptographic utilities for CS2 Tracker.
Provides AES-256-GCM encryption for sensitive fields (passwords) using a PIN-derived key.
"""
import os
import hashlib
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes


# Encryption constants
ENCRYPTION_SALT_LENGTH = 16
ENCRYPTION_NONCE_LENGTH = 12  # 96-bit nonce for AES-GCM
ENCRYPTION_KEY_LENGTH = 32    # 256-bit key
PBKDF2_ITERATIONS = 200_000   # Same as PIN hashing


# In-memory storage for the derived encryption key (only when unlocked)
_encryption_key: bytes | None = None
_key_lock = None  # Will be initialized with threading.Lock() when imported in main


def derive_encryption_key(pin: str, salt: bytes) -> bytes:
    """
    Derive a 256-bit encryption key from the user's PIN using PBKDF2.
    Uses the same salt as the PIN hash for consistency.
    """
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=ENCRYPTION_KEY_LENGTH,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    )
    return kdf.derive(pin.encode("utf-8"))


def set_encryption_key(key: bytes) -> None:
    """Store the derived encryption key in memory (thread-safe)."""
    global _encryption_key
    if _key_lock is not None:
        with _key_lock:
            _encryption_key = key
    else:
        _encryption_key = key


def clear_encryption_key() -> None:
    """Clear the encryption key from memory (thread-safe)."""
    global _encryption_key
    if _key_lock is not None:
        with _key_lock:
            _encryption_key = None
    else:
        _encryption_key = None


def get_encryption_key() -> bytes | None:
    """Get the current encryption key (thread-safe)."""
    global _encryption_key
    if _key_lock is not None:
        with _key_lock:
            return _encryption_key
    return _encryption_key


def is_encryption_ready() -> bool:
    """Check if encryption key is available."""
    return get_encryption_key() is not None


def encrypt_password(plaintext: str) -> str:
    """
    Encrypt a password using AES-256-GCM.
    Returns a string format: salt_b64$nonce_b64$ciphertext_b64
    """
    key = get_encryption_key()
    if key is None:
        raise RuntimeError("Encryption key not set. App must be unlocked first.")

    # Generate random salt and nonce
    salt = secrets.token_bytes(ENCRYPTION_SALT_LENGTH)
    nonce = secrets.token_bytes(ENCRYPTION_NONCE_LENGTH)

    # Encrypt
    aesgcm = AESGCM(key)
    ciphertext = aesgcm.encrypt(nonce, plaintext.encode("utf-8"), None)

    # Encode as base64 string: salt$nonce$ciphertext
    import base64
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(nonce).decode()}${base64.b64encode(ciphertext).decode()}"


def decrypt_password(encrypted: str) -> str:
    """
    Decrypt a password encrypted with encrypt_password().
    Expects format: salt_b64$nonce_b64$ciphertext_b64
    """
    key = get_encryption_key()
    if key is None:
        raise RuntimeError("Encryption key not set. App must be unlocked first.")

    try:
        import base64
        salt_b64, nonce_b64, ciphertext_b64 = encrypted.split("$", 2)
        salt = base64.b64decode(salt_b64)
        nonce = base64.b64decode(nonce_b64)
        ciphertext = base64.b64decode(ciphertext_b64)

        # Decrypt
        aesgcm = AESGCM(key)
        plaintext = aesgcm.decrypt(nonce, ciphertext, None)
        return plaintext.decode("utf-8")
    except (ValueError, IndexError) as e:
        raise ValueError(f"Invalid encrypted password format: {e}")


def is_encrypted(value: str) -> bool:
    """Check if a value appears to be in our encrypted format (salt$nonce$ciphertext)."""
    if not value:
        return False
    parts = value.split("$")
    return len(parts) == 3 and all(len(p) > 0 for p in parts)


def migrate_password_field(plaintext: str, pin: str) -> str:
    """
    Migrate a plaintext password to encrypted format.
    Used during unlock to encrypt existing plaintext passwords.
    """
    # Derive key from PIN (need salt from PIN hash)
    # For migration, we'll just encrypt with current key
    return encrypt_password(plaintext)