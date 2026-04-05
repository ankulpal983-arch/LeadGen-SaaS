"""
LeadGen SaaS - Agent Swarm Orchestrator
Coordinates multiple agents to execute lead generation workflows
"""

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional
from uuid import UUID

from backend.agents.deep_scraper import DeepScraperAgent, ScrapedData
from backend.agents.intelligence import IntelligenceAgent, LeadAnalysis
from backend.agents.prospector import BusinessInfo, ProspectorAgent
from backend.config import settings
from backend.config.logger import get_logger
from backend.models.schemas import JobStatus, Lead, LeadCreate
from backend.services.database import DatabaseService

logger = get_logger(__name__)


@dataclass
class SwarmResult:
    """Result from the agent swarm execution."""
    success: bool
    leads_generated: int = 0
    leads: List[LeadCreate] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    stages_completed: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class AgentSwarm:
    """
    Orchestrates multiple agents to execute lead generation workflows.
    
    The swarm consists of:
    1. Prospector Agent - Finds businesses from Google Maps
    2. Deep Scraper Agent - Scrapes websites for contact info
    3. Intelligence Agent - Analyzes and scores leads
    
    Features:
    - Coordinates agent execution in pipeline fashion
    - Provides progress updates via callbacks
    - Handles errors and retries
    - Saves results to database
    """

    def __init__(self, db_service: DatabaseService):
        """Initialize the Agent Swarm."""
        self.prospector = ProspectorAgent()
        self.scraper = DeepScraperAgent()
        self.intelligence = IntelligenceAgent()
        self.db = db_service
        
        logger.info("AgentSwarm initialized")

    async def execute(
        self,
        job_id: UUID,
        user_id: UUID,
        niche: str,
        location: str,
        max_results: int = 50,
        include_email_scrape: bool = True,
        score_leads: bool = True,
        generate_messages: bool = True,
        progress_callback: Optional[Callable[[int, str], None]] = None,
    ) -> SwarmResult:
        """
        Execute the full lead generation workflow.
        
        Args:
            job_id: Job ID for tracking
            user_id: User ID for lead ownership
            niche: Business category to search
            location: Geographic location
            max_results: Maximum leads to generate
            include_email_scrape: Whether to scrape websites
            score_leads: Whether to score leads with AI
            generate_messages: Whether to generate personalized messages
            progress_callback: Callback for progress updates (progress_pct, stage)
            
        Returns:
            SwarmResult with generated leads
        """
        result = SwarmResult(success=False)
        
        try:
            # Stage 1: Prospect businesses
            await self._update_progress(progress_callback, 5, "prospecting")
            await self._update_job_status(job_id, JobStatus.PROCESSING, 5)
            
            businesses = await self._run_prospector(niche, location, max_results)
            
            if not businesses:
                result.errors.append("No businesses found")
                return result
                
            result.stages_completed.append("prospecting")
            result.metadata["businesses_found"] = len(businesses)
            
            logger.info(
                "Prospecting complete",
                job_id=str(job_id),
                businesses=len(businesses),
            )
            
            # Stage 2: Scrape websites (if enabled)
            scraped_data_map: Dict[str, ScrapedData] = {}
            
            if include_email_scrape:
                await self._update_progress(progress_callback, 20, "scraping")
                await self._update_job_status(job_id, JobStatus.SCRAPING, 20)
                
                websites = [b.website for b in businesses if b.website]
                
                if websites:
                    scraped_results = await self._run_scraper(websites)
                    
                    # Map results to businesses
                    for business in businesses:
                        if business.website:
                            for scraped in scraped_results:
                                if scraped.url in business.website or business.website in scraped.url:
                                    scraped_data_map[business.name] = scraped
                                    break
                                    
                result.stages_completed.append("scraping")
                result.metadata["websites_scraped"] = len(scraped_data_map)
                
                logger.info(
                    "Scraping complete",
                    job_id=str(job_id),
                    scraped=len(scraped_data_map),
                )
            
            # Stage 3: Analyze and score leads
            await self._update_progress(progress_callback, 60, "analyzing")
            await self._update_job_status(job_id, JobStatus.ANALYZING, 60)
            
            leads = await self._run_intelligence(
                job_id=job_id,
                businesses=businesses,
                scraped_data_map=scraped_data_map,
                score_leads=score_leads,
                generate_messages=generate_messages,
            )
            
            result.stages_completed.append("analyzing")
            result.metadata["leads_analyzed"] = len(leads)
            
            logger.info(
                "Analysis complete",
                job_id=str(job_id),
                leads=len(leads),
            )
            
            # Stage 4: Save leads to database
            await self._update_progress(progress_callback, 90, "saving")
            
            saved_count = await self._save_leads(leads)
            
            result.stages_completed.append("saving")
            result.leads_generated = saved_count
            result.leads = leads
            result.success = True
            
            await self._update_job_status(job_id, JobStatus.COMPLETED, 100)
            await self._update_progress(progress_callback, 100, "completed")
            
            logger.info(
                "Swarm execution complete",
                job_id=str(job_id),
                leads_saved=saved_count,
            )
            
        except Exception as e:
            error_msg = f"Swarm execution failed: {str(e)}"
            logger.error(error_msg, job_id=str(job_id))
            result.errors.append(error_msg)
            await self._update_job_status(job_id, JobStatus.FAILED, error_message=error_msg)
            
        return result

    async def _run_prospector(
        self,
        niche: str,
        location: str,
        max_results: int,
    ) -> List[BusinessInfo]:
        """Run the Prospector Agent."""
        logger.info("Running Prospector Agent", niche=niche, location=location)
        
        try:
            businesses = await self.prospector.search_businesses(
                niche=niche,
                location=location,
                max_results=max_results,
            )
            return businesses
            
        except Exception as e:
            logger.error("Prospector Agent failed", error=str(e))
            raise

    async def _run_scraper(
        self,
        urls: List[str],
    ) -> List[ScrapedData]:
        """Run the Deep Scraper Agent."""
        logger.info("Running Deep Scraper Agent", urls=len(urls))
        
        try:
            results = await self.scraper.scrape_multiple(
                urls=urls,
                max_concurrent=5,
            )
            return results
            
        except Exception as e:
            logger.error("Deep Scraper Agent failed", error=str(e))
            # Return empty results - don't fail the whole workflow
            return []

    async def _run_intelligence(
        self,
        job_id: UUID,
        businesses: List[BusinessInfo],
        scraped_data_map: Dict[str, ScrapedData],
        score_leads: bool,
        generate_messages: bool,
    ) -> List[LeadCreate]:
        """Run the Intelligence Agent on all leads."""
        logger.info("Running Intelligence Agent", businesses=len(businesses))
        
        leads: List[LeadCreate] = []
        
        for business in businesses:
            try:
                scraped = scraped_data_map.get(business.name)
                has_website = bool(business.website)
                
                # Prepare website data
                website_data = None
                if scraped:
                    website_data = {
                        "emails": scraped.emails,
                        "phones": scraped.phones,
                        "title": scraped.title,
                        "description": scraped.description,
                        "technologies": scraped.technologies,
                        "is_mobile_friendly": scraped.is_mobile_friendly,
                    }
                
                # Get analysis
                if score_leads:
                    analysis = await self.intelligence.analyze_lead(
                        business_name=business.name,
                        category=business.category,
                        has_website=has_website,
                        website_data=website_data,
                        generate_message=generate_messages,
                    )
                else:
                    # Default analysis
                    score, reasons = self.intelligence.calculate_base_score(
                        has_website, website_data
                    )
                    analysis = LeadAnalysis(
                        score=score,
                        score_reasons=reasons,
                    )
                
                # Get best email
                best_email = None
                if scraped and scraped.emails:
                    validation = self.intelligence.validate_emails(scraped.emails)
                    if validation["valid"]:
                        best_email = validation["valid"][0]
                    elif validation["personal"]:
                        best_email = validation["personal"][0]
                
                # Get best phone
                best_phone = None
                if scraped and scraped.phones:
                    best_phone = scraped.phones[0]
                elif business.phone:
                    best_phone = business.phone
                
                # Create lead
                lead = LeadCreate(
                    job_id=job_id,
                    business_name=business.name,
                    address=business.address,
                    phone=best_phone,
                    email=best_email,
                    website=business.website,
                    rating=business.rating,
                    review_count=business.review_count,
                    category=business.category,
                    score=analysis.score,
                    score_reasons=analysis.score_reasons,
                    social_links=scraped.social_links if scraped else None,
                    personalized_message=analysis.personalized_message,
                    raw_data={
                        "business_raw": business.raw_data,
                        "scraped_raw": scraped.raw_data if scraped else None,
                    } if business.raw_data or (scraped and scraped.raw_data) else None,
                )
                
                leads.append(lead)
                
            except Exception as e:
                logger.warning(
                    "Failed to analyze lead",
                    business=business.name,
                    error=str(e),
                )
                # Continue with other leads
                continue
        
        return leads

    async def _save_leads(self, leads: List[LeadCreate]) -> int:
        """Save leads to the database."""
        if not leads:
            return 0
            
        try:
            # Use batch insert for efficiency
            saved = await self.db.create_leads_batch(leads)
            return saved
            
        except Exception as e:
            logger.error("Failed to save leads", error=str(e))
            # Try saving one by one as fallback
            saved = 0
            for lead in leads:
                try:
                    result = await self.db.create_lead(lead)
                    if result:
                        saved += 1
                except Exception:
                    continue
            return saved

    async def _update_progress(
        self,
        callback: Optional[Callable[[int, str], None]],
        progress: int,
        stage: str,
    ) -> None:
        """Update progress via callback."""
        if callback:
            try:
                callback(progress, stage)
            except Exception as e:
                logger.warning("Progress callback failed", error=str(e))

    async def _update_job_status(
        self,
        job_id: UUID,
        status: JobStatus,
        progress: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> None:
        """Update job status in database."""
        try:
            await self.db.update_job_status(
                job_id=job_id,
                status=status,
                progress=progress,
                error_message=error_message,
            )
        except Exception as e:
            logger.warning("Failed to update job status", error=str(e))

    async def execute_streaming(
        self,
        job_id: UUID,
        user_id: UUID,
        niche: str,
        location: str,
        max_results: int = 50,
        include_email_scrape: bool = True,
        score_leads: bool = True,
        generate_messages: bool = True,
    ):
        """
        Execute the swarm with streaming updates.
        
        Yields progress updates as they happen.
        """
        progress = {"value": 0, "stage": "starting"}
        
        def progress_callback(value: int, stage: str):
            progress["value"] = value
            progress["stage"] = stage
        
        # Run execution in background
        task = asyncio.create_task(
            self.execute(
                job_id=job_id,
                user_id=user_id,
                niche=niche,
                location=location,
                max_results=max_results,
                include_email_scrape=include_email_scrape,
                score_leads=score_leads,
                generate_messages=generate_messages,
                progress_callback=progress_callback,
            )
        )
        
        # Stream progress updates
        last_progress = 0
        while not task.done():
            await asyncio.sleep(0.5)
            
            if progress["value"] != last_progress:
                last_progress = progress["value"]
                yield {
                    "type": "progress",
                    "progress": progress["value"],
                    "stage": progress["stage"],
                }
        
        # Get final result
        result = await task
        
        yield {
            "type": "complete",
            "success": result.success,
            "leads_generated": result.leads_generated,
            "errors": result.errors,
        }
