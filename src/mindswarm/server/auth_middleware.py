"""
Authentication middleware for MindSwarm server.

This module provides middleware for authenticating WebSocket connections
and HTTP requests using JWT tokens.
"""

from typing import Optional, Tuple

from fastapi import HTTPException, Query, Request, WebSocket, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from mindswarm.auth import AuthenticatedSession, SecurityLevel, TokenManager
from mindswarm.core import get_logger


logger = get_logger(__name__)


class AuthMiddleware:
    """Handles authentication for HTTP and WebSocket connections."""
    
    def __init__(self, token_manager: TokenManager):
        """Initialize the authentication middleware.
        
        Args:
            token_manager: Token manager for JWT operations
        """
        self.token_manager = token_manager
        self.bearer_scheme = HTTPBearer(auto_error=False)
    
    def extract_token_from_request(self, request: Request) -> Optional[str]:
        """Extract JWT token from HTTP request.
        
        Checks in order:
        1. Authorization header (Bearer token)
        2. auth_token cookie
        3. token query parameter
        
        Args:
            request: FastAPI request object
            
        Returns:
            JWT token string or None
        """
        # Check Authorization header
        credentials = self.bearer_scheme(request)
        if credentials and isinstance(credentials, HTTPAuthorizationCredentials):
            return credentials.credentials
        
        # Check cookie
        token = request.cookies.get("auth_token")
        if token:
            return token
        
        # Check query parameter
        token = request.query_params.get("token")
        if token:
            return token
        
        return None
    
    async def extract_token_from_websocket(self, websocket: WebSocket) -> Optional[str]:
        """Extract JWT token from WebSocket connection.
        
        Checks in order:
        1. token query parameter
        2. auth_token cookie
        3. Authorization header
        
        Args:
            websocket: FastAPI WebSocket object
            
        Returns:
            JWT token string or None
        """
        # Check query parameter (most common for WebSocket)
        token = websocket.query_params.get("token")
        if token:
            return token
        
        # Check cookie
        token = websocket.cookies.get("auth_token")
        if token:
            return token
        
        # Check Authorization header (less common for WebSocket)
        auth_header = websocket.headers.get("Authorization")
        if auth_header and auth_header.startswith("Bearer "):
            return auth_header[7:]
        
        return None
    
    def verify_token(self, token: str) -> Tuple[bool, Optional[AuthenticatedSession]]:
        """Verify a JWT token and create session.
        
        Args:
            token: JWT token to verify
            
        Returns:
            Tuple of (is_valid, session)
        """
        is_valid, payload = self.token_manager.verify_access_token(token)
        
        if not is_valid:
            return False, None
        
        # Create authenticated session
        session = AuthenticatedSession(
            user_id=payload["user_id"],
            username=payload.get("username", ""),
            auth_token=token,
            security_level=SecurityLevel(payload.get("security_level", SecurityLevel.USER.value))
        )
        
        return True, session
    
    async def authenticate_request(
        self,
        request: Request,
        required_level: SecurityLevel = SecurityLevel.USER
    ) -> AuthenticatedSession:
        """Authenticate an HTTP request.
        
        Args:
            request: FastAPI request object
            required_level: Minimum security level required
            
        Returns:
            Authenticated session
            
        Raises:
            HTTPException: If authentication fails
        """
        token = self.extract_token_from_request(request)
        
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No authentication token provided",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        is_valid, session = self.verify_token(token)
        
        if not is_valid or not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Check security level
        if not session.security_level.can_access_level(required_level):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required: {required_level}, Have: {session.security_level}"
            )
        
        return session
    
    async def authenticate_websocket(
        self,
        websocket: WebSocket,
        required_level: SecurityLevel = SecurityLevel.USER
    ) -> Optional[AuthenticatedSession]:
        """Authenticate a WebSocket connection.
        
        Args:
            websocket: FastAPI WebSocket object
            required_level: Minimum security level required
            
        Returns:
            Authenticated session or None if authentication fails
        """
        token = await self.extract_token_from_websocket(websocket)
        
        if not token:
            logger.warning(
                "WebSocket connection without authentication token",
                client=websocket.client
            )
            return None
        
        is_valid, session = self.verify_token(token)
        
        if not is_valid or not session:
            logger.warning(
                "WebSocket connection with invalid token",
                client=websocket.client
            )
            return None
        
        # Check security level
        if not session.security_level.can_access_level(required_level):
            logger.warning(
                "WebSocket connection with insufficient permissions",
                client=websocket.client,
                required_level=required_level,
                user_level=session.security_level
            )
            return None
        
        logger.info(
            "WebSocket authenticated",
            user_id=session.user_id,
            username=session.username,
            security_level=session.security_level
        )
        
        return session


class RequireAuth:
    """Dependency for requiring authentication on endpoints."""
    
    def __init__(
        self,
        auth_middleware: AuthMiddleware,
        required_level: SecurityLevel = SecurityLevel.USER
    ):
        """Initialize the auth requirement.
        
        Args:
            auth_middleware: Authentication middleware instance
            required_level: Minimum security level required
        """
        self.auth_middleware = auth_middleware
        self.required_level = required_level
    
    async def __call__(self, request: Request) -> AuthenticatedSession:
        """Authenticate the request.
        
        Args:
            request: FastAPI request object
            
        Returns:
            Authenticated session
            
        Raises:
            HTTPException: If authentication fails
        """
        return await self.auth_middleware.authenticate_request(
            request,
            self.required_level
        )


class WebSocketAuthMiddleware:
    """Simplified WebSocket authentication middleware for compatibility."""
    
    def __init__(self, token_manager: Optional[TokenManager] = None):
        """Initialize the WebSocket auth middleware.
        
        Args:
            token_manager: Optional token manager (will create one if not provided)
        """
        self.token_manager = token_manager or TokenManager()
        self.auth_middleware = AuthMiddleware(self.token_manager)
    
    async def authenticate_websocket(
        self, 
        websocket: WebSocket
    ) -> Tuple[bool, Optional[AuthenticatedSession], str]:
        """Authenticate a WebSocket connection.
        
        Args:
            websocket: FastAPI WebSocket object
            
        Returns:
            Tuple of (authenticated, session, message)
        """
        try:
            session = await self.auth_middleware.authenticate_websocket(websocket)
            if session:
                return True, session, "Authenticated successfully"
            else:
                return False, None, "Authentication failed - no valid token"
        except Exception as e:
            logger.debug(f"WebSocket authentication error: {e}")
            return False, None, f"Authentication error: {str(e)}"