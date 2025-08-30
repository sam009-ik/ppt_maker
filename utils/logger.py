# utils/logger.py
# Logging Configuration Utility
# Features: Structured logging, debugging support, security-aware logging

import logging
import logging.handlers
import sys
import os
from datetime import datetime
from typing import Optional, Dict, Any
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()
class SecurityFilter(logging.Filter):
    """
    Logging filter to prevent sensitive information from being logged
    """
    
    def __init__(self):
        super().__init__()
        
        # Patterns that should be masked in logs
        self.sensitive_patterns = [
            'api_key',
            'password',
            'token',
            'secret',
            'auth',
            'bearer',
            'credential'
        ]
        
        # API key patterns to mask
        self.api_key_patterns = [
            r'sk-[a-zA-Z0-9]{20,}',      # OpenAI style
            r'sk-ant-[a-zA-Z0-9]{20,}',  # Anthropic style
            r'AIza[a-zA-Z0-9]{35}',      # Google API key style
        ]
    
    def filter(self, record):
        """Filter and sanitize log records"""
        if hasattr(record, 'msg'):
            # Convert message to string for processing
            msg = str(record.msg)
            
            # Mask API keys with regex patterns
            import re
            for pattern in self.api_key_patterns:
                msg = re.sub(pattern, '****API_KEY_MASKED****', msg)
            
            # Mask sensitive field names
            for sensitive in self.sensitive_patterns:
                if sensitive in msg.lower():
                    # Simple masking - in production, use more sophisticated methods
                    msg = re.sub(
                        rf'{sensitive}["\']?\s*[:=]\s*["\']?[^\s,}}]+',
                        f'{sensitive}=****MASKED****',
                        msg,
                        flags=re.IGNORECASE
                    )
            
            record.msg = msg
        
        return True

class ColoredFormatter(logging.Formatter):
    """
    Colored console formatter for better readability
    """
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
        'RESET': '\033[0m'       # Reset
    }
    
    def format(self, record):
        # Add color to level name
        level_color = self.COLORS.get(record.levelname, self.COLORS['RESET'])
        reset_color = self.COLORS['RESET']
        
        # Create colored level name
        record.levelname = f"{level_color}{record.levelname}{reset_color}"
        
        return super().format(record)

def setup_logger(
    name: str,
    level: str = "INFO",
    log_file: Optional[str] = None,
    enable_console: bool = True,
    enable_security_filter: bool = True,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5
) -> logging.Logger:
    """
    Set up a comprehensive logger with security features
    
    Args:
        name: Logger name (usually __name__)
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        log_file: Optional log file path
        enable_console: Whether to log to console
        enable_security_filter: Whether to apply security filtering
        max_bytes: Maximum size of log file before rotation
        backup_count: Number of backup log files to keep
        
    Returns:
        Configured logger instance
    """
    
    # Create logger
    logger = logging.getLogger(name)
    
    # Avoid duplicate handlers if logger already exists
    if logger.handlers:
        return logger
    
    # Set logging level
    log_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(log_level)
    
    # Create formatters
    detailed_formatter = logging.Formatter(
        fmt='%(asctime)s | %(name)s | %(levelname)s | %(funcName)s:%(lineno)d | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    simple_formatter = logging.Formatter(
        fmt='%(asctime)s | %(levelname)s | %(message)s',
        datefmt='%H:%M:%S'
    )
    
    # Console handler with colors
    if enable_console:
        console_handler = logging.StreamHandler(sys.stdout)
        
        # Use colored formatter for console
        colored_formatter = ColoredFormatter(
            fmt='%(asctime)s | %(name)s | %(levelname)s | %(message)s',
            datefmt='%H:%M:%S'
        )
        console_handler.setFormatter(colored_formatter)
        
        # Add security filter if enabled
        if enable_security_filter:
            console_handler.addFilter(SecurityFilter())
        
        logger.addHandler(console_handler)
    
    # File handler with rotation
    if log_file:
        # Ensure log directory exists
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        file_handler = logging.handlers.RotatingFileHandler(
            filename=log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        
        file_handler.setFormatter(detailed_formatter)
        
        # Add security filter if enabled
        if enable_security_filter:
            file_handler.addFilter(SecurityFilter())
        
        logger.addHandler(file_handler)
    
    # Add custom attributes for debugging
    logger.debug_enabled = log_level <= logging.DEBUG
    
    return logger

def get_log_config() -> Dict[str, Any]:
    """Get logging configuration from environment variables"""
    return {
        'level': os.getenv('LOG_LEVEL', 'INFO').upper(),
        'log_file': os.getenv('LOG_FILE', 'logs/app.log'),
        'enable_console': os.getenv('LOG_CONSOLE', 'true').lower() == 'true',
        'enable_security_filter': os.getenv('LOG_SECURITY_FILTER', 'true').lower() == 'true',
        'max_bytes': int(os.getenv('LOG_MAX_BYTES', '10485760')),  # 10MB
        'backup_count': int(os.getenv('LOG_BACKUP_COUNT', '5'))
    }