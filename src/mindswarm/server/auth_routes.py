"""Authentication routes for MindSwarm server."""

from typing import Optional

from fastapi import APIRouter, HTTPException, Depends, Response, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel

from mindswarm.auth import TokenManager, PasswordManager, User, SecurityLevel
from mindswarm.core import get_logger


logger = get_logger(__name__)
router = APIRouter(prefix="/api/auth", tags=["authentication"])
security = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    """Login request model."""
    username: str
    password: str


class LoginResponse(BaseModel):
    """Login response model."""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = 900  # 15 minutes in seconds
    user: dict


class RefreshRequest(BaseModel):
    """Token refresh request model."""
    refresh_token: str


class RefreshResponse(BaseModel):
    """Token refresh response model."""
    access_token: str
    token_type: str = "bearer"
    expires_in: int = 900


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[dict]:
    """Get current user from JWT token."""
    if not credentials:
        return None
    
    try:
        token_manager = TokenManager()
        is_valid, payload = token_manager.verify_access_token(credentials.credentials)
        
        if is_valid and payload:
            return {
                "user_id": payload.get("user_id"),
                "username": payload.get("username"),
                "security_level": SecurityLevel(payload.get("security_level", SecurityLevel.USER.value))
            }
    except Exception as e:
        logger.error(f"Failed to verify token: {e}")
    
    return None


@router.post("/login", response_model=LoginResponse)
async def login(request: LoginRequest, response: Response):
    """Authenticate user and return tokens."""
    # NOTE: This is a placeholder implementation
    # In production, this would integrate with a user storage service
    
    # For now, create a mock user for testing
    if request.username == "test@example.com" and request.password == "password":
        # Create mock user
        user = User(
            user_id="test-user-123",
            username=request.username,
            password_hash="mock-hash",
            system_email=f"user-test@external.local.mindswarm.ltngt.ai",
            security_level=SecurityLevel.USER
        )
        
        # Generate tokens
        token_manager = TokenManager()
        access_token = token_manager.generate_access_token(
            user.user_id,
            user.username,
            user.security_level
        )
        refresh_token = token_manager.generate_refresh_token(user.user_id)
        
        # Set refresh token as httpOnly cookie
        response.set_cookie(
            key="refresh_token",
            value=refresh_token,
            httponly=True,
            secure=True,
            samesite="lax",
            max_age=7 * 24 * 60 * 60  # 7 days
        )
        
        return LoginResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            user=user.to_dict()
        )
    
    raise HTTPException(status_code=401, detail="Invalid credentials")


@router.post("/refresh", response_model=RefreshResponse)
async def refresh_token(request: RefreshRequest):
    """Refresh access token using refresh token."""
    token_manager = TokenManager()
    
    # Verify refresh token
    is_valid, payload = token_manager.verify_refresh_token(request.refresh_token)
    if not is_valid:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    
    # Generate new access token
    # NOTE: In production, would look up full user details
    user_id = payload["user_id"]
    
    # For now, use mock data
    access_token = token_manager.generate_access_token(
        user_id,
        "test@example.com",  # Would be looked up
        SecurityLevel.USER   # Would be looked up
    )
    
    return RefreshResponse(access_token=access_token)


@router.post("/logout")
async def logout(response: Response, current_user: Optional[dict] = Depends(get_current_user)):
    """Logout user by clearing tokens."""
    # Clear refresh token cookie
    response.delete_cookie(key="refresh_token")
    
    # NOTE: In production, might also invalidate tokens server-side
    
    return {"message": "Logged out successfully"}


@router.get("/me")
async def get_me(current_user: Optional[dict] = Depends(get_current_user)):
    """Get current user information."""
    if not current_user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    return current_user