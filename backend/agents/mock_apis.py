"""
Mock APIs for Local Testing
Simulates external services without real API calls
"""

import random
import string
from typing import List, Dict, Any
from datetime import datetime


def mock_serp_api_search(query: str, location: str = "USA") -> List[Dict[str, Any]]:
    """Mock SerpApi response for business search."""
    businesses = [
        {
            "title": f"{query.title()} Business #{i}",
            "snippet": f"Premium {query} service provider in {location}",
            "link": f"https://business{i}.example.com",
            "position": i + 1,
        }
        for i in range(1, 20)
    ]
    return businesses


def mock_firecrawl_scrape(url: str) -> Dict[str, Any]:
    """Mock Firecrawl website scraping."""
    return {
        "url": url,
        "title": f"Business Website - {url.split('/')[2]}",
        "content": f"""
        Welcome to our business website.
        Services: Premium offerings in our industry
        Contact: info@company.com | (555) 123-4567
        Location: New York, USA
        """,
        "metadata": {
            "email": f"info@{url.split('/')[2].replace('www.', '')}",
            "phone": f"(555) {random.randint(100, 999)}-{random.randint(1000, 9999)}",
        }
    }


def mock_extract_emails(text: str) -> List[str]:
    """Mock email extraction from text."""
    emails = []
    domains = ["gmail.com", "company.com", "business.org", "enterprise.net"]
    for _ in range(random.randint(1, 3)):
        name = "".join(random.choices(string.ascii_lowercase, k=6))
        domain = random.choice(domains)
        emails.append(f"{name}@{domain}")
    return emails


def mock_openrouter_analyze(leads_data: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Mock OpenRouter AI analysis for lead scoring and messages."""
    scored_leads = []
    
    for lead in leads_data:
        score = random.randint(60, 95)
        scored_leads.append({
            **lead,
            "score": score,
            "message": f"Hi {lead.get('name', 'there')}! I noticed your {lead.get('niche', 'business')} and thought we could collaborate.",
        })
    
    return {
        "analyzed": scored_leads,
        "total_leads": len(scored_leads),
        "timestamp": datetime.utcnow().isoformat(),
    }


# Test the functions
if __name__ == "__main__":
    print("Testing mock APIs...")
    print(mock_serp_api_search("restaurants", "New York"))
    print(mock_firecrawl_scrape("https://example.com"))
    print(mock_extract_emails("Contact us at contact@example.com"))
    print(mock_openrouter_analyze([{"name": "John", "niche": "restaurants"}]))
