"""
LeadGen SaaS - Database Service
Supabase client wrapper for database operations
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from supabase import Client, create_client
from postgrest.exceptions import APIError

from backend.config import settings
from backend.config.logger import get_logger
from backend.models.schemas import (
    Job,
    JobCreate,
    JobStatus,
    Lead,
    LeadCreate,
    Export,
    ExportCreate,
    User,
    UserCreate,
)

logger = get_logger(__name__)


class DatabaseService:
    """Service for database operations using Supabase."""

    def __init__(self):
        """Initialize Supabase client."""
        self.use_fallback = False
        try:
            self.client: Client = create_client(
                settings.SUPABASE_URL,
                settings.supabase_service_key,
            )
            # Test connection
            self.client.table('users').select('*').limit(1).execute()
            logger.info("DatabaseService initialized with Supabase")
        except Exception as e:
            logger.warning("Supabase connection failed, using in-memory fallback", error=str(e))
            self.use_fallback = True
            self._users = {}
            self._jobs = {}
            self._leads = {}
            self._exports = {}
            logger.info("DatabaseService initialized with in-memory fallback")

    # ============== User Operations ==============

    async def create_user(self, user_data: UserCreate, auth_user_id: str) -> Optional[User]:
        """Create a new user in the database."""
        if self.use_fallback:
            user = User(
                id=auth_user_id,
                email=user_data.email,
                full_name=user_data.full_name,
                company_name=user_data.company_name,
                is_active=True,
                is_premium=False,
                credits_remaining=100,
                created_at=datetime.utcnow(),
            )
            self._users[auth_user_id] = user
            logger.info("User created (fallback)", user_id=auth_user_id, email=user_data.email)
            return user
        
        try:
            data = {
                "id": auth_user_id,
                "email": user_data.email,
                "full_name": user_data.full_name,
                "company_name": user_data.company_name,
                "is_active": True,
                "is_premium": False,
                "credits_remaining": 100,
                "created_at": datetime.utcnow().isoformat(),
            }
            
            result = self.client.table("users").insert(data).execute()
            
            if result.data:
                logger.info("User created", user_id=auth_user_id, email=user_data.email)
                return User(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to create user", error=str(e), email=user_data.email)
            return None

    async def get_user_by_id(self, user_id: UUID | str) -> Optional[User]:
        """Get user by ID."""
        if self.use_fallback:
            return self._users.get(str(user_id))
        
        try:
            result = self.client.table("users").select("*").eq("id", str(user_id)).execute()
            
            if result.data:
                return User(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to get user", error=str(e), user_id=str(user_id))
            return None

    async def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        try:
            result = self.client.table("users").select("*").eq("email", email).execute()
            
            if result.data:
                return User(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to get user by email", error=str(e), email=email)
            return None

    async def update_user_credits(self, user_id: UUID | str, credits: int) -> bool:
        """Update user credits."""
        try:
            result = self.client.table("users").update(
                {"credits_remaining": credits, "updated_at": datetime.utcnow().isoformat()}
            ).eq("id", str(user_id)).execute()
            
            return bool(result.data)
            
        except APIError as e:
            logger.error("Failed to update credits", error=str(e), user_id=str(user_id))
            return False

    async def decrement_credits(self, user_id: UUID | str, amount: int = 1) -> bool:
        """Decrement user credits."""
        if self.use_fallback:
            user = self._users.get(str(user_id))
            if user and user.credits_remaining >= amount:
                user.credits_remaining -= amount
                return True
            return False
        
        try:
            user = await self.get_user_by_id(user_id)
            if not user or user.credits_remaining < amount:
                return False
                
            new_credits = user.credits_remaining - amount
            return await self.update_user_credits(user_id, new_credits)
            
        except Exception as e:
            logger.error("Failed to decrement credits", error=str(e), user_id=str(user_id))
            return False

    # ============== Job Operations ==============

    async def create_job(self, job_data: JobCreate) -> Optional[Job]:
        """Create a new job."""
        if self.use_fallback:
            job_id = uuid4()
            job = Job(
                id=job_id,
                user_id=job_data.user_id,
                niche=job_data.niche,
                location=job_data.location,
                max_results=job_data.max_results,
                status=JobStatus.PENDING,
                progress=0,
                total_leads=0,
                created_at=datetime.utcnow(),
            )
            self._jobs[str(job_id)] = job
            logger.info("Job created (fallback)", job_id=str(job_id), user_id=str(job_data.user_id))
            return job
        
        try:
            job_id = uuid4()
            data = {
                "id": str(job_id),
                "user_id": str(job_data.user_id),
                "niche": job_data.niche,
                "location": job_data.location,
                "max_results": job_data.max_results,
                "status": JobStatus.PENDING.value,
                "progress": 0,
                "total_leads": 0,
                "created_at": datetime.utcnow().isoformat(),
            }
            
            result = self.client.table("jobs").insert(data).execute()
            
            if result.data:
                logger.info("Job created", job_id=str(job_id), user_id=str(job_data.user_id))
                return Job(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to create job", error=str(e))
            return None

    async def get_job_by_id(self, job_id: UUID | str) -> Optional[Job]:
        """Get job by ID."""
        if self.use_fallback:
            return self._jobs.get(str(job_id))
        
        try:
            result = self.client.table("jobs").select("*").eq("id", str(job_id)).execute()
            
            if result.data:
                return Job(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to get job", error=str(e), job_id=str(job_id))
            return None

    async def get_jobs_by_user(self, user_id: UUID | str, limit: int = 50, offset: int = 0) -> List[Job]:
        """Get jobs for a user."""
        try:
            result = self.client.table("jobs").select("*").eq("user_id", str(user_id)).order(
                "created_at", desc=True
            ).limit(limit).offset(offset).execute()
            
            return [Job(**job) for job in result.data] if result.data else []
            
        except APIError as e:
            logger.error("Failed to get user jobs", error=str(e), user_id=str(user_id))
            return []

    async def update_job_status(
        self,
        job_id: UUID | str,
        status: JobStatus,
        progress: Optional[int] = None,
        error_message: Optional[str] = None,
    ) -> bool:
        """Update job status."""
        if self.use_fallback:
            job = self._jobs.get(str(job_id))
            if job:
                job.status = status
                job.progress = progress or job.progress
                if error_message:
                    job.error_message = error_message
                if status == JobStatus.PROCESSING and not job.started_at:
                    job.started_at = datetime.utcnow()
                if status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]:
                    job.completed_at = datetime.utcnow()
                logger.info(
                    "Job status updated (fallback)",
                    job_id=str(job_id),
                    status=status.value,
                    progress=progress,
                )
                return True
            return False
        
        try:
            update_data: Dict[str, Any] = {
                "status": status.value,
                "updated_at": datetime.utcnow().isoformat(),
            }
            
            if progress is not None:
                update_data["progress"] = progress
                
            if error_message is not None:
                update_data["error_message"] = error_message
                
            if status == JobStatus.PROCESSING and not await self._get_job_started_at(job_id):
                update_data["started_at"] = datetime.utcnow().isoformat()
                
            if status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]:
                update_data["completed_at"] = datetime.utcnow().isoformat()
            
            result = self.client.table("jobs").update(update_data).eq("id", str(job_id)).execute()
            
            if result.data:
                logger.info(
                    "Job status updated",
                    job_id=str(job_id),
                    status=status.value,
                    progress=progress,
                )
                return True
            return False
            
        except APIError as e:
            logger.error("Failed to update job status", error=str(e), job_id=str(job_id))
            return False

    async def _get_job_started_at(self, job_id: UUID | str) -> Optional[str]:
        """Get job started_at timestamp."""
        try:
            result = self.client.table("jobs").select("started_at").eq("id", str(job_id)).execute()
            if result.data:
                return result.data[0].get("started_at")
            return None
        except APIError:
            return None

    async def update_job_lead_count(self, job_id: UUID | str, total_leads: int) -> bool:
        """Update job lead count."""
        try:
            result = self.client.table("jobs").update(
                {"total_leads": total_leads, "updated_at": datetime.utcnow().isoformat()}
            ).eq("id", str(job_id)).execute()
            
            return bool(result.data)
            
        except APIError as e:
            logger.error("Failed to update lead count", error=str(e), job_id=str(job_id))
            return False

    # ============== Lead Operations ==============

    async def create_lead(self, lead_data: LeadCreate) -> Optional[Lead]:
        """Create a new lead."""
        try:
            lead_id = uuid4()
            data = {
                "id": str(lead_id),
                "job_id": str(lead_data.job_id),
                "business_name": lead_data.business_name,
                "address": lead_data.address,
                "phone": lead_data.phone,
                "email": lead_data.email,
                "website": lead_data.website,
                "rating": lead_data.rating,
                "review_count": lead_data.review_count,
                "category": lead_data.category,
                "score": lead_data.score,
                "score_reasons": lead_data.score_reasons,
                "social_links": lead_data.social_links,
                "personalized_message": lead_data.personalized_message,
                "raw_data": lead_data.raw_data,
                "created_at": datetime.utcnow().isoformat(),
            }
            
            result = self.client.table("leads").insert(data).execute()
            
            if result.data:
                return Lead(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to create lead", error=str(e), job_id=str(lead_data.job_id))
            return None

    async def create_leads_batch(self, leads_data: List[LeadCreate]) -> int:
        """Create multiple leads in batch."""
        if not leads_data:
            return 0
            
        if self.use_fallback:
            for lead in leads_data:
                lead_id = str(uuid4())
                lead_obj = Lead(
                    id=lead_id,
                    job_id=lead.job_id,
                    business_name=lead.business_name,
                    address=lead.address,
                    phone=lead.phone,
                    email=lead.email,
                    website=lead.website,
                    rating=lead.rating,
                    review_count=lead.review_count,
                    category=lead.category,
                    score=lead.score,
                    score_reasons=lead.score_reasons,
                    social_links=lead.social_links,
                    personalized_message=lead.personalized_message,
                    raw_data=lead.raw_data,
                    created_at=datetime.utcnow(),
                )
                self._leads[lead_id] = lead_obj
            logger.info("Batch leads created (fallback)", count=len(leads_data))
            return len(leads_data)
        
        try:
            batch_data = []
            for lead in leads_data:
                batch_data.append({
                    "id": str(uuid4()),
                    "job_id": str(lead.job_id),
                    "business_name": lead.business_name,
                    "address": lead.address,
                    "phone": lead.phone,
                    "email": lead.email,
                    "website": lead.website,
                    "rating": lead.rating,
                    "review_count": lead.review_count,
                    "category": lead.category,
                    "score": lead.score,
                    "score_reasons": lead.score_reasons,
                    "social_links": lead.social_links,
                    "personalized_message": lead.personalized_message,
                    "raw_data": lead.raw_data,
                    "created_at": datetime.utcnow().isoformat(),
                })
            
            result = self.client.table("leads").insert(batch_data).execute()
            
            created_count = len(result.data) if result.data else 0
            logger.info("Batch leads created", count=created_count)
            return created_count
            
        except APIError as e:
            logger.error("Failed to create leads batch", error=str(e))
            return 0

    async def get_leads_by_job(
        self,
        job_id: UUID | str,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Lead]:
        """Get leads for a job."""
        if self.use_fallback:
            leads = [lead for lead in self._leads.values() if str(lead.job_id) == str(job_id)]
            leads.sort(key=lambda x: x.score or 0, reverse=True)
            return leads[offset:offset+limit]
        
        try:
            result = self.client.table("leads").select("*").eq("job_id", str(job_id)).order(
                "score", desc=True
            ).limit(limit).offset(offset).execute()
            
            return [Lead(**lead) for lead in result.data] if result.data else []
            
        except APIError as e:
            logger.error("Failed to get leads", error=str(e), job_id=str(job_id))
            return []

    async def get_leads_count_by_job(self, job_id: UUID | str) -> int:
        """Get lead count for a job."""
        try:
            result = self.client.table("leads").select("id", count="exact").eq(
                "job_id", str(job_id)
            ).execute()
            
            return result.count or 0
            
        except APIError as e:
            logger.error("Failed to get lead count", error=str(e), job_id=str(job_id))
            return 0

    async def get_leads_by_user(self, user_id: UUID | str, limit: int = 100) -> List[Lead]:
        """Get all leads for a user across all jobs."""
        try:
            # First get user's jobs
            jobs = await self.get_jobs_by_user(user_id, limit=1000)
            if not jobs:
                return []
                
            job_ids = [str(job.id) for job in jobs]
            
            # Then get leads for those jobs
            result = self.client.table("leads").select("*").in_("job_id", job_ids).order(
                "score", desc=True
            ).limit(limit).execute()
            
            return [Lead(**lead) for lead in result.data] if result.data else []
            
        except APIError as e:
            logger.error("Failed to get user leads", error=str(e), user_id=str(user_id))
            return []

    # ============== Export Operations ==============

    async def create_export(self, export_data: ExportCreate) -> Optional[Export]:
        """Create a new export record."""
        try:
            export_id = uuid4()
            data = {
                "id": str(export_id),
                "job_id": str(export_data.job_id),
                "file_name": export_data.file_name,
                "file_type": export_data.file_type,
                "file_url": export_data.file_url,
                "file_size": export_data.file_size,
                "download_count": 0,
                "created_at": datetime.utcnow().isoformat(),
            }
            
            result = self.client.table("exports").insert(data).execute()
            
            if result.data:
                logger.info("Export created", export_id=str(export_id))
                return Export(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to create export", error=str(e))
            return None

    async def get_export_by_job(self, job_id: UUID | str) -> Optional[Export]:
        """Get export by job ID."""
        try:
            result = self.client.table("exports").select("*").eq("job_id", str(job_id)).order(
                "created_at", desc=True
            ).limit(1).execute()
            
            if result.data:
                return Export(**result.data[0])
            return None
            
        except APIError as e:
            logger.error("Failed to get export", error=str(e), job_id=str(job_id))
            return None

    async def increment_download_count(self, export_id: UUID | str) -> bool:
        """Increment download count for an export."""
        try:
            export = self.client.table("exports").select("download_count").eq(
                "id", str(export_id)
            ).execute()
            
            if export.data:
                new_count = export.data[0].get("download_count", 0) + 1
                self.client.table("exports").update(
                    {"download_count": new_count}
                ).eq("id", str(export_id)).execute()
                return True
            return False
            
        except APIError as e:
            logger.error("Failed to increment download count", error=str(e))
            return False

    # ============== Analytics Operations ==============

    async def get_user_stats(self, user_id: UUID | str) -> Dict[str, Any]:
        """Get statistics for a user."""
        try:
            jobs = await self.get_jobs_by_user(user_id, limit=1000)
            total_jobs = len(jobs)
            completed_jobs = sum(1 for j in jobs if j.status == JobStatus.COMPLETED)
            failed_jobs = sum(1 for j in jobs if j.status == JobStatus.FAILED)
            
            total_leads = sum(j.total_leads for j in jobs)
            avg_leads = total_leads / total_jobs if total_jobs > 0 else 0
            
            return {
                "total_jobs": total_jobs,
                "completed_jobs": completed_jobs,
                "failed_jobs": failed_jobs,
                "total_leads": total_leads,
                "average_leads_per_job": round(avg_leads, 2),
            }
            
        except Exception as e:
            logger.error("Failed to get user stats", error=str(e), user_id=str(user_id))
            return {
                "total_jobs": 0,
                "completed_jobs": 0,
                "failed_jobs": 0,
                "total_leads": 0,
                "average_leads_per_job": 0,
            }


# Singleton instance
_db_service: Optional[DatabaseService] = None


def get_db_service() -> DatabaseService:
    """Get or create database service singleton."""
    global _db_service
    if _db_service is None:
        _db_service = DatabaseService()
    return _db_service
