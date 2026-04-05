"""
LeadGen SaaS - Celery Application Configuration
"""

from celery import Celery
from celery.signals import task_failure, task_postrun, task_prerun

from backend.config import settings
from backend.config.logger import get_logger

logger = get_logger(__name__)

# Create Celery app
celery_app = Celery(
    "leadgen",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["backend.workers.tasks"],
)

# Celery configuration
celery_app.conf.update(
    # Task execution
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    
    # Worker settings
    worker_prefetch_multiplier=1,  # Process one task at a time per worker
    worker_max_tasks_per_child=1000,  # Restart worker after 1000 tasks
    
    # Task settings
    task_acks_late=True,  # Acknowledge after task completes
    task_reject_on_worker_lost=True,  # Requeue if worker dies
    task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    task_soft_time_limit=settings.CELERY_TASK_SOFT_TIME_LIMIT,
    
    # Result backend
    result_expires=3600 * 24 * 7,  # Keep results for 7 days
    result_extended=True,
    
    # Retry settings
    task_default_retry_delay=60,
    task_max_retries=3,
    
    # Queue settings
    task_routes={
        "backend.workers.tasks.generate_leads_task": {"queue": "leadgen"},
        "backend.workers.tasks.scrape_website_task": {"queue": "scraping"},
        "backend.workers.tasks.analyze_lead_task": {"queue": "analysis"},
    },
    
    # Broker settings (for Redis)
    broker_connection_retry_on_startup=True,
    broker_transport_options={
        "visibility_timeout": 43200,  # 12 hours
    },
)


# ============== Task Signals ==============

@task_prerun.connect
def task_prerun_handler(task_id, task, args, kwargs, **extras):
    """Handle task start."""
    logger.info(
        "Task started",
        task_id=task_id,
        task_name=task.name,
    )


@task_postrun.connect
def task_postrun_handler(task_id, task, args, kwargs, retval, state, **extras):
    """Handle task completion."""
    logger.info(
        "Task completed",
        task_id=task_id,
        task_name=task.name,
        state=state,
    )


@task_failure.connect
def task_failure_handler(task_id, exception, args, kwargs, traceback, einfo, **extras):
    """Handle task failure."""
    logger.error(
        "Task failed",
        task_id=task_id,
        exception=str(exception),
        task_name=extras.get("task", {}).name if extras.get("task") else "unknown",
    )


# ============== Health Check ==============

@celery_app.task(bind=True)
def health_check(self):
    """Health check task."""
    return {
        "status": "healthy",
        "worker": self.request.hostname,
    }
