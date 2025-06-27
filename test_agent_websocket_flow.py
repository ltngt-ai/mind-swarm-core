#!/usr/bin/env python3
"""Test the full agent-based websocket flow."""

import asyncio
import json
import websockets
from datetime import datetime


async def test_agent_websocket_flow():
    """Test the full agent-based websocket flow."""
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
        
        if response_data.get("authenticated"):
            ui_agent_email = response_data.get("ui_agent_email")
            print(f"  UI Agent created: {ui_agent_email}")
        
        # 4. Send a list_projects mail message
        print("\n4. Sending list_projects mail to UI agent...")
        mail_msg = {
            "type": "mail",
            "mail": {
                "headers": {
                    "From": user_email,
                    "To": ui_agent_email or "ui-agent@ui_agents.local.mindswarm.ltngt.ai",
                    "Subject": "List Projects",
                    "Message-ID": f"<test-{datetime.now().timestamp()}@test.mindswarm>",
                    "X-UI-Shortcut": "list_projects"
                },
                "body": json.dumps({
                    "action": "list_projects",
                    "workspace_id": None
                })
            }
        }
        await websocket.send(json.dumps(mail_msg))
        
        response = await websocket.recv()
        response_data = json.loads(response)
        print(f"✓ Mail sent response: {response_data}")
        
        # 5. Wait for agent response (if any)
        print("\n5. Waiting for agent response...")
        try:
            # Wait a bit for the agent to process and respond
            response = await asyncio.wait_for(websocket.recv(), timeout=10.0)
            response_data = json.loads(response)
            print(f"✓ Agent response: {response_data}")
        except asyncio.TimeoutError:
            print("⚠ No agent response received within timeout")
            print("  (This is expected if UI agent isn't fully wired up yet)")
        
        # 6. Test direct tool call
        print("\n6. Testing direct tool call...")
        tool_msg = {
            "type": "mail",
            "mail": {
                "headers": {
                    "From": user_email,
                    "To": "list_projects@tools.local.mindswarm.ltngt.ai",
                    "Subject": "Direct Tool Call",
                    "Message-ID": f"<tool-{datetime.now().timestamp()}@test.mindswarm>"
                },
                "body": json.dumps({
                    "workspace_id": None
                })
            }
        }
        await websocket.send(json.dumps(tool_msg))
        
        response = await websocket.recv()
        response_data = json.loads(response)
        print(f"✓ Tool call response: {response_data}")
    
    print("\n✓ Agent websocket flow test completed!")


if __name__ == "__main__":
    asyncio.run(test_agent_websocket_flow())