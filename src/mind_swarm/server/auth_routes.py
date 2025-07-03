"""
Standard HTTP authentication routes for Mind-Swarm.

This replaces the complex mail-based auth with simple, standard HTTP endpoints.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr

from mind_swarm.auth import AuthService
from mind_swarm.core import get_logger
from mind_swarm.schemas.user_session import UserSession

logger = get_logger(__name__)

# Create router
router = APIRouter(prefix="/api/auth", tags=["authentication"])

# Security scheme for bearer tokens
bearer_scheme = HTTPBearer(auto_error=False)


# Request/Response models
class LoginRequest(BaseModel):
    username: EmailStr
    password: str


class LoginResponse(BaseModel):
    auth_token: str
    refresh_token: str
    user: dict
    expires_at: datetime


class RefreshRequest(BaseModel):
    refresh_token: str


class RefreshResponse(BaseModel):
    auth_token: str
    expires_at: datetime


class UserInfoResponse(BaseModel):
    user_id: str
    username: str
    system_email: str
    security_level: str


# Dependency to get current user from token
async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> UserSession | None:
    """Extract and validate user from bearer token."""
    if not credentials:
        return None

    auth_service = AuthService()
    is_valid, user_info = auth_service.validate_token(credentials.credentials)

    if not is_valid or not user_info:
        return None

    # Create session object
    return UserSession(
        user_id=user_info["user_id"],
        username=user_info["username"],
        auth_token=credentials.credentials,
        security_level=user_info["security_level"],
        expires_at=None,
    )


# Routes
@router.post("/login", response_model=LoginResponse)  # type: ignore[misc]
async def login(request: LoginRequest) -> LoginResponse:
    """
    Standard login endpoint.

    Returns auth token, refresh token, and user info.
    """
    logger.info(f"Login attempt for user: {request.username}")

    auth_service = AuthService()

    # Validate credentials using login method
    success, session, message = auth_service.login(request.username, request.password)

    if not success or not session:
        logger.warning(f"Failed login attempt for user: {request.username}")
        raise HTTPException(status_code=401, detail=message or "Invalid credentials")

    # Get user from session
    user = auth_service.user_storage.get_user_by_username(request.username)
    if not user:
        raise HTTPException(status_code=500, detail="User data not found")

    # Use tokens from session
    access_token = session.auth_token
    refresh_token = session.refresh_token

    # Calculate expiry from session
    expires_at = session.expires_at

    logger.info(f"Successful login for user: {request.username}")

    return LoginResponse(
        auth_token=access_token,
        refresh_token=refresh_token or "",
        user={
            "user_id": str(user.user_id),
            "username": user.username,
            "system_email": user.system_email,
            "security_level": user.security_level.name,
        },
        expires_at=expires_at or datetime.now(timezone.utc),
    )


@router.post("/refresh", response_model=RefreshResponse)  # type: ignore[misc]
async def refresh_token(request: RefreshRequest) -> RefreshResponse:
    """
    Refresh an access token using a refresh token.

    Returns new auth token and expiry.
    """
    auth_service = AuthService()

    # Validate and refresh
    success, new_access_token, new_refresh_token = auth_service.refresh_token(
        request.refresh_token
    )

    if not success:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    # Calculate expiry
    expires_at = (
        datetime.now(timezone.utc) + auth_service.token_manager.access_token_expiry
    )

    # Note: We return the same refresh token, not the new one
    # This is a design choice - refresh tokens are long-lived
    return RefreshResponse(auth_token=new_access_token or "", expires_at=expires_at)


@router.get("/me", response_model=UserInfoResponse)  # type: ignore[misc]
async def get_current_user_info(
    current_user: UserSession = Depends(get_current_user),
) -> UserInfoResponse:
    """
    Get current user information from token.

    Requires valid auth token.
    """
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    # Get full user info
    auth_service = AuthService()
    user = auth_service.user_storage.get_user_by_id(current_user.user_id)

    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return UserInfoResponse(
        user_id=str(user.user_id),
        username=user.username,
        system_email=user.system_email,
        security_level=user.security_level.name,
    )


@router.post("/logout")  # type: ignore[misc]
async def logout(
    current_user: UserSession = Depends(get_current_user),
) -> dict[str, str]:
    """
    Logout endpoint.

    In a stateless JWT system, this is mainly for client-side cleanup.
    Could be extended to maintain a token blacklist if needed.
    """
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")

    logger.info(f"User logged out: {current_user.username}")

    # In a more complex system, we might:
    # - Add the token to a blacklist
    # - Clear server-side sessions
    # - Log the logout event

    return {"message": "Logged out successfully"}


@router.post("/validate")  # type: ignore[misc]
async def validate_token(
    current_user: UserSession | None = Depends(get_current_user),
) -> dict[str, str | bool]:
    """
    Validate an auth token.

    Returns 200 if valid, 401 if invalid.
    """
    if not current_user:
        raise HTTPException(status_code=401, detail="Invalid token")

    return {
        "valid": True,
        "user_id": current_user.user_id,
        "username": current_user.username,
    }
