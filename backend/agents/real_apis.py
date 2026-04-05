"""
Real API Integrations for LeadGen
Connects to actual services with fallback to mock data
"""

import os
import re
import json
import httpx
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime
from urllib.parse import urljoin

from backend.config.logger import get_logger
from backend.agents.mock_apis import (
    mock_serp_api_search,
    mock_firecrawl_scrape,
    mock_extract_emails,
    mock_openrouter_analyze,
)

logger = get_logger(__name__)

# Load API keys from environment
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "")
FIRECRAWL_KEY = os.getenv("FIRECRAWL_KEY", "")
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini")

# API Endpoints
SERPAPI_URL = "https://serpapi.com/search"
FIRECRAWL_URL = "https://api.firecrawl.dev/v1/scrape"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


# ============================================================================
# SERPAPI INTEGRATION - Business Search via Google Maps
# ============================================================================

async def real_serp_api_search(
    niche: str, 
    location: str = "USA", 
    max_results: int = 20
) -> List[Dict[str, Any]]:
    """
    Search for businesses using SerpApi (Google Maps).
    
    Input:
      - niche: Business category (e.g., "restaurants", "plumbers")
      - location: Geographic location (e.g., "New York City", "NYC")
      - max_results: Maximum number of results to return
    
    Output:
      - List of dictionaries with: name, address, rating, website
      
    Fallback: Uses mock data if API fails
    """
    if not SERPAPI_KEY:
        logger.warning("SERPAPI_KEY not set, using mock data")
        return mock_serp_api_search(niche, location)[:max_results]
    
    try:
        logger.info(f"Calling SerpApi for: {niche} in {location}")
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            params = {
                "api_key": SERPAPI_KEY,
                "engine": "google_maps",
                "q": f"{niche} in {location}",
                "type": "search",
                "num": max_results,
            }
            
            response = await client.get(SERPAPI_URL, params=params)
            response.raise_for_status()
            data = response.json()
            
            results = []
            
            # Parse Google Maps results
            if "local_results" in data:
                for place in data["local_results"][:max_results]:
                    result = {
                        "title": place.get("title", "Unknown"),
                        "address": place.get("address", ""),
                        "rating": place.get("rating", None),
                        "reviews": place.get("review_count", 0),
                        "website": place.get("website", ""),
                        "link": place.get("website", f"https://goo.gl/maps/{place.get('place_id', 'unknown')}"),
                        "phone": place.get("phone", ""),
                        "type": place.get("type", niche),
                        "position": len(results) + 1,
                    }
                    results.append(result)
                    logger.debug(f"Found: {result['title']} - {result['address']}")
            
            logger.info(f"SerpApi returned {len(results)} results")
            
            if results:
                return results
            else:
                logger.warning("SerpApi returned no results, using mock data")
                return mock_serp_api_search(niche, location)[:max_results]
                
    except Exception as e:
        logger.error(f"SerpApi error: {str(e)}", exc_info=True)
        logger.info("Falling back to mock data for search")
        return mock_serp_api_search(niche, location)[:max_results]


# ============================================================================
# FIRECRAWL INTEGRATION - Website Scraping & Extraction
# ============================================================================

async def real_firecrawl_scrape(url: str) -> Dict[str, Any]:
    """
    Scrape website using Firecrawl.
    
    Input:
      - url: Website URL to scrape
    
    Output:
      - Dictionary with: url, title, content, extracted emails, phone, social links
      
    Fallback: Uses mock data if API fails
    """
    if not FIRECRAWL_KEY:
        logger.warning("FIRECRAWL_KEY not set, using mock data")
        return mock_firecrawl_scrape(url)
    
    if not url or not url.startswith("http"):
        logger.warning(f"Invalid URL: {url}")
        return mock_firecrawl_scrape(url)
    
    try:
        logger.info(f"Scraping with Firecrawl: {url}")
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            headers = {
                "Authorization": f"Bearer {FIRECRAWL_KEY}",
                "Content-Type": "application/json",
            }
            
            payload = {
                "url": url,
                "timeout": 30000,
                "waitFor": 2000,
                "onlyMainContent": True,
                "removeTags": ["script", "style", "nav", "footer"],
            }
            
            response = await client.post(
                FIRECRAWL_URL,
                json=payload,
                headers=headers,
                timeout=60.0
            )
            response.raise_for_status()
            data = response.json()
            
            if data.get("success") and "data" in data:
                content = data["data"]
                
                # Extract structured data
                result = {
                    "url": url,
                    "title": content.get("title", ""),
                    "content": content.get("markdown", content.get("content", "")),
                    "metadata": {
                        "email": _extract_email_from_content(content.get("markdown", "")),
                        "phone": _extract_phone_from_content(content.get("markdown", "")),
                    },
                    "links": content.get("links", [])[:10],
                    "source": "firecrawl",
                }
                
                logger.info(f"Successfully scraped: {url}")
                logger.debug(f"Found email: {result['metadata']['email']}")
                return result
            else:
                logger.warning(f"Firecrawl returned unsuccessful response for {url}")
                return mock_firecrawl_scrape(url)
                
    except Exception as e:
        logger.error(f"Firecrawl error for {url}: {str(e)}", exc_info=True)
        logger.info("Falling back to mock data for scraping")
        return mock_firecrawl_scrape(url)


# ============================================================================
# EMAIL & PHONE EXTRACTION
# ============================================================================

def _extract_email_from_content(text: str) -> Optional[str]:
    """Extract first valid email from text using regex."""
    try:
        # Email regex pattern
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        matches = re.findall(email_pattern, text)
        
        if matches:
            # Filter out common non-business emails
            for email in matches:
                domain = email.split("@")[1].lower()
                if domain not in ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com"]:
                    logger.debug(f"Extracted email: {email}")
                    return email
            
            # If only generic emails, return the first one
            if matches:
                return matches[0]
        
        return None
    except Exception as e:
        logger.debug(f"Email extraction error: {str(e)}")
        return None


def _extract_phone_from_content(text: str) -> Optional[str]:
    """Extract first valid phone number from text using regex."""
    try:
        # US Phone pattern
        phone_patterns = [
            r'\+?1?\s*\(?(\d{3})\)?[-.\s]?(\d{3})[-.\s]?(\d{4})',  # (555) 123-4567
            r'\+?1?\s*\d{3}[-.\s]?\d{3}[-.\s]?\d{4}',  # 555-123-4567
        ]
        
        for pattern in phone_patterns:
            matches = re.findall(pattern, text)
            if matches:
                logger.debug(f"Extracted phone: {matches[0]}")
                return f"({matches[0][0]}) {matches[0][1]}-{matches[0][2]}"
        
        return None
    except Exception as e:
        logger.debug(f"Phone extraction error: {str(e)}")
        return None


async def real_extract_emails(text: str, max_emails: int = 3) -> List[str]:
    """
    Extract emails from text.
    
    Input:
      - text: Text content to extract emails from
      - max_emails: Maximum emails to extract
    
    Output:
      - List of email addresses
    """
    try:
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        emails = list(set(re.findall(email_pattern, text)))  # Remove duplicates
        
        # Filter out common personal emails
        business_emails = [
            e for e in emails 
            if not any(domain in e.lower() for domain in ["gmail", "yahoo", "outlook", "hotmail"])
        ]
        
        if business_emails:
            result = business_emails[:max_emails]
            logger.debug(f"Extracted {len(result)} business emails")
            return result
        elif emails:
            result = emails[:max_emails]
            logger.debug(f"Extracted {len(result)} emails (generic)")
            return result
        else:
            logger.debug("No emails found in content")
            return await asyncio.to_thread(mock_extract_emails, text)
            
    except Exception as e:
        logger.error(f"Email extraction error: {str(e)}")
        return await asyncio.to_thread(mock_extract_emails, text)


# ============================================================================
# OPENROUTER INTEGRATION - AI Analysis & Lead Scoring
# ============================================================================

async def real_openrouter_analyze(
    leads_data: List[Dict[str, Any]],
    niche: str = "business",
    location: str = "USA"
) -> Dict[str, Any]:
    """
    Analyze and score leads using OpenRouter AI.
    
    Tasks:
      1. Validate and clean extracted data
      2. Verify/extract valid emails
      3. Generate personalized 1-line pitch
      4. Assign lead quality score (0-100)
    
    Input:
      - leads_data: List of leads with company info
      - niche: Business category for context
      - location: Geographic location for context
    
    Output:
      - List of leads with: score, message, data_quality
      
    Fallback: Uses mock data if API fails
    """
    if not OPENROUTER_API_KEY:
        logger.warning("OPENROUTER_API_KEY not set, using mock data")
        return await asyncio.to_thread(mock_openrouter_analyze, leads_data)
    
    try:
        logger.info(f"Analyzing {len(leads_data)} leads with OpenRouter")
        
        # Prepare context
        leads_text = "\n".join([
            f"- {lead.get('name', 'N/A')}: {lead.get('website', 'N/A')} | "
            f"Email: {lead.get('email', 'N/A')} | Phone: {lead.get('phone', 'N/A')}"
            for lead in leads_data[:10]  # Limit to first 10 for cost
        ])
        
        prompt = f"""You are a B2B lead quality analyzer. Analyze these leads and provide JSON response.

Business Category: {niche}
Location: {location}

LEADS:
{leads_text}

For each lead, provide JSON with:
1. "score": Lead quality score (0-100). High: email + phone, verified domain. Low: missing contact info.
2. "message": One-line personalized pitch (under 10 words). Start with "Hey" and mention their business.
3. "data_quality": "verified" | "partial" | "incomplete"
4. "interested": true/false (would this lead likely buy your {niche} service?)

Return ONLY valid JSON array, no markdown:
[{{"name": "...", "score": 85, "message": "...", "data_quality": "verified", "interested": true}}]"""

        async with httpx.AsyncClient(timeout=30.0) as client:
            headers = {
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "HTTP-Referer": "https://leadgen-saas.app",
                "X-Title": "LeadGen SaaS",
                "Content-Type": "application/json",
            }
            
            payload = {
                "model": OPENROUTER_MODEL,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are a B2B lead analysis expert. Return ONLY valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                "temperature": 0.3,
                "max_tokens": 2000,
            }
            
            response = await client.post(
                OPENROUTER_URL,
                json=payload,
                headers=headers,
                timeout=30.0
            )
            response.raise_for_status()
            data = response.json()
            
            if "choices" in data and len(data["choices"]) > 0:
                try:
                    # Extract JSON from response
                    response_text = data["choices"][0]["message"]["content"]
                    
                    # Try to parse JSON
                    ai_analysis = json.loads(response_text)
                    
                    # Merge AI analysis with original leads
                    analyzed_leads = []
                    for i, lead in enumerate(leads_data):
                        # Find matching analysis
                        analysis = next(
                            (a for a in ai_analysis if a.get("name") == lead.get("name")),
                            None
                        )
                        
                        if analysis:
                            lead.update({
                                "score": analysis.get("score", 75),
                                "message": analysis.get("message", f"Let's connect about {niche}."),
                                "data_quality": analysis.get("data_quality", "partial"),
                                "interested": analysis.get("interested", True),
                            })
                        else:
                            # Fallback if no matching analysis
                            lead.update({
                                "score": 75,
                                "message": f"Interested in {niche} services?",
                                "data_quality": "incomplete",
                                "interested": True,
                            })
                        analyzed_leads.append(lead)
                    
                    logger.info(f"OpenRouter analyzed {len(analyzed_leads)} leads")
                    
                    return {
                        "analyzed": analyzed_leads,
                        "total_leads": len(analyzed_leads),
                        "timestamp": datetime.utcnow().isoformat(),
                        "source": "openrouter",
                    }
                    
                except json.JSONDecodeError as e:
                    logger.error(f"Failed to parse OpenRouter JSON: {str(e)}")
                    logger.info("Falling back to mock analysis")
                    return await asyncio.to_thread(mock_openrouter_analyze, leads_data)
            else:
                logger.warning("OpenRouter returned empty response")
                return await asyncio.to_thread(mock_openrouter_analyze, leads_data)
                
    except Exception as e:
        logger.error(f"OpenRouter error: {str(e)}", exc_info=True)
        logger.info("Falling back to mock data for analysis")
        return await asyncio.to_thread(mock_openrouter_analyze, leads_data)


# ============================================================================
# API STATUS CHECK
# ============================================================================

async def check_api_status() -> Dict[str, bool]:
    """Check if all API keys are configured."""
    return {
        "serpapi": bool(SERPAPI_KEY),
        "firecrawl": bool(FIRECRAWL_KEY),
        "openrouter": bool(OPENROUTER_API_KEY),
        "all_configured": bool(SERPAPI_KEY and FIRECRAWL_KEY and OPENROUTER_API_KEY),
    }


if __name__ == "__main__":
    # Test real API functions
    import asyncio
    
    async def test():
        print("Testing Real API Integrations...")
        print("\nAPI Status:")
        status = await check_api_status()
        print(json.dumps(status, indent=2))
        
        print("\n1. Testing SerpApi Search...")
        results = await real_serp_api_search("restaurants", "New York", max_results=3)
        print(f"Found {len(results)} results")
        if results:
            print(f"Sample: {results[0]}")
        
        print("\n2. Testing Firecrawl Scrape...")
        if results and results[0].get("website"):
            scrape_data = await real_firecrawl_scrape(results[0]["website"])
            print(f"Scraped: {scrape_data.get('title')}")
            print(f"Email: {scrape_data['metadata'].get('email')}")
        
        print("\n3. Testing OpenRouter Analysis...")
        sample_leads = [
            {"name": "Test Business", "website": "https://test.com", "email": "contact@test.com"}
        ]
        analysis = await real_openrouter_analyze(sample_leads, "restaurants", "NYC")
        print(f"Analyzed {len(analysis['analyzed'])} leads")
        if analysis['analyzed']:
            print(f"Score: {analysis['analyzed'][0].get('score')}")
    
    asyncio.run(test())
