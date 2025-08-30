# utils/security.py
# Security Management Utility
# Features: API key encryption, secure handling, input sanitization
import logging
import secrets
import hashlib
from typing import Optional, Dict, Any
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64
import os
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

class SecurityManager:
    """
    Security management utility for handling sensitive data
    
    Features:
    - API key encryption/decryption
    - Secure memory handling
    - Input sanitization
    - Session token generation
    - Security headers management
    """
    
    def __init__(self):
        """Initialize security manager"""
        logger.info("🔒 Initializing SecurityManager utility")
        
        # Generate or load encryption key for session
        self._session_key = self._generate_session_key()
        self._fernet = None
        
        # Security configuration
        self.api_key_timeout = 3600  # 1 hour
        self.max_api_key_length = 200
        self.min_api_key_length = 10
        
        logger.debug("✅ Security manager initialized")
    
    def _generate_session_key(self) -> bytes:
        """Generate a secure session key for encryption"""
        # In production, this should be loaded from secure environment
        session_salt = os.getenv("SESSION_SALT", "default_salt_change_in_production").encode()
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=session_salt,
            iterations=100000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(b"session_key_material"))
        return key
    
    def _get_fernet(self) -> Fernet:
        """Get Fernet encryption instance"""
        if not self._fernet:
            self._fernet = Fernet(self._session_key)
        return self._fernet
    
    def encrypt_api_key(self, api_key: str) -> str:
        """
        Encrypt API key for secure storage during processing
        
        Args:
            api_key: Plain text API key
            
        Returns:
            Encrypted API key as string
        """
        logger.debug("🔐 Encrypting API key for secure processing")
        
        try:
            if not self.validate_api_key_format(api_key):
                raise ValueError("Invalid API key format")
            
            # Encrypt the API key
            fernet = self._get_fernet()
            encrypted_key = fernet.encrypt(api_key.encode())
            
            logger.debug("✅ API key encrypted successfully")
            return base64.urlsafe_b64encode(encrypted_key).decode()
            
        except Exception as e:
            logger.error(f"❌ API key encryption failed: {str(e)}")
            raise
    
    def decrypt_api_key(self, encrypted_api_key: str) -> str:
        """
        Decrypt API key for use
        
        Args:
            encrypted_api_key: Encrypted API key string
            
        Returns:
            Decrypted API key
        """
        logger.debug("🔓 Decrypting API key for use")
        
        try:
            # Decode and decrypt
            encrypted_bytes = base64.urlsafe_b64decode(encrypted_api_key.encode())
            fernet = self._get_fernet()
            decrypted_key = fernet.decrypt(encrypted_bytes)
            
            logger.debug("✅ API key decrypted successfully")
            return decrypted_key.decode()
            
        except Exception as e:
            logger.error(f"❌ API key decryption failed: {str(e)}")
            raise ValueError("Invalid encrypted API key")
    
    def validate_api_key_format(self, api_key: str) -> bool:
        """
        Validate API key format and basic security requirements
        
        Args:
            api_key: API key to validate
            
        Returns:
            True if format is valid
        """
        if not api_key:
            return False
        
        # Length validation
        if len(api_key) < self.min_api_key_length or len(api_key) > self.max_api_key_length:
            return False
        
        # Character validation (basic)
        if any(char in api_key for char in ['<', '>', '"', "'", '&']):
            return False
        
        # Check for obvious fake keys
        fake_patterns = ['test', '1234', 'abcd', 'demo', 'example']
        api_key_lower = api_key.lower()
        if any(pattern in api_key_lower for pattern in fake_patterns):
            return False
        
        return True
    
    def sanitize_input(self, input_text: str, max_length: Optional[int] = None) -> str:
        """
        Sanitize user input for security
        
        Args:
            input_text: Text to sanitize
            max_length: Maximum allowed length
            
        Returns:
            Sanitized text
        """
        if not input_text:
            return ""
        
        # Remove potentially dangerous characters
        dangerous_chars = ['<', '>', '"', "'", '&', '%', '$', '`']
        sanitized = input_text
        
        for char in dangerous_chars:
            sanitized = sanitized.replace(char, '')
        
        # Limit length if specified
        if max_length and len(sanitized) > max_length:
            sanitized = sanitized[:max_length]
        
        # Remove excessive whitespace
        sanitized = ' '.join(sanitized.split())
        
        return sanitized
    
    def generate_session_token(self) -> str:
        """Generate a secure session token"""
        return secrets.token_urlsafe(32)
    
    def get_security_headers(self) -> Dict[str, str]:
        """
        Get recommended security headers for responses
        
        Returns:
            Dictionary of security headers
        """
        return {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-XSS-Protection": "1; mode=block",
            "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "Content-Security-Policy": "default-src 'self'",
        }
    
    def mask_api_key_for_logging(self, api_key: str) -> str:
        """
        Mask API key for safe logging
        
        Args:
            api_key: Original API key
            
        Returns:
            Masked version safe for logging
        """
        if not api_key or len(api_key) < 8:
            return "****"
        
        # Show first 4 and last 4 characters, mask the middle
        return f"{api_key[:4]}{'*' * (len(api_key) - 8)}{api_key[-4:]}"
    
    def cleanup(self):
        """Clean up security manager resources"""
        logger.info("🧹 Cleaning up security manager")
        
        # Clear sensitive data
        if hasattr(self, '_session_key'):
            del self._session_key
        
        if hasattr(self, '_fernet'):
            del self._fernet
        
        logger.debug("✅ Security manager cleanup completed")