"""Celery workers for LeadGen SaaS."""

from .celery_app import celery_app
from .tasks import generate_leads_task

__all__ = ["celery_app", "generate_leads_task"]
