"""Tests for the MindSwarm server infrastructure."""

import pytest
from fastapi.testclient import TestClient

from mindswarm.server import create_app


class TestServer:
    """Test the server basics."""
    
    def test_create_app(self):
        """Test creating the FastAPI app."""
        app = create_app()
        assert app is not None
        assert app.title == "MindSwarm Core Server"
    
    def test_health_endpoint(self):
        """Test the health check endpoint."""
        app = create_app()
        client = TestClient(app)
        
        response = client.get("/health")
        assert response.status_code == 200
        
        data = response.json()
        assert data["status"] == "healthy"
        assert data["service"] == "mindswarm-core"
        assert "timestamp" in data
        assert data["connections"] == 0
    
    def test_root_endpoint(self):
        """Test the root endpoint."""
        app = create_app()
        client = TestClient(app)
        
        response = client.get("/")
        assert response.status_code == 200
        
        data = response.json()
        assert data["service"] == "MindSwarm Core Server"
        assert data["version"] == "0.1.0"
        assert "endpoints" in data
        assert data["endpoints"]["websocket"] == "/ws"
        assert data["endpoints"]["health"] == "/health"
    
    def test_cors_headers(self):
        """Test CORS headers are set."""
        app = create_app()
        client = TestClient(app)
        
        # Test CORS headers on a regular GET request
        response = client.get("/health", headers={"Origin": "http://localhost:3000"})
        assert response.status_code == 200
        # CORS middleware adds these headers
        assert "access-control-allow-origin" in response.headers or response.headers.get("access-control-allow-origin") == "*"