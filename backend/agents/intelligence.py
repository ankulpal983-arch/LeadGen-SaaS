import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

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
class LeadAnalysis:
    """Analysis result for a lead."""
    score: int  # 0-100
    score_reasons: List[str] = field(default_factory=list)
    is_website_outdated: Optional[bool] = None
    is_mobile_friendly: Optional[bool] = None
    personalized_message: Optional[str] = None
    suggested_approach: Optional[str] = None
    pain_points: List[str] = field(default_factory=list)
    opportunities: List[str] = field(default_factory=list)
    raw_analysis: Optional[Dict[str, Any]] = None


class IntelligenceAgent:
    """
    Agent responsible for AI-powered lead analysis using OpenRouter.
    
    Features:
    - Validates and cleans extracted emails
    - Scores leads based on website quality and other factors
    - Generates personalized sales messages
    - Identifies pain points and opportunities
    - Uses LLM for intelligent analysis
    """

    def __init__(self):
        """Initialize the Intelligence Agent."""
        self.api_key = settings.OPENROUTER_API_KEY
        self.model = settings.OPENROUTER_MODEL
        self.base_url = "https://openrouter.ai/api/v1"
        
        # Score thresholds
        self.score_no_website = settings.SCORE_NO_WEBSITE
        self.score_outdated = settings.SCORE_OUTDATED_WEBSITE
        self.score_mobile_unfriendly = settings.SCORE_MOBILE_UNFRIENDLY
        self.score_default = settings.SCORE_DEFAULT
        
        logger.info("IntelligenceAgent initialized", model=self.model)

    @retry(
        retry=retry_if_exception_type((httpx.HTTPError, asyncio.TimeoutError)),
        stop=stop_after_attempt(settings.MAX_RETRIES),
        wait=wait_exponential(multiplier=settings.RETRY_DELAY_SECONDS, min=2, max=10),
        reraise=True,
    )
    async def _call_llm(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 1000,
    ) -> Optional[str]:
        """Call the LLM via OpenRouter API."""
        if not self.api_key:
            logger.error("OpenRouter API key not configured")
            raise ValueError("OpenRouter API key is required")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://leadgen-pro.com",  # Required by OpenRouter
            "X-Title": "LeadGen Pro",  # Required by OpenRouter
        }
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=60.0,
                )
                response.raise_for_status()
                
                data = response.json()
                
                if "choices" in data and len(data["choices"]) > 0:
                    content = data["choices"][0].get("message", {}).get("content")
                    return content
                else:
                    logger.warning("LLM response missing choices", response=data)
                    return None
                    
            except httpx.HTTPStatusError as e:
                logger.error(
                    "OpenRouter HTTP error",
                    status_code=e.response.status_code,
                    response=e.response.text[:500],
                )
                raise
            except Exception as e:
                logger.error("OpenRouter request failed", error=str(e))
                raise

    def _validate_email(self, email: str) -> tuple[bool, Optional[str]]:
        """
        Validate an email address.
        
        Returns:
            Tuple of (is_valid, reason_if_invalid)
        """
        if not email:
            return False, "Empty email"
            
        email = email.lower().strip()
        
        # Basic format check
        pattern = r'^[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}$'
        if not re.match(pattern, email):
            return False, "Invalid format"
            
        # Check for common fake/test emails
        fake_patterns = [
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
        
        for pattern in fake_patterns:
            if re.search(pattern, email):
                return False, "Suspicious pattern detected"
                
        # Check MX domain (basic)
        domain = email.split('@')[-1]
        
        # Exclude common personal email providers for B2B
        personal_domains = [
            'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com',
            'aol.com', 'icloud.com', 'protonmail.com', 'yandex.com',
        ]
        
        if domain in personal_domains:
            # Personal emails are valid but less valuable for B2B
            return True, None  # Still valid, just note it
            
        return True, None

    def validate_emails(self, emails: List[str]) -> Dict[str, List[str]]:
        """
        Validate multiple emails and categorize them.
        
        Returns:
            Dict with 'valid', 'invalid', 'personal' keys
        """
        result = {
            "valid": [],
            "invalid": [],
            "personal": [],
        }
        
        personal_domains = {
            'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com',
            'aol.com', 'icloud.com', 'protonmail.com', 'yandex.com',
            'mail.com', 'live.com', 'msn.com',
        }
        
        seen = set()
        
        for email in emails:
            email = email.lower().strip()
            
            if email in seen:
                continue
            seen.add(email)
            
            is_valid, reason = self._validate_email(email)
            
            if not is_valid:
                result["invalid"].append(f"{email} ({reason})")
                continue
                
            domain = email.split('@')[-1]
            if domain in personal_domains:
                result["personal"].append(email)
            else:
                result["valid"].append(email)
                
        return result

    def calculate_base_score(
        self,
        has_website: bool,
        website_data: Optional[Dict[str, Any]] = None,
    ) -> tuple[int, List[str]]:
        """
        Calculate base lead score based on website analysis.
        
        Returns:
            Tuple of (score, reasons)
        """
        score = self.score_default
        reasons = []
        
        if not has_website:
            score = self.score_no_website
            reasons.append("No website - high opportunity for web development services")
            return score, reasons
            
        if website_data:
            # Check mobile-friendliness
            is_mobile = website_data.get("is_mobile_friendly")
            if is_mobile is False:
                score = max(score, self.score_mobile_unfriendly)
                reasons.append("Website not mobile-friendly - opportunity for redesign")
                
            # Check for outdated technology
            techs = website_data.get("technologies", [])
            outdated_techs = ["Flash", "Frames", "Tables for layout"]
            found_outdated = [t for t in outdated_techs if t in techs]
            if found_outdated:
                score = max(score, self.score_outdated)
                reasons.append(f"Outdated technology detected: {', '.join(found_outdated)}")
                
            # Check if website has contact info
            has_email = bool(website_data.get("emails"))
            has_phone = bool(website_data.get("phones"))
            
            if not has_email and not has_phone:
                score = max(score, self.score_outdated)
                reasons.append("No contact information on website")
                
        return score, reasons

    async def analyze_lead(
        self,
        business_name: str,
        category: Optional[str] = None,
        has_website: bool = True,
        website_data: Optional[Dict[str, Any]] = None,
        generate_message: bool = True,
    ) -> LeadAnalysis:
        """
        Analyze a lead using AI and generate insights.
        
        Args:
            business_name: Name of the business
            category: Business category/niche
            has_website: Whether the business has a website
            website_data: Scraped website data
            generate_message: Whether to generate a personalized message
            
        Returns:
            LeadAnalysis with score and insights
        """
        # Calculate base score
        score, reasons = self.calculate_base_score(has_website, website_data)
        
        # Validate emails if present
        valid_emails = []
        if website_data and website_data.get("emails"):
            email_validation = self.validate_emails(website_data["emails"])
            valid_emails = email_validation["valid"]
            
        # If no valid emails found, boost score
        if has_website and not valid_emails:
            score = max(score, self.score_outdated)
            reasons.append("Website exists but no valid business email found")
            
        # Generate AI insights if enabled
        if generate_message and self.api_key:
            try:
                ai_analysis = await self._generate_ai_insights(
                    business_name=business_name,
                    category=category,
                    has_website=has_website,
                    website_data=website_data,
                )
                
                if ai_analysis:
                    # Merge AI insights
                    if ai_analysis.get("personalized_message"):
                        personalized_message = ai_analysis["personalized_message"]
                    else:
                        personalized_message = None
                        
                    pain_points = ai_analysis.get("pain_points", [])
                    opportunities = ai_analysis.get("opportunities", [])
                    
                    # Adjust score based on AI analysis
                    if ai_analysis.get("is_outdated"):
                        score = max(score, self.score_outdated)
                        reasons.append("AI analysis: Website appears outdated")
                        
            except Exception as e:
                logger.error("AI analysis failed", error=str(e))
                personalized_message = None
                pain_points = []
                opportunities = []
        else:
            personalized_message = None
            pain_points = []
            opportunities = []
            
        # Generate default message if AI failed or disabled
        if not personalized_message:
            personalized_message = self._generate_default_message(
                business_name=business_name,
                category=category,
                has_website=has_website,
            )
            
        return LeadAnalysis(
            score=min(100, max(0, score)),
            score_reasons=reasons,
            is_website_outdated=not has_website or score >= self.score_outdated,
            is_mobile_friendly=website_data.get("is_mobile_friendly") if website_data else None,
            personalized_message=personalized_message,
            pain_points=pain_points,
            opportunities=opportunities,
        )

    async def _generate_ai_insights(
        self,
        business_name: str,
        category: Optional[str],
        has_website: bool,
        website_data: Optional[Dict[str, Any]],
    ) -> Optional[Dict[str, Any]]:
        """Generate AI-powered insights for a lead."""
        
        website_info = ""
        if website_data:
            website_info = f"""
Website Information:
- Title: {website_data.get('title', 'N/A')}
- Description: {website_data.get('description', 'N/A')}
- Technologies: {', '.join(website_data.get('technologies', []))}
- Mobile Friendly: {website_data.get('is_mobile_friendly', 'Unknown')}
- Has Contact Email: {bool(website_data.get('emails'))}
- Has Phone: {bool(website_data.get('phones'))}
"""

        prompt = f"""Analyze this business as a potential lead for web development/digital marketing services.

Business: {business_name}
Category: {category or 'Unknown'}
Has Website: {has_website}
{website_info}

Provide a JSON response with:
1. "is_outdated": true/false - Is the website outdated or poorly designed?
2. "personalized_message": A short, personalized 1-2 sentence outreach message
3. "pain_points": List of 2-3 likely pain points this business faces
4. "opportunities": List of 2-3 opportunities for improvement

Format: {{"is_outdated": boolean, "personalized_message": string, "pain_points": [string], "opportunities": [string]}}"""

        messages = [
            {
                "role": "system",
                "content": "You are a lead generation expert. Analyze businesses and provide actionable insights in JSON format."
            },
            {
                "role": "user",
                "content": prompt,
            }
        ]
        
        try:
            response = await self._call_llm(messages, temperature=0.7, max_tokens=800)
            
            if response:
                # Extract JSON from response
                json_match = re.search(r'\{.*\}', response, re.DOTALL)
                if json_match:
                    return json.loads(json_match.group())
                    
        except Exception as e:
            logger.error("Failed to generate AI insights", error=str(e))
            
        return None

    def _generate_default_message(
        self,
        business_name: str,
        category: Optional[str],
        has_website: bool,
    ) -> str:
        """Generate a default personalized message."""
        if not has_website:
            return f"Hi {business_name}, I noticed you don't have a website yet. I'd love to help {category or 'your business'} establish a strong online presence. Can we chat?"
        else:
            return f"Hi {business_name}, I came across {category or 'your business'} and was impressed. I have some ideas on how to improve your online presence. Would you be open to a quick chat?"

    async def analyze_leads_batch(
        self,
        leads_data: List[Dict[str, Any]],
        max_concurrent: int = 10,
    ) -> List[LeadAnalysis]:
        """
        Analyze multiple leads concurrently.
        
        Args:
            leads_data: List of lead data dictionaries
            max_concurrent: Maximum concurrent analyses
            
        Returns:
            List of LeadAnalysis
        """
        import asyncio
        
        logger.info("Starting batch lead analysis", count=len(leads_data))
        
        semaphore = asyncio.Semaphore(max_concurrent)
        
        async def analyze_with_limit(data: Dict[str, Any]) -> LeadAnalysis:
            async with semaphore:
                return await self.analyze_lead(
                    business_name=data.get("business_name", ""),
                    category=data.get("category"),
                    has_website=data.get("has_website", True),
                    website_data=data.get("website_data"),
                    generate_message=data.get("generate_message", True),
                )
        
        tasks = [analyze_with_limit(data) for data in leads_data]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Filter out exceptions and return valid analyses
        valid_results = []
        for result in results:
            if isinstance(result, LeadAnalysis):
                valid_results.append(result)
            else:
                logger.warning("Lead analysis failed", error=str(result))
                # Return default analysis
                valid_results.append(LeadAnalysis(score=50))
                
        logger.info("Batch lead analysis completed", count=len(valid_results))
        return valid_results
