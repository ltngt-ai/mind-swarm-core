# Server Infrastructure Code Map

## Overview
The server module provides the core WebSocket and HTTP infrastructure for MindSwarm, including authentication, connection management, and message routing.

## Architecture Decisions
- **WebSocket-First**: Primary communication via WebSocket with RFC2822 mail protocol
- **Pluggable Handlers**: WebSocketHandler interface for extensible message processing
- **JWT Authentication**: Stateless token-based auth with access/refresh tokens
- **Connection Management**: Centralized tracking of active WebSocket connections
- **CORS Support**: Configurable cross-origin resource sharing

## Key Files

### Core Server
- `main.py` - Main server application and entry point
  - `MindSwarmServer` - Core server class with FastAPI app
  - `MailHandler` - WebSocket handler for mail protocol
  - `create_app()` - Factory function for creating configured app
  - `main()` - CLI entry point

### WebSocket Infrastructure
- `websocket.py` - WebSocket connection management
  - `ConnectionManager` - Manages active connections
  - `WebSocketHandler` - Abstract handler interface
  - Connection lifecycle management
  - Message routing and broadcasting

### Authentication
- `auth_middleware.py` - WebSocket authentication middleware
  - Token extraction from headers/cookies/query
  - Session validation
  - Security level enforcement

- `auth_routes.py` - HTTP authentication endpoints
  - `/api/auth/login` - User login
  - `/api/auth/refresh` - Token refresh
  - `/api/auth/logout` - User logout
  - `/api/auth/me` - Current user info

## Common Usage

### Starting the Server
```python
from mindswarm.server import create_app
import uvicorn

app = create_app()
uvicorn.run(app, host="0.0.0.0", port=8000)
```

### CLI Usage
```bash
python -m mindswarm.server.main --host 0.0.0.0 --port 8000
```

### Custom WebSocket Handler
```python
from mindswarm.server import WebSocketHandler

class MyHandler(WebSocketHandler):
    async def handle_message(self, websocket, connection_id, message):
        # Process message
        return {"type": "response", "data": "processed"}
    
    async def on_connect(self, websocket, connection_id, authenticated, session):
        # Handle new connection
        pass
    
    async def on_disconnect(self, websocket, connection_id):
        # Handle disconnection
        pass
```

## WebSocket Protocol

### Client → Server Messages

#### Set Identity
```json
{
    "type": "set_identity",
    "email_address": "user@example.com"
}
```

#### Send Mail
```json
{
    "type": "mail",
    "mail": {
        "headers": {
            "From": "user@example.com",
            "To": "agent@project.local.mindswarm",
            "Subject": "Request",
            "X-Priority": "normal"
        },
        "body": "Message content",
        "metadata": {}
    }
}
```

### Server → Client Messages

#### Identity Confirmed
```json
{
    "type": "identity_confirmed",
    "email_address": "user@example.com",
    "connection_id": "uuid",
    "authenticated": true
}
```

#### Error
```json
{
    "type": "error",
    "error": "Error message"
}
```

## Authentication Flow

1. **HTTP Login**: POST /api/auth/login with credentials
2. **Receive Tokens**: Get access token and refresh token
3. **WebSocket Connect**: Include token in Authorization header or cookie
4. **Token Refresh**: POST /api/auth/refresh when access token expires

## Environment Variables

- `MINDSWARM_JWT_SECRET` - Required for JWT token signing
- `MINDSWARM_LOG_LEVEL` - Logging level (default: INFO)
- `MINDSWARM_CORS_ORIGINS` - Allowed CORS origins (default: *)

## Testing

See `/tests/test_server.py` for server tests covering:
- Server creation and configuration
- Health check endpoints
- CORS configuration
- WebSocket connection handling
- Authentication flow