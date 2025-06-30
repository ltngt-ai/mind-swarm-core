# Authentication Infrastructure Code Map

## Overview
The auth module provides comprehensive authentication and authorization infrastructure for MindSwarm, including user management, password hashing, JWT tokens, and security levels.

## Architecture Decisions
- **JWT-based Authentication**: Stateless token-based auth for scalability
- **Argon2 Password Hashing**: Industry-standard secure password storage
- **Security Levels**: Hierarchical permission system (Agent < User < Admin)
- **Token Rotation**: Refresh tokens for secure long-lived sessions
- **Flexible Token Extraction**: Support for headers, cookies, and query params

## Key Files

### Core Models
- `models.py` - Authentication data models
  - `User` - User account with credentials and settings
  - `AuthenticatedSession` - Active session information
  - `SecurityLevel` - Permission hierarchy enum

### Security Components
- `password.py` - Password management using Argon2
  - Password hashing and verification
  - Password strength validation
  - Secure password generation
  - API key generation

- `tokens.py` - JWT token management
  - Access token generation (15min expiry)
  - Refresh token generation (7 day expiry)
  - Token verification and rotation
  - User info extraction

## Security Levels

```python
class SecurityLevel(IntEnum):
    AGENT = 1              # Normal agent (project-scoped)
    PRIVILEGED_AGENT = 2   # Cross-project agent access
    USER = 4               # Human users and external AI
    ADMIN = 5              # Full system access
```

The `can_access_level()` method checks if a level can access resources requiring another level.

## Common Usage

### User Creation
```python
from mindswarm.auth import User, PasswordManager

pm = PasswordManager()
user = User(
    username="user@example.com",
    password_hash=pm.hash_password("SecurePass123!"),
    system_email="user-123@external.local.mindswarm.ltngt.ai",
    security_level=SecurityLevel.USER
)
```

### Token Generation
```python
from mindswarm.auth import TokenManager

tm = TokenManager()  # Requires MIND_SWARM_JWT_SECRET env var

# Generate tokens
access_token = tm.generate_access_token(
    user.user_id,
    user.username,
    user.security_level
)
refresh_token = tm.generate_refresh_token(user.user_id)
```

### Password Validation
```python
from mindswarm.auth import PasswordManager

pm = PasswordManager()

# Validate password strength
is_valid, error_msg = pm.validate_password_strength("MyPass123!")

# Generate secure password
secure_password = pm.generate_secure_password(length=16)
```

## Environment Variables

- `MIND_SWARM_JWT_SECRET` - Required secret key for JWT signing

## Token Lifetimes

- **Access Token**: 15 minutes
- **Refresh Token**: 7 days

## Password Requirements

Passwords must contain:
- At least 8 characters
- One uppercase letter
- One lowercase letter
- One number
- One special character

## Testing

See `/tests/test_auth.py` for comprehensive tests covering:
- Security level hierarchy
- User serialization
- Session management
- Password hashing and validation
- Token generation and verification
