"""
LeadGen SaaS - Validation Utilities
"""

import re
from typing import Optional
from urllib.parse import urlparse

import phonenumbers
from email_validator import validate_email as email_validator
from email_validator import EmailNotValidError


def validate_email(email: str) -> tuple[bool, Optional[str]]:
    """
    Validate an email address.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not email:
        return False, "Email is empty"
    
    try:
        # Validate and normalize
        validation = email_validator(email, check_deliverability=False)
        normalized_email = validation.email
        
        # Check for suspicious patterns
        suspicious_patterns = [
            r'^test@',
            r'^example@',
            r'^sample@',
            r'^demo@',
            r'^admin@localhost',
            r'^user@domain',
            r'@example\.com$',
            r'@test\.com$',
            r'@domain\.com$',
            r'@yourdomain\.com$',
            r'\.png@',
            r'\.jpg@',
            r'\.gif@',
        ]
        
        for pattern in suspicious_patterns:
            if re.search(pattern, normalized_email, re.IGNORECASE):
                return False, f"Suspicious email pattern detected"
        
        return True, None
        
    except EmailNotValidError as e:
        return False, str(e)


def validate_phone(phone: str, country: str = "US") -> tuple[bool, Optional[str]]:
    """
    Validate a phone number.
    
    Args:
        phone: Phone number to validate
        country: Country code (default: US)
        
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not phone:
        return False, "Phone number is empty"
    
    try:
        # Parse phone number
        parsed = phonenumbers.parse(phone, country)
        
        # Check if valid
        if not phonenumbers.is_valid_number(parsed):
            return False, "Invalid phone number"
        
        return True, None
        
    except phonenumbers.NumberParseException as e:
        return False, str(e)


def validate_url(url: str) -> tuple[bool, Optional[str]]:
    """
    Validate a URL.
    
    Returns:
        Tuple of (is_valid, error_message)
    """
    if not url:
        return False, "URL is empty"
    
    # Add scheme if missing
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    
    try:
        parsed = urlparse(url)
        
        # Check scheme
        if parsed.scheme not in ("http", "https"):
            return False, "Invalid URL scheme"
        
        # Check netloc
        if not parsed.netloc:
            return False, "Invalid URL format"
        
        # Check for IP addresses (often suspicious)
        ip_pattern = r'^(\d{1,3}\.){3}\d{1,3}$'
        if re.match(ip_pattern, parsed.netloc):
            return False, "IP addresses not allowed"
        
        return True, None
        
    except Exception as e:
        return False, str(e)


def is_business_email(email: str) -> bool:
    """
    Check if an email is a business email (not personal).
    
    Returns:
        True if business email, False otherwise
    """
    if not email:
        return False
    
    personal_domains = {
        'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com',
        'aol.com', 'icloud.com', 'protonmail.com', 'yandex.com',
        'mail.com', 'live.com', 'msn.com', 'qq.com', '163.com',
        '126.com', 'sina.com', 'sohu.com', 'foxmail.com',
    }
    
    try:
        domain = email.lower().split('@')[-1]
        return domain not in personal_domains
    except:
        return False


def sanitize_input(text: str, max_length: int = 1000) -> str:
    """
    Sanitize user input.
    
    Args:
        text: Input text
        max_length: Maximum allowed length
        
    Returns:
        Sanitized text
    """
    if not text:
        return ""
    
    # Remove control characters
    text = ''.join(char for char in text if ord(char) >= 32 or char == '\n')
    
    # Strip whitespace
    text = text.strip()
    
    # Truncate if too long
    if len(text) > max_length:
        text = text[:max_length]
    
    return text
