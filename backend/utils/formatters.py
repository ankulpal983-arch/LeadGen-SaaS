"""
LeadGen SaaS - Formatting Utilities
"""

import re
from typing import Optional

import phonenumbers


def format_phone(phone: str, country: str = "US") -> Optional[str]:
    """
    Format a phone number to E.164 standard.
    
    Args:
        phone: Phone number to format
        country: Country code (default: US)
        
    Returns:
        Formatted phone number or None if invalid
    """
    if not phone:
        return None
    
    try:
        parsed = phonenumbers.parse(phone, country)
        
        if not phonenumbers.is_valid_number(parsed):
            return None
        
        # Format in E.164
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
        
    except phonenumbers.NumberParseException:
        return None


def format_phone_national(phone: str, country: str = "US") -> Optional[str]:
    """
    Format a phone number in national format.
    
    Args:
        phone: Phone number to format
        country: Country code (default: US)
        
    Returns:
        Formatted phone number or None if invalid
    """
    if not phone:
        return None
    
    try:
        parsed = phonenumbers.parse(phone, country)
        
        if not phonenumbers.is_valid_number(parsed):
            return None
        
        # Format in national format
        return phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.NATIONAL)
        
    except phonenumbers.NumberParseException:
        return None


def format_address(address: str) -> str:
    """
    Format and clean an address.
    
    Args:
        address: Raw address string
        
    Returns:
        Formatted address
    """
    if not address:
        return ""
    
    # Remove extra whitespace
    address = ' '.join(address.split())
    
    # Standardize abbreviations
    replacements = {
        r'\bSt\b\.?': 'Street',
        r'\bAve\b\.?': 'Avenue',
        r'\bRd\b\.?': 'Road',
        r'\bBlvd\b\.?': 'Boulevard',
        r'\bDr\b\.?': 'Drive',
        r'\bLn\b\.?': 'Lane',
        r'\bCt\b\.?': 'Court',
        r'\bPl\b\.?': 'Place',
        r'\bSq\b\.?': 'Square',
        r'\bN\b\.?\s': 'North ',
        r'\bS\b\.?\s': 'South ',
        r'\bE\b\.?\s': 'East ',
        r'\bW\b\.?\s': 'West ',
        r'\bSte\b\.?': 'Suite',
        r'\bApt\b\.?': 'Apartment',
        r'\bFl\b\.?': 'Floor',
        r'\bRm\b\.?': 'Room',
        r'\bBldg\b\.?': 'Building',
        r'\bUnit\b\.?': 'Unit',
        r'\bDept\b\.?': 'Department',
        r'\bPO\b\.?\s*Box\b\.?': 'P.O. Box',
    }
    
    for pattern, replacement in replacements.items():
        address = re.sub(pattern, replacement, address, flags=re.IGNORECASE)
    
    return address.strip()


def format_business_name(name: str) -> str:
    """
    Format and clean a business name.
    
    Args:
        name: Raw business name
        
    Returns:
        Formatted business name
    """
    if not name:
        return ""
    
    # Remove extra whitespace
    name = ' '.join(name.split())
    
    # Title case
    name = name.title()
    
    # Fix common abbreviations that should be uppercase
    uppercase_words = ['LLC', 'Inc', 'Corp', 'Ltd', 'LP', 'LLP', 'PLC']
    
    for word in uppercase_words:
        name = re.sub(r'\b' + word + r'\b', word.upper(), name, flags=re.IGNORECASE)
    
    return name.strip()


def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
    """
    Truncate text to a maximum length.
    
    Args:
        text: Text to truncate
        max_length: Maximum length
        suffix: Suffix to add if truncated
        
    Returns:
        Truncated text
    """
    if not text:
        return ""
    
    if len(text) <= max_length:
        return text
    
    return text[:max_length - len(suffix)] + suffix


def clean_url(url: str) -> Optional[str]:
    """
    Clean and normalize a URL.
    
    Args:
        url: URL to clean
        
    Returns:
        Cleaned URL or None if invalid
    """
    if not url:
        return None
    
    # Add scheme if missing
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    
    # Remove trailing slash
    url = url.rstrip('/')
    
    # Remove common tracking parameters
    tracking_params = [
        'utm_source', 'utm_medium', 'utm_campaign', 'utm_term', 'utm_content',
        'fbclid', 'gclid', 'ref', 'source',
    ]
    
    # Simple param removal (for more complex cases, use urllib)
    for param in tracking_params:
        url = re.sub(rf'[?&]{param}=[^&]*', '', url)
    
    # Clean up URL
    url = url.replace('?&', '?').replace('&&', '&')
    
    # Remove empty query string
    if url.endswith('?'):
        url = url[:-1]
    
    return url


def format_currency(amount: float, currency: str = "$") -> str:
    """
    Format a number as currency.
    
    Args:
        amount: Amount to format
        currency: Currency symbol
        
    Returns:
        Formatted currency string
    """
    return f"{currency}{amount:,.2f}"


def format_number(num: int, compact: bool = False) -> str:
    """
    Format a number with appropriate suffixes.
    
    Args:
        num: Number to format
        compact: Use compact notation (1K, 1M, etc.)
        
    Returns:
        Formatted number string
    """
    if not compact:
        return f"{num:,}"
    
    if num >= 1_000_000_000:
        return f"{num / 1_000_000_000:.1f}B"
    elif num >= 1_000_000:
        return f"{num / 1_000_000:.1f}M"
    elif num >= 1_000:
        return f"{num / 1_000:.1f}K"
    else:
        return str(num)
