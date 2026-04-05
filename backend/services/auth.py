"""
LeadGen SaaS - Authentication Service
Supabase Auth wrapper for user authentication
"""

from datetime import datetime, timedelta
from typing import Optional, Tuple
from uuid import UUID

from jose import JWTError, jwt
from passlib.context import CryptContext
from supabase import Client, create_client

from backend.config import settings
from backend.config.logger import get_logger
from backend.models.schemas import User, UserCreate

logger = get_logger(__name__)

# Password hashing context
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class AuthService:
    """Service for authentication operations using Supabase Auth."""

    def __init__(self):
        """Initialize Supabase client."""
        self.client: Client = create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_ANON_KEY,
        )
        logger.info("AuthService initialized")

    # ============== Password Utilities ==============

    def hash_password(self, password: str) -> str:
        """Hash a password."""
        return pwd_context.hash(password)

    def verify_password(self, plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its hash."""
        return pwd_context.verify(plain_password, hashed_password)

    # ============== JWT Token Utilities ==============

    def create_access_token(self, user_id: str, email: str) -> str:
        """Create a JWT access token."""
        expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        expire = datetime.utcnow() + expires_delta
        
        to_encode = {
            "sub": user_id,
            "email": email,
            "exp": expire,
            "type": "access",
            "iat": datetime.utcnow(),
        }
        
        encoded_jwt = jwt.encode(
            to_encode,
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        return encoded_jwt

    def create_refresh_token(self, user_id: str) -> str:
        """Create a JWT refresh token."""
        expires_delta = timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
        expire = datetime.utcnow() + expires_delta
        
        to_encode = {
            "sub": user_id,
            "exp": expire,
            "type": "refresh",
            "iat": datetime.utcnow(),
        }
        
        encoded_jwt = jwt.encode(
            to_encode,
            settings.SECRET_KEY,
            algorithm="HS256",
        )
        return encoded_jwt

    def decode_token(self, token: str) -> Optional[dict]:
        """Decode and validate a JWT token."""
        try:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
            return payload
        except JWTError as e:
            logger.error("Token decode failed", error=str(e))
            return None

    def verify_access_token(self, token: str) -> Optional[Tuple[str, str]]:
        """Verify an access token and return user_id and email."""
        payload = self.decode_token(token)
        
        if not payload:
            return None
            
        if payload.get("type") != "access":
            logger.warning("Invalid token type")
            return None
            
        user_id = payload.get("sub")
        email = payload.get("email")
        
        if not user_id or not email:
            return None
            
        return (user_id, email)

    # ============== Supabase Auth Operations ==============

    async def sign_up(self, user_data: UserCreate) -> Tuple[Optional[dict], Optional[str]]:
        """Sign up a new user with Supabase Auth."""
        try:
            result = self.client.auth.sign_up({
                "email": user_data.email,
                "password": user_data.password,
                "options": {
                    "data": {
                        "full_name": user_data.full_name,
                        "company_name": user_data.company_name,
                    }
                }
            })
            
            if result.user:
                logger.info("User signed up", user_id=result.user.id, email=user_data.email)
                return {
                    "id": result.user.id,
                    "email": result.user.email,
                    "email_confirmed_at": result.user.email_confirmed_at,
                }, None
            
            return None, "Signup failed"
            
        except Exception as e:
            logger.error("Signup failed", error=str(e), email=user_data.email)
            return None, str(e)

    async def sign_in(self, email: str, password: str) -> Tuple[Optional[dict], Optional[str]]:
        """Sign in a user with Supabase Auth."""
        try:
            result = self.client.auth.sign_in_with_password({
                "email": email,
                "password": password,
            })
            
            if result.user:
                # Create our own JWT tokens
                access_token = self.create_access_token(result.user.id, result.user.email)
                refresh_token = self.create_refresh_token(result.user.id)
                
                logger.info("User signed in", user_id=result.user.id, email=email)
                return {
                    "user": {
                        "id": result.user.id,
                        "email": result.user.email,
                    },
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                    "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                }, None
            
            return None, "Signin failed"
            
        except Exception as e:
            logger.error("Signin failed", error=str(e), email=email)
            return None, str(e)

    async def sign_out(self, jwt_token: str) -> bool:
        """Sign out a user."""
        try:
            # Set the session and sign out
            self.client.auth.set_session(jwt_token, "")
            self.client.auth.sign_out()
            logger.info("User signed out")
            return True
            
        except Exception as e:
            logger.error("Signout failed", error=str(e))
            return False

    async def get_user_by_token(self, token: str) -> Optional[dict]:
        """Get user info from a JWT token."""
        try:
            # Verify our custom token
            result = self.verify_access_token(token)
            if not result:
                return None
                
            user_id, email = result
            
            return {
                "id": user_id,
                "email": email,
            }
            
        except Exception as e:
            logger.error("Get user by token failed", error=str(e))
            return None

    async def refresh_session(self, refresh_token: str) -> Tuple[Optional[dict], Optional[str]]:
        """Refresh access token using refresh token."""
        try:
            payload = self.decode_token(refresh_token)
            
            if not payload or payload.get("type") != "refresh":
                return None, "Invalid refresh token"
                
            user_id = payload.get("sub")
            if not user_id:
                return None, "Invalid refresh token"
            
            # Get user from Supabase
            # Note: In production, you'd verify the user still exists
            
            # Create new tokens
            # We need to get the email - in production, store this in cache/DB
            new_access_token = self.create_access_token(user_id, "")
            new_refresh_token = self.create_refresh_token(user_id)
            
            return {
                "access_token": new_access_token,
                "refresh_token": new_refresh_token,
                "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            }, None
            
        except Exception as e:
            logger.error("Token refresh failed", error=str(e))
            return None, str(e)

    async def reset_password(self, email: str) -> Tuple[bool, Optional[str]]:
        """Send password reset email."""
        try:
            self.client.auth.reset_password_email(email)
            logger.info("Password reset email sent", email=email)
            return True, None
            
        except Exception as e:
            logger.error("Password reset failed", error=str(e), email=email)
            return False, str(e)

    async def update_password(self, new_password: str, access_token: str) -> Tuple[bool, Optional[str]]:
        """Update user password."""
        try:
            self.client.auth.set_session(access_token, "")
            self.client.auth.update_user({"password": new_password})
            logger.info("Password updated")
            return True, None
            
        except Exception as e:
            logger.error("Password update failed", error=str(e))
            return False, str(e)

    # ============== Admin Operations ==============

    async def admin_delete_user(self, user_id: str) -> bool:
        """Delete a user (admin only)."""
        try:
            # This requires service role key
            admin_client = create_client(
                settings.SUPABASE_URL,
                settings.SUPABASE_SERVICE_ROLE_KEY,
            )
            admin_client.auth.admin.delete_user(user_id)
            logger.info("User deleted by admin", user_id=user_id)
            return True
            
        except Exception as e:
            logger.error("Admin delete user failed", error=str(e), user_id=user_id)
            return False


# Singleton instance
_auth_service: Optional[AuthService] = None


def get_auth_service() -> AuthService:
    """Get or create auth service singleton."""
    global _auth_service
    if _auth_service is None:
        _auth_service = AuthService()
    return _auth_service
