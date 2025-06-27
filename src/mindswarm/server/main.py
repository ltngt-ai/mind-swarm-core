#!/usr/bin/env python3
"""
MindSwarm Server - Core WebSocket Infrastructure

This provides the core server infrastructure for MindSwarm:
- WebSocket support for real-time RFC2822 mail communication
- Authentication middleware integration
- Basic health endpoints
- Extensible handler system
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Optional, Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import uvicorn

from mindswarm.core import setup_logging, get_logger
from .auth_routes import router as auth_router


logger = get_logger(__name__)


class MindSwarmServer:
    """Core MindSwarm server infrastructure."""
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.app = FastAPI(
            title="MindSwarm Core Server",
            version="0.1.0",
            description="Core WebSocket infrastructure for MindSwarm"
        )
        
        # Setup
        self._setup_cors()
        self._setup_routes()
        self._setup_events()
    
    def _setup_cors(self):
        """Configure CORS middleware."""
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=self.config.get("cors_origins", ["*"]),
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
    
    def _setup_routes(self):
        """Setup HTTP and WebSocket routes."""
        
        # Add auth routes
        self.app.include_router(auth_router)
        
        @self.app.get("/health")
        async def health_check():
            """Health check endpoint."""
            return JSONResponse(content={
                "status": "healthy",
                "service": "mindswarm-core",
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "connections": 0  # Simplified for now
            })
        
        @self.app.get("/")
        async def root():
            """Root endpoint."""
            return JSONResponse(content={
                "service": "MindSwarm Core Server",
                "version": "0.1.0",
                "endpoints": {
                    "websocket": "/ws",
                    "health": "/health"
                }
            })
        
        @self.app.websocket("/ws")
        async def websocket_endpoint(websocket: WebSocket):
            """WebSocket endpoint for mail communication."""
            await websocket.accept()
            
            try:
                while True:
                    # Receive message
                    data = await websocket.receive_text()
                    message = json.loads(data)
                    
                    # Echo back for now (simplified)
                    response = {
                        "type": "echo",
                        "original": message,
                        "timestamp": datetime.now(timezone.utc).isoformat()
                    }
                    
                    await websocket.send_text(json.dumps(response))
                    
            except WebSocketDisconnect:
                logger.info("WebSocket disconnected")
            except Exception as e:
                logger.error(f"WebSocket error: {e}")
    
    def _setup_events(self):
        """Setup application lifecycle events."""
        
        @self.app.on_event("startup")
        async def startup_event():
            """Handle server startup."""
            logger.info("Starting MindSwarm Core Server...")
            logger.info("MindSwarm Core Server started successfully")
        
        @self.app.on_event("shutdown")
        async def shutdown_event():
            """Handle server shutdown."""
            logger.info("Shutting down MindSwarm Core Server...")
            logger.info("MindSwarm Core Server shutdown complete")


def create_app(config: Optional[Dict[str, Any]] = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    
    # Setup logging
    log_level = config.get("log_level", "INFO") if config else "INFO"
    port = config.get("port", 8000) if config else 8000
    
    # Enable file logging with structured JSON output
    log_paths = setup_logging(
        level=log_level,
        structured=True,
        enable_file_logging=True,
        log_dir="logs",
        port=port
    )
    
    if log_paths:
        logger.info("File logging enabled", log_paths=log_paths)
    
    # Create server
    server = MindSwarmServer(config)
    return server.app


def main():
    """Main entry point for CLI."""
    import argparse
    
    parser = argparse.ArgumentParser(description="MindSwarm Core Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host to bind to")
    parser.add_argument("--port", type=int, default=8000, help="Port to bind to")
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    parser.add_argument("--log-file", help="Log file path")
    
    args = parser.parse_args()
    
    # Create config
    config = {
        "log_level": args.log_level,
        "log_file": args.log_file,
        "port": args.port,
    }
    
    # Create app
    app = create_app(config)
    
    # Print startup banner
    print("🧠 MindSwarm Core Server")
    print("=" * 50)
    print(f"\nStarting server on http://{args.host}:{args.port}")
    print("\nEndpoints:")
    print(f"  WebSocket: ws://{args.host}:{args.port}/ws")
    print(f"  Health: http://{args.host}:{args.port}/health")
    print("\nPress Ctrl+C to stop\n")
    
    # Run server
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower()
    )


if __name__ == "__main__":
    main()