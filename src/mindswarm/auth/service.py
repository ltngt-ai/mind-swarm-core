"""Authentication service for MindSwarm."""

from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

from mindswarm.core.logging import get_logger
from mindswarm.storage.user_storage import UserStorage

from .models import AuthenticatedSession, SecurityLevel, User
from .password import PasswordManager
from .permissions import PermissionChecker
from .tokens import TokenManager

logger = get_logger(__name__)


class AuthService:
    """Main authentication service handling login, logout, and session management."""
    
    def __init__(self, 
                 user_storage: Optional[UserStorage] = None,
                 token_manager: Optional[TokenManager] = None,
                 password_manager: Optional[PasswordManager] = None):
        """Initialize authentication service.
        
        Args:
            user_storage: User storage instance
            token_manager: Token manager instance
            password_manager: Password manager instance
        """
        self.user_storage = user_storage or UserStorage()
        self.token_manager = token_manager or TokenManager()
        self.password_manager = password_manager or PasswordManager()
        self.permission_checker = PermissionChecker()
        
        # Track active sessions in memory (could be Redis in production)
        self._sessions: Dict[str, AuthenticatedSession] = {}
        
        # Track login attempts for rate limiting
        self._login_attempts: Dict[str, list] = {}
        self._max_attempts = 5
        self._lockout_duration = timedelta(minutes=15)
    
    def register_user(self, 
                     username: str, 
                     password: str,
                     security_level: SecurityLevel = SecurityLevel.USER) -> Tuple[bool, str]:
        """Register a new user.
        
        Args:
            username: Username (often an email address)
            password: Plain text password
            security_level: Security level for the user
            
        Returns:
            Tuple of (success, message)
        """
        # Check if user already exists
        if self.user_storage.user_exists(username):
            return False, "User with this username already exists"
        
        # Validate password strength
        is_valid, error_msg = self.password_manager.validate_password_strength(password)
        if not is_valid:
            return False, error_msg
        
        # Hash password
        password_hash = self.password_manager.hash_password(password)
        
        # Create user with system email
        user = User(
            username=username,
            password_hash=password_hash,
            security_level=security_level
        )
        
        # Generate system email address for MindSwarm mailbox
        # Use user_id to ensure uniqueness
        user.system_email = f"user-{user.user_id}@external.local.mindswarm.ltngt.ai"
        
        if self.user_storage.create_user(user):
            # Register mailbox for the system_email
            from mindswarm.core.communication.mailbox import get_mailbox
            mailbox = get_mailbox()
            mailbox.register_mailbox(
                email_address=user.system_email,
                agent_id=user.user_id,  # Use user_id as agent_id for external users
                project_id="external",  # External users belong to special "external" project
                metadata={"type": "user", "username": user.username}
            )
            return True, f"User {username} created successfully"
        else:
            return False, "Failed to create user"
    
    def login(self, 
              username: str, 
              password: str,
              ip_address: Optional[str] = None,
              user_agent: Optional[str] = None) -> Tuple[bool, Optional[AuthenticatedSession], str]:
        """Authenticate a user and create a session.
        
        Args:
            username: Username (often an email address)
            password: Plain text password
            ip_address: Client IP address
            user_agent: Client user agent string
            
        Returns:
            Tuple of (success, session, message)
        """
        # Check rate limiting
        if self._is_rate_limited(username):
            return False, None, "Too many login attempts. Please try again later."
        
        # Get user
        user = self.user_storage.get_user_by_username(username)
        if not user:
            self._record_failed_attempt(username)
            return False, None, "Invalid username or password"
        
        # Check if user is active
        if not user.is_active:
            return False, None, "Account is disabled"
        
        # Verify password
        if not self.password_manager.verify_password(password, user.password_hash):
            self._record_failed_attempt(username)
            return False, None, "Invalid username or password"
        
        # Check if password needs rehashing
        if self.password_manager.needs_rehash(user.password_hash):
            # Rehash with updated parameters
            user.password_hash = self.password_manager.hash_password(password)
            user.updated_at = datetime.utcnow()
            self.user_storage.update_user(user)
        
        # Clear login attempts on successful login
        self._clear_login_attempts(username)
        
        # Generate tokens
        access_token = self.token_manager.generate_access_token(
            user.user_id, user.username, user.security_level
        )
        refresh_token = self.token_manager.generate_refresh_token(user.user_id)
        
        # Create session
        session = AuthenticatedSession(
            user_id=user.user_id,
            username=user.username,
            system_email=user.system_email,
            auth_token=access_token,
            refresh_token=refresh_token,
            security_level=user.security_level,
            expires_at=datetime.utcnow() + self.token_manager.access_token_expiry,
            ip_address=ip_address,
            user_agent=user_agent
        )
        
        # Store session
        self._sessions[session.session_id] = session
        
        return True, session, "Login successful"
    
    def logout(self, session_id: str) -> bool:
        """Logout a user by invalidating their session.
        
        Args:
            session_id: Session ID to invalidate
            
        Returns:
            True if logged out successfully
        """
        if session_id in self._sessions:
            del self._sessions[session_id]
            return True
        return False
    
    def validate_token(self, token: str) -> Tuple[bool, Optional[Dict]]:
        """Validate an access token.
        
        Args:
            token: JWT access token
            
        Returns:
            Tuple of (is_valid, user_info)
        """
        is_valid, payload = self.token_manager.verify_access_token(token)
        
        if is_valid and payload:
            user_info = {
                "user_id": payload.get("user_id"),
                "username": payload.get("username", ""),
                "security_level": SecurityLevel(payload.get("security_level", SecurityLevel.USER.value)),
            }
            return True, user_info
        
        return False, None
    
    def refresh_token(self, refresh_token: str) -> Tuple[bool, Optional[str], Optional[str]]:
        """Refresh an access token using a refresh token.
        
        Args:
            refresh_token: JWT refresh token
            
        Returns:
            Tuple of (success, new_access_token, new_refresh_token)
        """
        is_valid, payload = self.token_manager.verify_refresh_token(refresh_token)
        
        if not is_valid or not payload:
            return False, None, None
        
        # Get user to ensure they still exist and are active
        user = self.user_storage.get_user_by_id(payload["user_id"])
        if not user or not user.is_active:
            return False, None, None
        
        # Generate new tokens
        new_access_token = self.token_manager.generate_access_token(
            user.user_id, user.username, user.security_level
        )
        new_refresh_token = self.token_manager.rotate_refresh_token(refresh_token)
        
        return True, new_access_token, new_refresh_token
    
    def get_session(self, session_id: str) -> Optional[AuthenticatedSession]:
        """Get a session by ID.
        
        Args:
            session_id: Session ID to retrieve
            
        Returns:
            Session object if found and valid
        """
        session = self._sessions.get(session_id)
        if session and not session.is_expired():
            return session
        return None
    
    def update_session_activity(self, session_id: str):
        """Update the last activity time for a session.
        
        Args:
            session_id: Session ID to update
        """
        if session_id in self._sessions:
            self._sessions[session_id].last_activity = datetime.utcnow()
    
    def change_password(self, user_id: str, old_password: str, new_password: str) -> Tuple[bool, str]:
        """Change a user's password.
        
        Args:
            user_id: User ID
            old_password: Current password
            new_password: New password
            
        Returns:
            Tuple of (success, message)
        """
        user = self.user_storage.get_user_by_id(user_id)
        if not user:
            return False, "User not found"
        
        # Verify old password
        if not self.password_manager.verify_password(old_password, user.password_hash):
            return False, "Current password is incorrect"
        
        # Validate new password
        is_valid, error_msg = self.password_manager.validate_password_strength(new_password)
        if not is_valid:
            return False, error_msg
        
        # Update password
        user.password_hash = self.password_manager.hash_password(new_password)
        user.updated_at = datetime.utcnow()
        
        if self.user_storage.update_user(user):
            # Invalidate all sessions for this user
            self._invalidate_user_sessions(user_id)
            return True, "Password changed successfully"
        
        return False, "Failed to update password"
    
    def _is_rate_limited(self, email: str) -> bool:
        """Check if an email is rate limited.
        
        Args:
            email: Email to check
            
        Returns:
            True if rate limited
        """
        if email not in self._login_attempts:
            return False
        
        # Remove old attempts
        cutoff_time = datetime.utcnow() - self._lockout_duration
        self._login_attempts[email] = [
            attempt for attempt in self._login_attempts[email]
            if attempt > cutoff_time
        ]
        
        return len(self._login_attempts[email]) >= self._max_attempts
    
    def _record_failed_attempt(self, email: str):
        """Record a failed login attempt.
        
        Args:
            email: Email that failed login
        """
        if email not in self._login_attempts:
            self._login_attempts[email] = []
        
        self._login_attempts[email].append(datetime.utcnow())
    
    def _clear_login_attempts(self, email: str):
        """Clear login attempts for an email.
        
        Args:
            email: Email to clear attempts for
        """
        if email in self._login_attempts:
            del self._login_attempts[email]
    
    def _invalidate_user_sessions(self, user_id: str):
        """Invalidate all sessions for a user.
        
        Args:
            user_id: User ID to invalidate sessions for
        """
        sessions_to_remove = [
            session_id for session_id, session in self._sessions.items()
            if session.user_id == user_id
        ]
        
        for session_id in sessions_to_remove:
            del self._sessions[session_id]
    
    def register_all_user_mailboxes(self):
        """Register mailboxes for all existing users.
        
        This should be called on system startup to ensure all user
        system_email addresses have registered mailboxes.
        """
        from mindswarm.core.communication.mailbox import get_mailbox
        mailbox = get_mailbox()
        
        # Get all users
        users = self.user_storage.list_users(limit=10000)  # Get all users
        
        registered_count = 0
        for user in users:
            if user.system_email:
                try:
                    mailbox.register_mailbox(
                        email_address=user.system_email,
                        agent_id=user.user_id,
                        project_id="external",
                        metadata={"type": "user", "username": user.username}
                    )
                    registered_count += 1
                except Exception as e:
                    logger.warning(f"Failed to register mailbox for {user.email}: {e}")
        
        logger.info(f"Registered {registered_count} user mailboxes on startup")