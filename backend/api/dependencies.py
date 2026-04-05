"""
LeadGen SaaS - API Dependencies
FastAPI dependencies for authentication and authorization
"""

from typing import Optional
from uuid import UUID

from fastapi import Depends, HTTPException, Security, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config.logger import get_logger
from backend.models.schemas import User
from backend.services.auth import AuthService, get_auth_service
from backend.services.database import DatabaseService, get_db_service

logger = get_logger(__name__)

# Security scheme
security = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
    auth_service: AuthService = Depends(get_auth_service),
    db_service: DatabaseService = Depends(get_db_service),
) -> Optional[User]:
    """
    Get the current authenticated user from JWT token.
    
    Args:
        credentials: HTTP Authorization credentials
        auth_service: Authentication service
        db_service: Database service
        
    Returns:
        User if authenticated, None otherwise
    """
    if not credentials:
        return None
        
    token = credentials.credentials
    
    if not token:
        return None
    
    try:
        # Verify token
        user_info = await auth_service.get_user_by_token(token)
        
        if not user_info:
            return None
        
        # Get full user from database
        user = await db_service.get_user_by_id(UUID(user_info["id"]))
        
        return user
        
    except Exception as e:
        logger.warning("Token validation failed", error=str(e))
        return None


async def require_auth(
    user: Optional[User] = Depends(get_current_user),
) -> User:
    """
    Require authentication - raises 401 if not authenticated.
    
    Args:
        user: Current user from get_current_user
        
    Returns:
        User if authenticated
        
    Raises:
        HTTPException: 401 if not authenticated
    """
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


async def get_optional_user(
    user: Optional[User] = Depends(get_current_user),
) -> Optional[User]:
    """Get user if authenticated, None otherwise (no error)."""
    return user


class RateLimiter:
    """Simple rate limiter for API endpoints."""
    
    def __init__(self, requests_per_minute: int = 60):
        self.requests_per_minute = requests_per_minute
        self.requests: dict = {}
        
    async def check_rate_limit(self, user_id: str) -> bool:
        """Check if user has exceeded rate limit."""
        import time
        
        now = time.time()
        window_start = now - 60  # 1 minute window
        
        # Clean old entries
        self.requests = {
            uid: [t for t in times if t > window_start]
            for uid, times in self.requests.items()
        }
        
        # Check current user
        user_requests = self.requests.get(user_id, [])
        
        if len(user_requests) >= self.requests_per_minute:
            return False
            
        # Add current request
        user_requests.append(now)
        self.requests[user_id] = user_requests
        
        return True


# Global rate limiter instance
rate_limiter = RateLimiter()


async def check_rate_limit(
    user: User = Depends(require_auth),
) -> User:
    """
    Check rate limit for the current user.
    
    Args:
        user: Current authenticated user
        
    Returns:
        User if within rate limit
        
    Raises:
        HTTPException: 429 if rate limit exceeded
    """
    is_allowed = await rate_limiter.check_rate_limit(str(user.id))
    
    if not is_allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please try again later.",
        )
        
    return user
