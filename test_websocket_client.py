#!/usr/bin/env python3
"""
Simple WebSocket client to test user agent functionality.
"""

import asyncio
import json

import websockets


async def test_user_agent() -> None:
    # Extract token from the login response
    token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyX2lkIjoiZWE3Yzg4YjEtNTliMS00MzNiLWFlMzAtMGU2M2Q4YTc2MmIzIiwidXNlcm5hbWUiOiJ0ZXN0QGV4YW1wbGUuY29tIiwic2VjdXJpdHlfbGV2ZWwiOjQsInR5cGUiOiJhY2Nlc3MiLCJpYXQiOjE3NTI3NTczMDcsImV4cCI6MTc1MzM2MjEwN30.lcc7HhOcagOv_mTE7fwa5xCh1EII5x1POumQXSbBe9I"

    uri = f"ws://localhost:8000/ws?token={token}"

    async with websockets.connect(uri) as websocket:
        print("Connected to WebSocket")

        # Send identity message
        identity_message = {
            "type": "set_identity",
            "email_address": "user-ea7c88b1-59b1-433b-ae30-0e63d8a762b3@external.local.mind_swarm.ai",
        }
        await websocket.send(json.dumps(identity_message))

        # Receive response
        response = await websocket.recv()
        print("Identity response:", response)

        # Send a simple mail message to trigger the agent
        mail_message = {
            "type": "mail",
            "mail": {
                "headers": {
                    "To": "user-ea7c88b1-test@system.local.mind-swarm.ai",
                    "Subject": "Test message",
                },
                "body": "Hello, this is a test message to see if the agent works.",
            },
        }
        await websocket.send(json.dumps(mail_message))

        # Receive response
        response = await websocket.recv()
        print("Mail response:", response)

        # Wait a bit to see if there are notifications
        try:
            while True:
                response = await asyncio.wait_for(websocket.recv(), timeout=5)
                print("Notification:", response)
        except asyncio.TimeoutError:
            print("No more notifications received")


if __name__ == "__main__":
    asyncio.run(test_user_agent())
