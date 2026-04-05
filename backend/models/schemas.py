"""
LeadGen SaaS - Pydantic Models/Schemas
Data validation and serialization models
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


# ============== Enums ==============

class JobStatus(str, Enum):
    """Job status enumeration."""
    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    SCRAPING = "scraping"
    ANALYZING = "analyzing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class LeadScore(int, Enum):
    """Lead score enumeration."""
    HOT = 90  # No website or very poor
    WARM = 75  # Outdated or mobile-unfriendly
    COLD = 50  # Decent website


# ============== User Models ==============

class UserBase(BaseModel):
    """Base user model."""
    email: EmailStr
    full_name: Optional[str] = None
    company_name: Optional[str] = None


class UserCreate(UserBase):
    """User creation model."""
    password: str = Field(..., min_length=8, max_length=128)


class UserLogin(BaseModel):
    """User login model."""
    email: EmailStr
    password: str


class User(UserBase):
    """User model with database fields."""
    id: UUID
    created_at: datetime
    updated_at: Optional[datetime] = None
    is_active: bool = True
    is_premium: bool = False
    credits_remaining: int = 100

    class Config:
        from_attributes = True


class UserProfile(BaseModel):
    """User profile response model."""
    id: UUID
    email: EmailStr
    full_name: Optional[str] = None
    company_name: Optional[str] = None
    is_premium: bool = False
    credits_remaining: int = 100
    total_jobs: int = 0
    total_leads: int = 0


# ============== Job Models ==============

class JobBase(BaseModel):
    """Base job model."""
    niche: str = Field(..., min_length=2, max_length=100)
    location: str = Field(..., min_length=2, max_length=100)
    max_results: int = Field(default=50, ge=1, le=1000)


class JobCreate(JobBase):
    """Job creation model."""
    user_id: UUID


class Job(JobBase):
    """Job model with database fields."""
    id: UUID
    user_id: UUID
    status: JobStatus = JobStatus.PENDING
    progress: int = Field(default=0, ge=0, le=100)
    total_leads: int = 0
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    metadata: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True


class JobResponse(BaseModel):
    """Job response for API."""
    job_id: UUID
    status: JobStatus
    progress: int
    message: str
    estimated_time_seconds: Optional[int] = None


class JobStatusResponse(BaseModel):
    """Detailed job status response."""
    job_id: UUID
    status: JobStatus
    progress: int
    total_leads: int
    processed_leads: int
    current_stage: str
    message: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


# ============== Lead Models ==============

class LeadBase(BaseModel):
    """Base lead model."""
    business_name: str
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    category: Optional[str] = None


class LeadCreate(LeadBase):
    """Lead creation model."""
    job_id: UUID
    score: int = 50
    score_reasons: List[str] = []
    social_links: Optional[Dict[str, str]] = None
    personalized_message: Optional[str] = None
    raw_data: Optional[Dict[str, Any]] = None


class Lead(LeadBase):
    """Lead model with database fields."""
    id: UUID
    job_id: UUID
    score: int = 50
    score_reasons: List[str] = []
    social_links: Optional[Dict[str, str]] = None
    personalized_message: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class LeadExport(BaseModel):
    """Lead export model for CSV."""
    business_name: str
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    rating: Optional[float] = None
    review_count: Optional[int] = None
    category: Optional[str] = None
    score: int
    score_reasons: str
    facebook: Optional[str] = None
    instagram: Optional[str] = None
    linkedin: Optional[str] = None
    twitter: Optional[str] = None
    personalized_message: Optional[str] = None


class LeadListResponse(BaseModel):
    """Paginated lead list response."""
    leads: List[Lead]
    total: int
    page: int
    per_page: int
    has_more: bool


# ============== Export Models ==============

class ExportBase(BaseModel):
    """Base export model."""
    job_id: UUID
    file_name: str
    file_type: str = "csv"


class ExportCreate(ExportBase):
    """Export creation model."""
    file_url: str
    file_size: int


class Export(ExportBase):
    """Export model with database fields."""
    id: UUID
    file_url: str
    file_size: int
    download_count: int = 0
    expires_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True


class DownloadResponse(BaseModel):
    """Download response model."""
    download_url: str
    file_name: str
    file_size: int
    expires_at: datetime


# ============== Request Models ==============

class GenerateLeadsRequest(BaseModel):
    """Request model for lead generation."""
    niche: str = Field(..., min_length=2, max_length=100, description="Business category/niche")
    location: str = Field(..., min_length=2, max_length=100, description="City, state, or country")
    max_results: int = Field(default=50, ge=1, le=1000, description="Maximum number of leads")
    include_email_scrape: bool = Field(default=True, description="Scrape emails from websites")
    score_leads: bool = Field(default=True, description="AI-powered lead scoring")
    generate_messages: bool = Field(default=True, description="Generate personalized messages")

    @field_validator("niche")
    def validate_niche(cls, v: str) -> str:
        """Clean and validate niche input."""
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Niche must be at least 2 characters")
        return v

    @field_validator("location")
    def validate_location(cls, v: str) -> str:
        """Clean and validate location input."""
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Location must be at least 2 characters")
        return v


class LeadFilterRequest(BaseModel):
    """Request model for filtering leads."""
    min_score: Optional[int] = Field(default=None, ge=0, le=100)
    max_score: Optional[int] = Field(default=None, ge=0, le=100)
    has_email: Optional[bool] = None
    has_phone: Optional[bool] = None
    has_website: Optional[bool] = None


# ============== Analytics Models ==============

class JobAnalytics(BaseModel):
    """Job analytics model."""
    total_jobs: int
    completed_jobs: int
    failed_jobs: int
    total_leads_generated: int
    average_leads_per_job: float
    average_job_duration_seconds: Optional[float] = None


class UserAnalytics(BaseModel):
    """User analytics model."""
    total_users: int
    active_users_today: int
    active_users_this_week: int
    premium_users: int
    total_credits_used: int


# ============== Error Models ==============

class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    message: str
    details: Optional[Dict[str, Any]] = None
    request_id: Optional[str] = None


class ValidationErrorResponse(BaseModel):
    """Validation error response model."""
    error: str = "validation_error"
    message: str
    errors: List[Dict[str, Any]]
