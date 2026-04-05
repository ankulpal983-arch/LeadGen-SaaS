"""
LeadGen SaaS - Deep Scraper Agent
Uses Firecrawl to scrape websites and extract contact information
"""

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from urllib.parse import urljoin, urlparse

import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from backend.config import settings
from backend.config.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ScrapedData:
    """Scraped data from a website."""
    url: str
    emails: List[str] = field(default_factory=list)
    phones: List[str] = field(default_factory=list)
    social_links: Dict[str, str] = field(default_factory=dict)
    title: Optional[str] = None
    description: Optional[str] = None
    is_mobile_friendly: Optional[bool] = None
    load_time_ms: Optional[int] = None
    technologies: List[str] = field(default_factory=list)
    pages_scraped: int = 0
    error: Optional[str] = None
    raw_data: Optional[Dict[str, Any]] = None


class DeepScraperAgent:
    """
    Agent responsible for deep scraping websites using Firecrawl.
    
    Features:
    - Scrapes websites to extract contact information
    - Finds emails, phone numbers, and social media links
    - Detects mobile-friendliness and website technology
    - Handles JavaScript-rendered content
    - Implements retry logic and timeout handling
    """

    def __init__(self):
        """Initialize the Deep Scraper Agent."""
        self.api_key = settings.FIRECRAWL_KEY
        self.base_url = "https://api.firecrawl.dev/v1"
        self.timeout_seconds = settings.SCRAPE_TIMEOUT_SECONDS
        
        # Email regex pattern
        self.email_pattern = re.compile(
            r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b',
            re.IGNORECASE
        )
        
        # Phone regex patterns (international)
        self.phone_patterns = [
            # US/Canada: (555) 123-4567, 555-123-4567, 555.123.4567
            re.compile(r'\(?\b[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b'),
            # International: +1 555 123 4567, +44 20 7946 0958
            re.compile(r'\+[0-9]{1,3}[\s\-\.]?[0-9]{1,4}[\s\-\.]?[0-9]{1,4}[\s\-\.]?[0-9]{1,9}'),
            # Generic with labels
            re.compile(r'(?:tel|phone|call)[\s:]*([+\d\s\-\(\)\.]{7,})', re.IGNORECASE),
        ]
        
        # Social media patterns
        self.social_patterns = {
            "facebook": re.compile(r'https?://(?:www\.)?facebook\.com/[^\s"\'<>]+', re.IGNORECASE),
            "instagram": re.compile(r'https?://(?:www\.)?instagram\.com/[^\s"\'<>]+', re.IGNORECASE),
            "linkedin": re.compile(r'https?://(?:www\.)?linkedin\.com/(?:company|in)/[^\s"\'<>]+', re.IGNORECASE),
            "twitter": re.compile(r'https?://(?:www\.)?(?:twitter\.com|x\.com)/[^\s"\'<>]+', re.IGNORECASE),
            "youtube": re.compile(r'https?://(?:www\.)?youtube\.com/(?:channel|c|user|@)[^\s"\'<>]+', re.IGNORECASE),
            "tiktok": re.compile(r'https?://(?:www\.)?tiktok\.com/@[^\s"\'<>]+', re.IGNORECASE),
        }
        
        logger.info("DeepScraperAgent initialized")

    def _is_valid_email(self, email: str) -> bool:
        """Validate email address."""
        # Basic validation
        if not email or len(email) > 254:
            return False
            
        # Exclude common false positives
        excluded_domains = [
            "example.com", "test.com", "domain.com", "email.com",
            "yourdomain.com", "company.com", "sample.com",
            "gmail.com", "yahoo.com", "hotmail.com",  # Personal emails
        ]
        
        domain = email.split("@")[-1].lower()
        if domain in excluded_domains:
            return False
            
        # Exclude image file patterns
        if any(ext in email.lower() for ext in [".jpg", ".png", ".gif", ".svg"]):
            return False
            
        return True

    def _clean_phone(self, phone: str) -> Optional[str]:
        """Clean and format phone number."""
        if not phone:
            return None
            
        # Remove common prefixes
        phone = re.sub(r'^(?:tel|phone|call)[\s:]*', '', phone, flags=re.IGNORECASE)
        
        # Extract digits
        digits = re.sub(r'\D', '', phone)
        
        # Validate length (at least 7 digits)
        if len(digits) < 7:
            return None
            
        # Format: +1 (555) 123-4567 for US numbers
        if len(digits) == 10:  # US without country code
            return f"({digits[:3]}) {digits[3:6]}-{digits[6:]}"
        elif len(digits) == 11 and digits.startswith("1"):  # US with country code
            return f"+1 ({digits[1:4]}) {digits[4:7]}-{digits[7:]}"
        else:
            # International - just return as is with +
            if len(digits) > 10:
                return f"+{digits}"
            return digits

    def _extract_emails(self, text: str) -> List[str]:
        """Extract email addresses from text."""
        if not text:
            return []
            
        emails = self.email_pattern.findall(text)
        # Filter and deduplicate
        valid_emails = []
        seen = set()
        
        for email in emails:
            email = email.lower().strip()
            if email not in seen and self._is_valid_email(email):
                valid_emails.append(email)
                seen.add(email)
                
        return valid_emails

    def _extract_phones(self, text: str) -> List[str]:
        """Extract phone numbers from text."""
        if not text:
            return []
            
        phones = []
        seen = set()
        
        for pattern in self.phone_patterns:
            matches = pattern.findall(text)
            for match in matches:
                # Handle groups from regex
                if isinstance(match, tuple):
                    match = match[0] if match else ""
                    
                cleaned = self._clean_phone(match)
                if cleaned and cleaned not in seen:
                    phones.append(cleaned)
                    seen.add(cleaned)
                    
        return phones

    def _extract_social_links(self, text: str, base_url: str) -> Dict[str, str]:
        """Extract social media links from text."""
        if not text:
            return {}
            
        social_links = {}
        
        for platform, pattern in self.social_patterns.items():
            matches = pattern.findall(text)
            if matches:
                # Take the first valid match
                for match in matches:
                    # Clean the URL
                    url = match.split('"')[0].split("'")[0].split("<")[0]
                    if url and len(url) > 10:
                        social_links[platform] = url
                        break
                        
        return social_links

    def _check_mobile_friendly(self, html: str) -> Optional[bool]:
        """Check if website appears mobile-friendly."""
        if not html:
            return None
            
        html_lower = html.lower()
        
        # Check for viewport meta tag
        has_viewport = 'viewport' in html_lower and 'width=device-width' in html_lower
        
        # Check for responsive CSS
        has_media_queries = '@media' in html
        
        # Check for mobile-specific frameworks
        mobile_frameworks = [
            'bootstrap', 'foundation', 'materialize',
            'responsive', 'mobile-first', 'flexbox', 'grid'
        ]
        has_mobile_framework = any(fw in html_lower for fw in mobile_frameworks)
        
        # Score mobile-friendliness
        score = sum([has_viewport, has_media_queries, has_mobile_framework])
        
        if score >= 2:
            return True
        elif score == 0:
            return False
        return None  # Uncertain

    def _detect_technologies(self, html: str, headers: Optional[Dict] = None) -> List[str]:
        """Detect website technologies."""
        techs = []
        
        if not html:
            return techs
            
        html_lower = html.lower()
        
        # CMS detection
        if 'wp-content' in html_lower or 'wordpress' in html_lower:
            techs.append("WordPress")
        if 'drupal' in html_lower:
            techs.append("Drupal")
        if 'joomla' in html_lower:
            techs.append("Joomla")
        if 'shopify' in html_lower:
            techs.append("Shopify")
        if 'wix' in html_lower:
            techs.append("Wix")
        if 'squarespace' in html_lower:
            techs.append("Squarespace")
            
        # Framework detection
        if 'react' in html_lower or 'data-reactroot' in html:
            techs.append("React")
        if 'vue' in html_lower or 'data-v-' in html:
            techs.append("Vue.js")
        if 'angular' in html_lower:
            techs.append("Angular")
            
        # Analytics
        if 'google-analytics' in html_lower or 'gtag' in html_lower:
            techs.append("Google Analytics")
        if 'facebook-pixel' in html_lower:
            techs.append("Facebook Pixel")
            
        # From headers
        if headers:
            server = headers.get('server', '').lower()
            if 'nginx' in server:
                techs.append("Nginx")
            if 'apache' in server:
                techs.append("Apache")
                
            powered_by = headers.get('x-powered-by', '').lower()
            if 'php' in powered_by:
                techs.append("PHP")
            if 'asp.net' in powered_by:
                techs.append("ASP.NET")
                
        return techs

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, asyncio.TimeoutError)),
        stop=stop_after_attempt(settings.MAX_RETRIES),
        wait=wait_exponential(multiplier=settings.RETRY_DELAY_SECONDS, min=2, max=10),
        reraise=True,
    )
    async def _scrape_with_firecrawl(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> Optional[Dict[str, Any]]:
        """Scrape a website using Firecrawl API."""
        if not self.api_key:
            logger.error("Firecrawl API key not configured")
            raise ValueError("Firecrawl API key is required")

        api_url = f"{self.base_url}/scrape"
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "url": url,
            "formats": ["markdown", "html"],
            "onlyMainContent": False,
            "includeTags": ["a", "p", "span", "div"],
            "excludeTags": ["script", "style", "nav", "footer"],
        }
        
        try:
            response = await client.post(
                api_url,
                headers=headers,
                json=payload,
                timeout=self.timeout_seconds,
            )
            response.raise_for_status()
            
            data = response.json()
            
            if data.get("success"):
                return data.get("data", {})
            else:
                error_msg = data.get("error", "Unknown error")
                logger.warning("Firecrawl scrape failed", url=url, error=error_msg)
                return None
                
        except httpx.HTTPStatusError as e:
            logger.error(
                "Firecrawl HTTP error",
                status_code=e.response.status_code,
                url=url,
            )
            raise
        except Exception as e:
            logger.error("Firecrawl request failed", error=str(e), url=url)
            raise

    async def scrape_website(self, url: str) -> ScrapedData:
        """
        Scrape a website and extract contact information.
        
        Args:
            url: Website URL to scrape
            
        Returns:
            ScrapedData with extracted information
        """
        logger.info("Starting website scrape", url=url)
        
        if not url or not url.startswith("http"):
            return ScrapedData(
                url=url or "",
                error="Invalid URL",
            )

        # Ensure URL has scheme
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"

        async with httpx.AsyncClient(follow_redirects=True) as client:
            try:
                # Try Firecrawl first
                firecrawl_data = await self._scrape_with_firecrawl(client, url)
                
                if firecrawl_data:
                    # Extract from Firecrawl response
                    markdown = firecrawl_data.get("markdown", "")
                    html = firecrawl_data.get("html", "")
                    metadata = firecrawl_data.get("metadata", {})
                    
                    # Combine content for extraction
                    combined_text = f"{markdown}\n{html}"
                    
                    # Extract data
                    emails = self._extract_emails(combined_text)
                    phones = self._extract_phones(combined_text)
                    social_links = self._extract_social_links(combined_text, url)
                    
                    # Check mobile-friendly
                    is_mobile = self._check_mobile_friendly(html)
                    
                    # Detect technologies
                    techs = self._detect_technologies(html)
                    
                    logger.info(
                        "Website scraped successfully",
                        url=url,
                        emails_found=len(emails),
                        phones_found=len(phones),
                    )
                    
                    return ScrapedData(
                        url=url,
                        emails=emails,
                        phones=phones,
                        social_links=social_links,
                        title=metadata.get("title"),
                        description=metadata.get("description"),
                        is_mobile_friendly=is_mobile,
                        technologies=techs,
                        pages_scraped=1,
                        raw_data=firecrawl_data,
                    )
                else:
                    # Fallback to direct HTTP request
                    return await self._fallback_scrape(client, url)
                    
            except Exception as e:
                logger.error("Scrape failed", error=str(e), url=url)
                return ScrapedData(
                    url=url,
                    error=str(e),
                )

    async def _fallback_scrape(
        self,
        client: httpx.AsyncClient,
        url: str,
    ) -> ScrapedData:
        """Fallback scraping using direct HTTP request."""
        logger.info("Using fallback scraping", url=url)
        
        try:
            response = await client.get(url, timeout=self.timeout_seconds)
            response.raise_for_status()
            
            html = response.text
            headers = dict(response.headers)
            
            # Extract data
            emails = self._extract_emails(html)
            phones = self._extract_phones(html)
            social_links = self._extract_social_links(html, url)
            
            # Check mobile-friendly
            is_mobile = self._check_mobile_friendly(html)
            
            # Detect technologies
            techs = self._detect_technologies(html, headers)
            
            # Extract title
            title_match = re.search(r'<title[^>]*>(.*?)</title>', html, re.IGNORECASE | re.DOTALL)
            title = title_match.group(1).strip() if title_match else None
            
            # Extract description
            desc_match = re.search(
                r'<meta[^>]*name=["\']description["\'][^>]*content=["\']([^"\']*)["\']',
                html,
                re.IGNORECASE,
            )
            description = desc_match.group(1) if desc_match else None
            
            return ScrapedData(
                url=url,
                emails=emails,
                phones=phones,
                social_links=social_links,
                title=title,
                description=description,
                is_mobile_friendly=is_mobile,
                technologies=techs,
                pages_scraped=1,
            )
            
        except Exception as e:
            logger.error("Fallback scrape failed", error=str(e), url=url)
            return ScrapedData(
                url=url,
                error=str(e),
            )

    async def scrape_multiple(
        self,
        urls: List[str],
        max_concurrent: int = 5,
    ) -> List[ScrapedData]:
        """
        Scrape multiple websites concurrently.
        
        Args:
            urls: List of URLs to scrape
            max_concurrent: Maximum concurrent scrapes
            
        Returns:
            List of ScrapedData
        """
        logger.info("Starting batch scrape", count=len(urls))
        
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def scrape_with_limit(url: str) -> ScrapedData:
            async with semaphore:
                return await self.scrape_website(url)
        
        tasks = [scrape_with_limit(url) for url in urls if url]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions
        valid_results = []
        for result in results:
            if isinstance(result, ScrapedData):
                valid_results.append(result)
            else:
                logger.warning("Scrape task failed with exception", error=str(result))
                
        logger.info("Batch scrape completed", requested=len(urls), completed=len(valid_results))
        return valid_results
