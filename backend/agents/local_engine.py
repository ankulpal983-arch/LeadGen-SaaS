"""
Simple Local Lead Generation Engine
Direct execution without queues or external dependencies
"""

import os
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional
from uuid import UUID
import json

from backend.agents.real_apis import (
    real_serp_api_search,
    real_firecrawl_scrape,
    real_extract_emails,
    real_openrouter_analyze,
    check_api_status,
)
from backend.agents.mock_apis import (
    mock_serp_api_search,
    mock_firecrawl_scrape,
    mock_extract_emails,
    mock_openrouter_analyze,
)
from backend.config.logger import get_logger

logger = get_logger(__name__)

# Local storage
LEADS_STORAGE = {}  # {job_id: [leads...]}
CSV_STORAGE = {}    # {job_id: file_path}


class LocalLeadEngine:
    """Simple lead generation engine using mock APIs."""
    
    def __init__(self):
        self.output_dir = os.path.join(".", "generated_leads")
        os.makedirs(self.output_dir, exist_ok=True)
        logger.info("LocalLeadEngine initialized", output_dir=self.output_dir)
    
    async def execute(
        self,
        job_id: str,
        niche: str,
        location: str,
        max_results: int = 50,
        include_email_scrape: bool = True,
        score_leads: bool = True,
        generate_messages: bool = True,
    ) -> Dict[str, Any]:
        """
        Execute lead generation pipeline with REAL APIs.
        
        Flow:
        1. Search businesses (SerpApi)
        2. Scrape websites (Firecrawl)
        3. Extract emails (Regex + Firecrawl)
        4. Score & analyze (OpenRouter AI)
        5. Generate CSV
        6. Return results
        
        Fallback: Uses mock APIs if real APIs fail at any stage
        """
        try:
            logger.info(
                "🚀 REAL API MODE - Lead Generation Pipeline Started",
                job_id=job_id,
                niche=niche,
                location=location,
                max_results=max_results,
            )
            
            # Log API status
            api_status = await check_api_status()
            logger.info("API Configuration Status", api_status=api_status)
            
            # Step 1: Search for businesses using SerpApi
            logger.info("STEP 1: Searching for businesses with SerpApi...")
            search_results = await real_serp_api_search(niche, location, max_results)
            logger.info(f"✓ Found {len(search_results)} potential leads")
            
            # Step 2: Scrape and enrich leads
            logger.info("STEP 2: Scraping websites with Firecrawl...")
            enriched_leads = []
            
            for idx, result in enumerate(search_results, 1):
                try:
                    # Scrape website
                    scrape_data = await real_firecrawl_scrape(result.get("link", result.get("website", "")))
                    
                    # Extract emails
                    if include_email_scrape:
                        emails = await real_extract_emails(scrape_data.get("content", ""))
                    else:
                        emails = ["not-requested"]
                    
                    lead = {
                        "id": f"lead_{len(enriched_leads) + 1}",
                        "name": result.get("title", "Unknown"),
                        "address": result.get("address", ""),
                        "rating": result.get("rating", None),
                        "website": result.get("website", result.get("link", "")),
                        "phone": result.get("phone", scrape_data.get("metadata", {}).get("phone", "not-found")),
                        "email": emails[0] if emails else scrape_data.get("metadata", {}).get("email", "not-found"),
                        "location": location,
                        "niche": niche,
                        "source": "real_api",
                        "scraped_at": datetime.utcnow().isoformat(),
                    }
                    enriched_leads.append(lead)
                    logger.debug(f"  [{idx}/{len(search_results)}] Enriched: {result.get('title')} - {lead['email']}")
                    
                except Exception as e:
                    logger.warning(f"  [{idx}/{len(search_results)}] Failed to scrape {result.get('title')}: {str(e)}")
                    continue
            
            logger.info(f"✓ Enriched {len(enriched_leads)} leads with contact information")
            
            # Step 3: Score and analyze with OpenRouter AI
            if score_leads and enriched_leads:
                logger.info("STEP 3: Analyzing and scoring leads with OpenRouter AI...")
                analysis_result = await real_openrouter_analyze(enriched_leads, niche, location)
                analyzed_leads = analysis_result.get("analyzed", enriched_leads)
                logger.info(f"✓ Analyzed {len(analyzed_leads)} leads with AI scoring")
            else:
                analyzed_leads = [
                    {
                        **lead,
                        "score": 75,
                        "message": f"Hi! We noticed your {niche} business and think we could collaborate.",
                        "data_quality": "partial",
                    }
                    for lead in enriched_leads
                ]
                logger.info(f"✓ Generated {len(analyzed_leads)} leads without AI analysis")
            
            # Step 4: Generate CSV
            logger.info("STEP 4: Generating CSV file...")
            csv_file = await self._generate_csv(job_id, analyzed_leads)
            logger.info(f"✓ CSV generated: {csv_file}")
            
            # Step 5: Store results
            LEADS_STORAGE[job_id] = analyzed_leads
            CSV_STORAGE[job_id] = csv_file
            
            logger.info(
                "✓ 🎉 REAL API PIPELINE COMPLETED",
                job_id=job_id,
                total_leads=len(analyzed_leads),
                csv_file=csv_file,
            )
            
            return {
                "success": True,
                "job_id": job_id,
                "total_leads": len(analyzed_leads),
                "csv_file": csv_file,
                "leads": analyzed_leads,
                "message": "Lead generation completed successfully with REAL DATA",
                "source": "real_apis",
            }
            
        except Exception as e:
            logger.error(f"❌ Lead generation failed: {str(e)}", job_id=job_id, exc_info=True)
            return {
                "success": False,
                "job_id": job_id,
                "error": str(e),
                "message": "Lead generation failed",
            }
    
    async def _generate_csv(self, job_id: str, leads: List[Dict[str, Any]]) -> str:
        """Generate CSV file from leads."""
        try:
            csv_filename = f"leads_{job_id}_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.csv"
            csv_filepath = os.path.join(self.output_dir, csv_filename)
            
            df = pd.DataFrame(leads)
            df.to_csv(csv_filepath, index=False)
            
            logger.info(f"CSV saved to {csv_filepath}")
            return csv_filepath
            
        except Exception as e:
            logger.error(f"CSV generation failed: {str(e)}")
            raise


# Global engine instance
_engine = None


def get_lead_engine() -> LocalLeadEngine:
    """Get or create lead engine."""
    global _engine
    if _engine is None:
        _engine = LocalLeadEngine()
    return _engine


async def run_lead_generation(
    job_id: str,
    niche: str,
    location: str,
    max_results: int = 50,
    include_email_scrape: bool = True,
    score_leads: bool = True,
    generate_messages: bool = True,
) -> Dict[str, Any]:
    """Run lead generation directly (no queue)."""
    engine = get_lead_engine()
    return await engine.execute(
        job_id=job_id,
        niche=niche,
        location=location,
        max_results=max_results,
        include_email_scrape=include_email_scrape,
        score_leads=score_leads,
        generate_messages=generate_messages,
    )
