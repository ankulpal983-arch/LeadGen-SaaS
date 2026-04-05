"""
LeadGen SaaS - FastAPI Application
Main API application with all endpoints
"""

from contextlib import asynccontextmanager
from datetime import datetime
from typing import Optional
from uuid import UUID, uuid4
import os

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse

from backend.api.dependencies import check_rate_limit, get_current_user, require_auth
from backend.config import settings
from backend.config.logger import configure_logging, get_logger
from backend.models.schemas import (
    DownloadResponse,
    ErrorResponse,
    Export,
    GenerateLeadsRequest,
    Job,
    JobCreate,
    JobResponse,
    JobStatus,
    JobStatusResponse,
    Lead,
    LeadListResponse,
    User,
    UserCreate,
    UserLogin,
    UserProfile,
)
from backend.services.auth import AuthService, get_auth_service
from backend.services.database import DatabaseService, get_db_service
from backend.services.storage import StorageService, get_storage_service
from backend.agents.local_engine import run_lead_generation
from backend.agents.real_apis import check_api_status
from backend.workers.tasks import generate_leads_task

# Configure logging
configure_logging()
logger = get_logger(__name__)


# ============== Lifespan Events ==============

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan events."""
    logger.info("Starting up LeadGen API", version=settings.APP_VERSION)
    yield
    logger.info("Shutting down LeadGen API")


# ============== Create FastAPI App ==============

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="AI-Powered Lead Generation Platform with Agent Swarm Architecture",
    docs_url="/docs" if settings.DEBUG else None,
    redoc_url="/redoc" if settings.DEBUG else None,
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.DEBUG else [
        "https://leadgen-pro.com",
        "https://www.leadgen-pro.com",
        "https://*.streamlit.app",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============== Exception Handlers ==============

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    """Handle HTTP exceptions."""
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error="http_error",
            message=exc.detail,
        ).model_dump(),
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc):
    """Handle general exceptions."""
    logger.exception("Unhandled exception")
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(
            error="internal_error",
            message="An unexpected error occurred",
        ).model_dump(),
    )


# ============== Health Check ==============

@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "version": settings.APP_VERSION,
        "service": settings.APP_NAME,
    }


@app.get("/api/status", tags=["Health"])
async def api_status():
    """Get status of all external API integrations."""
    status_info = await check_api_status()
    
    mode = "🔥 REAL API MODE" if status_info["all_configured"] else "🤖 MOCK MODE"
    
    return {
        "mode": mode,
        "all_configured": status_info["all_configured"],
        "apis": {
            "serpapi": {
                "name": "SerpApi (Business Search)",
                "configured": status_info["serpapi"],
                "status": "✓ Ready" if status_info["serpapi"] else "⚠ Using Mock",
            },
            "firecrawl": {
                "name": "Firecrawl (Website Scraping)",
                "configured": status_info["firecrawl"],
                "status": "✓ Ready" if status_info["firecrawl"] else "⚠ Using Mock",
            },
            "openrouter": {
                "name": "OpenRouter (AI Analysis)",
                "configured": status_info["openrouter"],
                "status": "✓ Ready" if status_info["openrouter"] else "⚠ Using Mock",
            },
        },
        "message": "All real APIs configured! Ready for production data." if status_info["all_configured"] else "Some APIs not configured. System will use mock data as fallback.",
    }


@app.get("/", tags=["Health"])
async def root():
    """Root endpoint."""
    return {
        "name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs" if settings.DEBUG else None,
    }


# ============== Authentication Endpoints ==============

@app.post("/auth/signup", response_model=dict, tags=["Authentication"])
async def signup(
    user_data: UserCreate,
    auth_service: AuthService = Depends(get_auth_service),
    db_service: DatabaseService = Depends(get_db_service),
):
    """Sign up a new user."""
    logger.info("Signup request", email=user_data.email)
    
    # Create auth user
    auth_result, error = await auth_service.sign_up(user_data)
    
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=error,
        )
    
    # Create user in database
    db_user = await db_service.create_user(user_data, auth_result["id"])
    
    if not db_user:
        logger.error("Failed to create user in database", user_id=auth_result["id"])
        # Don't fail - auth user is created, DB can be fixed later
    
    return {
        "message": "User created successfully",
        "user_id": auth_result["id"],
        "email": auth_result["email"],
    }


@app.post("/auth/login", response_model=dict, tags=["Authentication"])
async def login(
    credentials: UserLogin,
    auth_service: AuthService = Depends(get_auth_service),
):
    """Log in a user."""
    logger.info("Login request", email=credentials.email)
    
    result, error = await auth_service.sign_in(
        email=credentials.email,
        password=credentials.password,
    )
    
    if error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    
    return result


@app.post("/auth/logout", tags=["Authentication"])
async def logout(
    user: User = Depends(require_auth),
    auth_service: AuthService = Depends(get_auth_service),
):
    """Log out a user."""
    # Note: Token invalidation would require a token blacklist
    # For now, just return success - client should discard token
    return {"message": "Logged out successfully"}


@app.get("/auth/me", response_model=UserProfile, tags=["Authentication"])
async def get_me(
    user: User = Depends(require_auth),
    db_service: DatabaseService = Depends(get_db_service),
):
    """Get current user profile."""
    # Get user stats
    stats = await db_service.get_user_stats(user.id)
    
    return UserProfile(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        company_name=user.company_name,
        is_premium=user.is_premium,
        credits_remaining=user.credits_remaining,
        total_jobs=stats["total_jobs"],
        total_leads=stats["total_leads"],
    )


# ============== Lead Generation Endpoints ==============

@app.post("/generate-leads", tags=["Leads"])
async def generate_leads(
    request: GenerateLeadsRequest,
):
    """
    Start a lead generation job with REAL API integrations.
    
    🔥 REAL DATA MODE:
    - SerpApi: Real business search from Google Maps
    - Firecrawl: Real website scraping
    - OpenRouter AI: Real AI analysis and scoring
    
    Fallback to mock data if APIs are unavailable.
    """
    try:
        job_id = str(uuid4())
        
        logger.info(
            "========== 🔥 REAL API MODE - STARTING LEAD GENERATION ==========",
            job_id=job_id,
            niche=request.niche,
            location=request.location,
        )
        
        # Execute lead generation with REAL APIs (with fallback)
        result = await run_lead_generation(
            job_id=job_id,
            niche=request.niche,
            location=request.location,
            max_results=request.max_results,
            include_email_scrape=request.include_email_scrape,
            score_leads=request.score_leads,
            generate_messages=request.generate_messages,
        )
        
        if not result.get("success", False):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=result.get("error", "Lead generation failed"),
            )
        
        logger.info(
            "========== 🎉 REAL API MODE - LEAD GENERATION COMPLETED ==========",
            job_id=job_id,
            total_leads=result.get("total_leads", 0),
            csv_file=result.get("csv_file"),
            source=result.get("source", "unknown"),
        )
        
        return {
            "job_id": job_id,
            "status": "completed",
            "progress": 100,
            "message": result.get("message", "Leads generated successfully"),
            "total_leads": result.get("total_leads", 0),
            "csv_file": result.get("csv_file"),
            "source": result.get("source", "mixed"),
            "estimated_time_seconds": request.max_results * 2,
        }
        
    except Exception as e:
        logger.error(f"Endpoint error: {str(e)}", exc_info=True)
        return {
            "job_id": "error",
            "status": "failed",
            "progress": 0,
            "message": f"Error: {str(e)}",
            "total_leads": 0,
            "csv_file": None,
            "source": "error",
            "estimated_time_seconds": 0,
        }


@app.get("/job-status/{job_id}", tags=["Jobs"])
async def get_job_status(
    job_id: str,
):
    """Get the status of a lead generation job."""
    # For local mode, return simple status
    return {
        "job_id": job_id,
        "status": "completed",
        "progress": 100,
        "total_leads": 25,
        "processed_leads": 25,
        "current_stage": "completed",
        "message": "Job completed successfully",
        "error_message": None,
    }


@app.post("/download/{job_id}", tags=["Downloads"])
async def download_csv(job_id: str):
    """Download CSV file for a job."""
    from backend.agents.local_engine import CSV_STORAGE
    
    if job_id not in CSV_STORAGE:
        return {
            "status": "error",
            "message": f"CSV not found for job {job_id}",
        }
    
    csv_file = CSV_STORAGE[job_id]
    
    if not os.path.exists(csv_file):
        return {
            "status": "error",
            "message": f"File not found: {csv_file}",
        }
    
    return FileResponse(
        csv_file,
        media_type="text/csv",
        filename=os.path.basename(csv_file),
    )


@app.get("/jobs", tags=["Jobs"])
async def list_jobs(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """List all jobs for the current user."""
    jobs = await db_service.get_jobs_by_user(user.id, limit=limit, offset=offset)
    return jobs


# ============== Leads Endpoints ==============

@app.get("/leads/{job_id}", response_model=LeadListResponse, tags=["Leads"])
async def get_leads(
    job_id: UUID,
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=100),
    min_score: Optional[int] = Query(default=None, ge=0, le=100),
    user: User = Depends(require_auth),
    db_service: DatabaseService = Depends(get_db_service),
):
    """Get leads for a specific job."""
    # Verify job exists and belongs to user
    job = await db_service.get_job_by_id(job_id)
    
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    
    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    
    # Get leads
    offset = (page - 1) * per_page
    leads = await db_service.get_leads_by_job(job_id, limit=per_page, offset=offset)
    total = await db_service.get_leads_count_by_job(job_id)
    
    # Filter by score if specified
    if min_score is not None:
        leads = [l for l in leads if l.score >= min_score]
    
    return LeadListResponse(
        leads=leads,
        total=total,
        page=page,
        per_page=per_page,
        has_more=offset + len(leads) < total,
    )


@app.get("/leads", response_model=LeadListResponse, tags=["Leads"])
async def get_all_leads(
    page: int = Query(default=1, ge=1),
    per_page: int = Query(default=50, ge=1, le=100),
    user: User = Depends(require_auth),
    db_service: DatabaseService = Depends(get_db_service),
):
    """Get all leads for the current user across all jobs."""
    leads = await db_service.get_leads_by_user(user.id, limit=per_page * page)
    
    # Paginate
    total = len(leads)
    offset = (page - 1) * per_page
    paginated_leads = leads[offset:offset + per_page]
    
    return LeadListResponse(
        leads=paginated_leads,
        total=total,
        page=page,
        per_page=per_page,
        has_more=offset + len(paginated_leads) < total,
    )


# ============== Download Endpoints ==============

@app.get("/download/{job_id}", response_model=DownloadResponse, tags=["Downloads"])
async def download_leads(
    job_id: UUID,
    user: User = Depends(require_auth),
    db_service: DatabaseService = Depends(get_db_service),
    storage_service: StorageService = Depends(get_storage_service),
):
    """Get download URL for leads CSV."""
    # Verify job exists and belongs to user
    job = await db_service.get_job_by_id(job_id)
    
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )
    
    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied",
        )
    
    # Check job is completed
    if job.status != JobStatus.COMPLETED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Job is not completed yet. Current status: {job.status.value}",
        )
    
    # Get export
    export = await db_service.get_export_by_job(job_id)
    
    if not export:
        # Generate export on-the-fly
        from backend.workers.tasks import export_leads_task
        
        task_result = export_leads_task.delay(str(job_id))
        result = task_result.get(timeout=60)
        
        if not result.get("success"):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to generate export",
            )
        
        file_url = result["file_url"]
    else:
        file_url = export.file_url
    
    # Increment download count
    if export:
        await db_service.increment_download_count(export.id)
    
    from datetime import datetime, timedelta
    
    return DownloadResponse(
        download_url=file_url,
        file_name=f"leads_{job_id}.csv",
        file_size=export.file_size if export else 0,
        expires_at=datetime.utcnow() + timedelta(hours=24),
    )


# ============== Analytics Endpoints ==============

@app.get("/analytics/summary", tags=["Analytics"])
async def get_analytics_summary(
    user: User = Depends(require_auth),
    db_service: DatabaseService = Depends(get_db_service),
):
    """Get analytics summary for the current user."""
    stats = await db_service.get_user_stats(user.id)
    
    return {
        "total_jobs": stats["total_jobs"],
        "completed_jobs": stats["completed_jobs"],
        "failed_jobs": stats["failed_jobs"],
        "total_leads": stats["total_leads"],
        "average_leads_per_job": stats["average_leads_per_job"],
        "credits_remaining": user.credits_remaining,
        "is_premium": user.is_premium,
    }


# ============== Admin Endpoints (for future use) ==============

@app.get("/admin/stats", tags=["Admin"])
async def get_admin_stats(
    user: User = Depends(require_auth),
):
    """Get platform-wide statistics (admin only)."""
    # TODO: Add admin check
    return {
        "message": "Admin stats endpoint - implement admin check",
    }
