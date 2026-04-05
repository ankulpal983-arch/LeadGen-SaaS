"""
LeadGen SaaS - Storage Service
Supabase Storage wrapper for file operations
"""

import io
import uuid
from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

import pandas as pd
from supabase import Client, create_client

from backend.config import settings
from backend.config.logger import get_logger
from backend.models.schemas import Lead, LeadExport

logger = get_logger(__name__)


class StorageService:
    """Service for file storage operations using Supabase Storage."""

    def __init__(self):
        """Initialize Supabase client."""
        self.use_fallback = False
        try:
            self.client: Client = create_client(
                settings.SUPABASE_URL,
                settings.supabase_service_key,
            )
            self.bucket_name = settings.EXPORTS_BUCKET
            logger.info("StorageService initialized with Supabase", bucket=self.bucket_name)
        except Exception as e:
            logger.warning("Supabase storage connection failed, using local fallback", error=str(e))
            self.use_fallback = True
            self.local_storage_dir = "exports"
            import os
            os.makedirs(self.local_storage_dir, exist_ok=True)
            logger.info("StorageService initialized with local fallback")

    async def ensure_bucket_exists(self) -> bool:
        """Ensure the exports bucket exists."""
        if self.use_fallback:
            return True
        
        try:
            # List buckets and check if ours exists
            buckets = self.client.storage.list_buckets()
            bucket_names = [b.name for b in buckets]
            
            if self.bucket_name not in bucket_names:
                # Create bucket
                self.client.storage.create_bucket(
                    self.bucket_name,
                    options={"public": False, "file_size_limit": settings.MAX_FILE_SIZE_MB * 1024 * 1024}
                )
                logger.info("Created storage bucket", bucket=self.bucket_name)
            
            return True
            
        except Exception as e:
            logger.error("Failed to ensure bucket exists", error=str(e))
            return False

    async def upload_csv(
        self,
        job_id: UUID | str,
        leads: list[Lead],
        file_name: Optional[str] = None,
    ) -> Optional[str]:
        """Upload leads as CSV to Supabase Storage."""
        try:
            if self.use_fallback:
                # Generate file name if not provided
                if not file_name:
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    file_name = f"leads_{job_id}_{timestamp}.csv"
                
                # Convert leads to DataFrame
                export_data = []
                for lead in leads:
                    social_links = lead.social_links or {}
                    export_data.append({
                        "Business Name": lead.business_name,
                        "Address": lead.address or "",
                        "Phone": lead.phone or "",
                        "Email": lead.email or "",
                        "Website": lead.website or "",
                        "Rating": lead.rating or "",
                        "Review Count": lead.review_count or "",
                        "Category": lead.category or "",
                        "Score": lead.score,
                        "Score Reasons": ", ".join(lead.score_reasons) if lead.score_reasons else "",
                        "Facebook": social_links.get("facebook", ""),
                        "Instagram": social_links.get("instagram", ""),
                        "LinkedIn": social_links.get("linkedin", ""),
                        "Twitter": social_links.get("twitter", ""),
                        "Personalized Message": lead.personalized_message or "",
                    })
                
                df = pd.DataFrame(export_data)
                
                # Save to local file
                file_path = f"{self.local_storage_dir}/{file_name}"
                df.to_csv(file_path, index=False, encoding="utf-8")
                
                logger.info("CSV saved locally (fallback)", file_path=file_path, job_id=str(job_id))
                return file_path
            
            await self.ensure_bucket_exists()
            
            # Generate file name if not provided
            if not file_name:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                file_name = f"leads_{job_id}_{timestamp}.csv"
            
            # Convert leads to DataFrame
            export_data = []
            for lead in leads:
                social_links = lead.social_links or {}
                export_data.append({
                    "Business Name": lead.business_name,
                    "Address": lead.address or "",
                    "Phone": lead.phone or "",
                    "Email": lead.email or "",
                    "Website": lead.website or "",
                    "Rating": lead.rating or "",
                    "Review Count": lead.review_count or "",
                    "Category": lead.category or "",
                    "Score": lead.score,
                    "Score Reasons": ", ".join(lead.score_reasons) if lead.score_reasons else "",
                    "Facebook": social_links.get("facebook", ""),
                    "Instagram": social_links.get("instagram", ""),
                    "LinkedIn": social_links.get("linkedin", ""),
                    "Twitter": social_links.get("twitter", ""),
                    "Personalized Message": lead.personalized_message or "",
                })
            
            df = pd.DataFrame(export_data)
            
            # Convert to CSV bytes
            csv_buffer = io.StringIO()
            df.to_csv(csv_buffer, index=False, encoding="utf-8")
            csv_bytes = csv_buffer.getvalue().encode("utf-8")
            
            # Upload to Supabase Storage
            file_path = f"{job_id}/{file_name}"
            result = self.client.storage.from_(self.bucket_name).upload(
                path=file_path,
                file=csv_bytes,
                file_options={"content-type": "text/csv"},
            )
            
            if result:
                logger.info(
                    "CSV uploaded successfully",
                    job_id=str(job_id),
                    file_name=file_name,
                    size=len(csv_bytes),
                )
                
                # Get public URL
                file_url = self.client.storage.from_(self.bucket_name).get_public_url(file_path)
                return file_url
                
            return None
            
        except Exception as e:
            logger.error("Failed to upload CSV", error=str(e), job_id=str(job_id))
            return None

    async def generate_signed_url(
        self,
        job_id: UUID | str,
        file_name: str,
        expires_in_hours: int = 24,
    ) -> Optional[str]:
        """Generate a signed URL for downloading a file."""
        try:
            file_path = f"{job_id}/{file_name}"
            expires_in = expires_in_hours * 3600  # Convert to seconds
            
            signed_url = self.client.storage.from_(self.bucket_name).create_signed_url(
                path=file_path,
                expires_in=expires_in,
            )
            
            if signed_url:
                logger.info(
                    "Signed URL generated",
                    job_id=str(job_id),
                    file_name=file_name,
                    expires_in_hours=expires_in_hours,
                )
                return signed_url.get("signedURL")
                
            return None
            
        except Exception as e:
            logger.error("Failed to generate signed URL", error=str(e))
            return None

    async def delete_file(self, job_id: UUID | str, file_name: str) -> bool:
        """Delete a file from storage."""
        try:
            file_path = f"{job_id}/{file_name}"
            result = self.client.storage.from_(self.bucket_name).remove([file_path])
            
            if result:
                logger.info("File deleted", job_id=str(job_id), file_name=file_name)
                return True
                
            return False
            
        except Exception as e:
            logger.error("Failed to delete file", error=str(e))
            return False

    async def get_file_size(self, job_id: UUID | str, file_name: str) -> int:
        """Get file size in bytes."""
        try:
            file_path = f"{job_id}/{file_name}"
            # List files to get info
            files = self.client.storage.from_(self.bucket_name).list(path=str(job_id))
            
            for file in files:
                if file.get("name") == file_name:
                    return file.get("metadata", {}).get("size", 0)
                    
            return 0
            
        except Exception as e:
            logger.error("Failed to get file size", error=str(e))
            return 0


# Singleton instance
_storage_service: Optional[StorageService] = None


def get_storage_service() -> StorageService:
    """Get or create storage service singleton."""
    global _storage_service
    if _storage_service is None:
        _storage_service = StorageService()
    return _storage_service
