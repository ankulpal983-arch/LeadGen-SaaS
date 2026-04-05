"""
LeadGen SaaS - Celery Tasks
Background task definitions for lead generation workflow
"""

import asyncio
from typing import Optional
from uuid import UUID

from celery import current_task
from celery.exceptions import SoftTimeLimitExceeded

from backend.agents.swarm import AgentSwarm, SwarmResult
from backend.config import settings
from backend.config.logger import get_logger
from backend.models.schemas import JobCreate, JobStatus
from backend.services.database import DatabaseService
from backend.services.storage import StorageService

from .celery_app import celery_app

logger = get_logger(__name__)


# ============== Task Utilities ==============

def get_event_loop():
    """Get or create an event loop."""
    try:
        return asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop


def run_async(coro):
    """Run an async coroutine in a sync context."""
    loop = get_event_loop()
    return loop.run_until_complete(coro)


def update_task_progress(progress: int, stage: str):
    """Update Celery task progress."""
    if current_task:
        current_task.update_state(
            state="PROGRESS",
            meta={
                "progress": progress,
                "stage": stage,
            },
        )


# ============== Lead Generation Task ==============

@celery_app.task(
    bind=True,
    name="backend.workers.tasks.generate_leads_task",
    queue="leadgen",
    max_retries=3,
    default_retry_delay=60,
)
def generate_leads_task(
    self,
    job_id: str,
    user_id: str,
    niche: str,
    location: str,
    max_results: int = 50,
    include_email_scrape: bool = True,
    score_leads: bool = True,
    generate_messages: bool = True,
) -> dict:
    """
    Celery task to generate leads using the Agent Swarm.
    
    Args:
        job_id: Job ID string
        user_id: User ID string
        niche: Business category
        location: Geographic location
        max_results: Maximum leads to generate
        include_email_scrape: Whether to scrape websites
        score_leads: Whether to score leads
        generate_messages: Whether to generate personalized messages
        
    Returns:
        Dict with task result
    """
    logger.info(
        "Starting lead generation task",
        job_id=job_id,
        user_id=user_id,
        niche=niche,
        location=location,
    )
    
    # Initialize services
    db = DatabaseService()
    storage = StorageService()
    
    try:
        # Update job status to processing
        run_async(db.update_job_status(
            job_id=UUID(job_id),
            status=JobStatus.PROCESSING,
            progress=0,
        ))
        
        # Create agent swarm
        swarm = AgentSwarm(db)
        
        # Define progress callback
        def progress_callback(progress: int, stage: str):
            update_task_progress(progress, stage)
            # Also update database
            asyncio.run_coroutine_threadsafe(
                db.update_job_status(
                    job_id=UUID(job_id),
                    status=JobStatus.PROCESSING,
                    progress=progress,
                ),
                get_event_loop(),
            )
        
        # Execute swarm
        result: SwarmResult = run_async(swarm.execute(
            job_id=UUID(job_id),
            user_id=UUID(user_id),
            niche=niche,
            location=location,
            max_results=max_results,
            include_email_scrape=include_email_scrape,
            score_leads=score_leads,
            generate_messages=generate_messages,
            progress_callback=progress_callback,
        ))
        
        if result.success:
            # Update job with lead count
            run_async(db.update_job_lead_count(
                job_id=UUID(job_id),
                total_leads=result.leads_generated,
            ))
            
            # Generate and upload CSV export
            if result.leads:
                leads = run_async(db.get_leads_by_job(UUID(job_id), limit=10000))
                
                if leads:
                    file_url = run_async(storage.upload_csv(
                        job_id=UUID(job_id),
                        leads=leads,
                    ))
                    
                    if file_url:
                        from backend.models.schemas import ExportCreate
                        
                        run_async(db.create_export(ExportCreate(
                            job_id=UUID(job_id),
                            file_name=f"leads_{job_id}.csv",
                            file_type="csv",
                            file_url=file_url,
                            file_size=0,  # Will be updated
                        )))
            
            logger.info(
                "Lead generation task completed successfully",
                job_id=job_id,
                leads_generated=result.leads_generated,
            )
            
            return {
                "success": True,
                "job_id": job_id,
                "leads_generated": result.leads_generated,
                "stages_completed": result.stages_completed,
                "metadata": result.metadata,
            }
        else:
            error_msg = "; ".join(result.errors) if result.errors else "Unknown error"
            
            run_async(db.update_job_status(
                job_id=UUID(job_id),
                status=JobStatus.FAILED,
                error_message=error_msg,
            ))
            
            logger.error(
                "Lead generation task failed",
                job_id=job_id,
                errors=result.errors,
            )
            
            return {
                "success": False,
                "job_id": job_id,
                "errors": result.errors,
            }
            
    except SoftTimeLimitExceeded:
        error_msg = "Task exceeded time limit"
        logger.error(error_msg, job_id=job_id)
        
        run_async(db.update_job_status(
            job_id=UUID(job_id),
            status=JobStatus.FAILED,
            error_message=error_msg,
        ))
        
        return {
            "success": False,
            "job_id": job_id,
            "errors": [error_msg],
        }
        
    except Exception as e:
        error_msg = f"Task failed with exception: {str(e)}"
        logger.exception("Lead generation task failed", job_id=job_id)
        
        run_async(db.update_job_status(
            job_id=UUID(job_id),
            status=JobStatus.FAILED,
            error_message=error_msg,
        ))
        
        # Retry if appropriate
        if self.request.retries < self.max_retries:
            logger.info("Retrying task", job_id=job_id, retry_count=self.request.retries + 1)
            raise self.retry(exc=e, countdown=60)
        
        return {
            "success": False,
            "job_id": job_id,
            "errors": [error_msg],
        }


# ============== Individual Agent Tasks (for granular control) ==============

@celery_app.task(
    bind=True,
    name="backend.workers.tasks.scrape_website_task",
    queue="scraping",
    max_retries=3,
)
def scrape_website_task(self, url: str) -> dict:
    """
    Task to scrape a single website.
    
    Args:
        url: Website URL to scrape
        
    Returns:
        Dict with scraped data
    """
    from backend.agents.deep_scraper import DeepScraperAgent
    
    logger.info("Starting website scrape task", url=url)
    
    scraper = DeepScraperAgent()
    
    try:
        result = run_async(scraper.scrape_website(url))
        
        return {
            "success": result.error is None,
            "url": result.url,
            "emails": result.emails,
            "phones": result.phones,
            "social_links": result.social_links,
            "error": result.error,
        }
        
    except Exception as e:
        logger.error("Website scrape task failed", url=url, error=str(e))
        
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=30)
        
        return {
            "success": False,
            "url": url,
            "error": str(e),
        }


@celery_app.task(
    bind=True,
    name="backend.workers.tasks.analyze_lead_task",
    queue="analysis",
    max_retries=2,
)
def analyze_lead_task(self, lead_data: dict) -> dict:
    """
    Task to analyze a single lead.
    
    Args:
        lead_data: Lead data to analyze
        
    Returns:
        Dict with analysis results
    """
    from backend.agents.intelligence import IntelligenceAgent
    
    logger.info("Starting lead analysis task", business=lead_data.get("business_name"))
    
    agent = IntelligenceAgent()
    
    try:
        result = run_async(agent.analyze_lead(
            business_name=lead_data.get("business_name", ""),
            category=lead_data.get("category"),
            has_website=lead_data.get("has_website", True),
            website_data=lead_data.get("website_data"),
            generate_message=lead_data.get("generate_message", True),
        ))
        
        return {
            "success": True,
            "score": result.score,
            "score_reasons": result.score_reasons,
            "personalized_message": result.personalized_message,
            "pain_points": result.pain_points,
            "opportunities": result.opportunities,
        }
        
    except Exception as e:
        logger.error("Lead analysis task failed", error=str(e))
        
        if self.request.retries < self.max_retries:
            raise self.retry(exc=e, countdown=30)
        
        return {
            "success": False,
            "error": str(e),
        }


# ============== Export Tasks ==============

@celery_app.task(
    bind=True,
    name="backend.workers.tasks.export_leads_task",
    queue="leadgen",
)
def export_leads_task(self, job_id: str, format: str = "csv") -> dict:
    """
    Task to export leads to a file.
    
    Args:
        job_id: Job ID to export
        format: Export format (csv, xlsx)
        
    Returns:
        Dict with export result
    """
    db = DatabaseService()
    storage = StorageService()
    
    logger.info("Starting leads export task", job_id=job_id, format=format)
    
    try:
        # Get leads
        leads = run_async(db.get_leads_by_job(UUID(job_id), limit=10000))
        
        if not leads:
            return {
                "success": False,
                "error": "No leads found for export",
            }
        
        # Upload to storage
        file_url = run_async(storage.upload_csv(
            job_id=UUID(job_id),
            leads=leads,
        ))
        
        if file_url:
            from backend.models.schemas import ExportCreate
            
            run_async(db.create_export(ExportCreate(
                job_id=UUID(job_id),
                file_name=f"leads_{job_id}.{format}",
                file_type=format,
                file_url=file_url,
                file_size=0,
            )))
            
            return {
                "success": True,
                "job_id": job_id,
                "file_url": file_url,
                "leads_count": len(leads),
            }
        else:
            return {
                "success": False,
                "error": "Failed to upload export file",
            }
            
    except Exception as e:
        logger.error("Export task failed", job_id=job_id, error=str(e))
        return {
            "success": False,
            "error": str(e),
        }
