#!/usr/bin/env python3
"""Test the websocket flow: auth, identity, and mail."""

import asyncio
import json
import websockets
from datetime import datetime


async def test_websocket_flow():
    """Test the full websocket flow."""
    # First, login via HTTP to get auth token
    import httpx
    
    # 1. Login
    print("1. Testing HTTP login...")
    async with httpx.AsyncClient() as client:
        login_response = await client.post(
            "http://localhost:8000/api/auth/login",
            json={"username": "test@example.com", "password": "TestPassword123!"}
        )
        
        if login_response.status_code == 200:
            auth_data = login_response.json()
            auth_token = auth_data["auth_token"]
            user_email = auth_data["user"]["system_email"]
            print(f"✓ Login successful! Token: {auth_token[:20]}...")
            print(f"  System email: {user_email}")
        else:
            print(f"✗ Login failed: {login_response.text}")
            return
    
    # 2. Connect to websocket with auth token
    print("\n2. Connecting to WebSocket with auth...")
    # Note: websockets library needs headers in a different format
    headers = [("Authorization", f"Bearer {auth_token}")]
    
    async with websockets.connect(
        "ws://localhost:8000/ws",
        additional_headers=headers
    ) as websocket:
        print("✓ WebSocket connected")
        
        # 3. Set identity
        print("\n3. Setting identity...")
        identity_msg = {
            "type": "set_identity",
            "email_address": user_email
        }
        await websocket.send(json.dumps(identity_msg))
        
        response = await websocket.recv()
        response_data = json.loads(response)
        print(f"✓ Identity response: {response_data}")
        
        # 4. Send a mail message
        print("\n4. Sending mail...")
        mail_msg = {
            "type": "mail",
            "mail": {
                "headers": {
                    "From": user_email,
                    "To": "list_projects@ui_agents.local.mindswarm.ltngt.ai",
                    "Subject": "List Projects",
                    "Message-ID": f"<{datetime.now().timestamp()}@test>"
                },
                "body": "Please list all projects"
            }
        }
        await websocket.send(json.dumps(mail_msg))
        
        response = await websocket.recv()
        response_data = json.loads(response)
        print(f"✓ Mail response: {response_data}")
        
        # 5. Test unauthenticated flow
        print("\n5. Testing unauthenticated identity...")
        # Close authenticated connection
        await websocket.close()
    
    # Connect without auth
    async with websockets.connect("ws://localhost:8000/ws") as websocket:
        print("✓ WebSocket connected (no auth)")
        
        # Set identity without auth
        identity_msg = {
            "type": "set_identity",
            "email_address": "anon@example.com"
        }
        await websocket.send(json.dumps(identity_msg))
        
        response = await websocket.recv()
        response_data = json.loads(response)
        print(f"✓ Anonymous identity response: {response_data}")
        
        # Try to send mail without auth (should fail for non-AUTH addresses)
        mail_msg = {
            "type": "mail",
            "mail": {
                "headers": {
                    "From": "anon@example.com",
                    "To": "some_agent@project.local.mindswarm.ltngt.ai",
                    "Subject": "Test"
                },
                "body": "Test message"
            }
        }
        await websocket.send(json.dumps(mail_msg))
        
        response = await websocket.recv()
        response_data = json.loads(response)
        print(f"✓ Restricted mail response: {response_data}")
    
    print("\n✓ All websocket flow tests completed!")


if __name__ == "__main__":
    asyncio.run(test_websocket_flow())