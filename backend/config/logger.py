"""
LeadGen SaaS - Logging Configuration
Structured logging with structlog for better observability
"""

import logging
import sys
from typing import Any, Dict

try:
    import structlog
    from structlog.processors import (
        JSONRenderer,
        TimeStamper,
        add_log_level,
        dict_tracebacks,
    )
    from structlog.stdlib import ExtraAdder, filter_by_level
    STRUCTLOG_AVAILABLE = True
except ImportError:
    STRUCTLOG_AVAILABLE = False

try:
    from .settings import settings
except Exception:
    # Fallback if settings fail to load
    class FallbackSettings:
        DEBUG = True
        LOG_LEVEL = "INFO"
    settings = FallbackSettings()


def configure_logging() -> None:
    """Configure structured logging for the application."""
    
    # Configure standard library logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, "INFO"),
    )
    
    if not STRUCTLOG_AVAILABLE:
        return

    try:
        # Shared processors for both stdlib and structlog
        shared_processors: list = [
            structlog.stdlib.add_log_level,
            structlog.stdlib.add_logger_name,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.UnicodeDecoder(),
        ]

        # Structlog-specific processors
        structlog_processors = shared_processors + [
            structlog.stdlib.ExtraAdder(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ]

        # Configure structlog
        structlog.configure(
            processors=structlog_processors,
            context_class=dict,
            logger_factory=structlog.stdlib.LoggerFactory(),
            wrapper_class=structlog.stdlib.BoundLogger,
            cache_logger_on_first_use=True,
        )

        # Configure formatter for stdlib handlers
        formatter = structlog.stdlib.ProcessorFormatter(
            processor=JSONRenderer() if not settings.DEBUG else structlog.dev.ConsoleRenderer(),
            foreign_pre_chain=shared_processors,
        )

        # Apply formatter to root handlers
        root_logger = logging.getLogger()
        for handler in root_logger.handlers:
            handler.setFormatter(formatter)
    except Exception as e:
        print(f"Warning: Structlog configuration failed: {e}")


def get_logger(name: str):
    """Get a logger instance."""
    if STRUCTLOG_AVAILABLE:
        try:
            return structlog.get_logger(name)
        except Exception:
            return logging.getLogger(name)
    return logging.getLogger(name)


# Configure logging on module import
try:
    configure_logging()
except Exception as e:
    print(f"Warning: Logger configuration failed: {e}")
