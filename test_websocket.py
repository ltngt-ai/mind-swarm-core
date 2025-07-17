#!/usr/bin/env python3
"""Test WebSocket connection with user base folder functionality."""

import asyncio
import json
import sys

import websockets

# Fresh token from login
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyX2lkIjoiZWE3Yzg4YjEtNTliMS00MzNiLWFlMzAtMGU2M2Q4YTc2MmIzIiwidXNlcm5hbWUiOiJ0ZXN0QGV4YW1wbGUuY29tIiwic2VjdXJpdHlfbGV2ZWwiOjQsInR5cGUiOiJhY2Nlc3MiLCJpYXQiOjE3NTI4MzUzNTgsImV4cCI6MTc1MzQ0MDE1OH0.MYhpvJVG7xPpGjfPJUzjYYJKXdOiSGJI-6b6SjLmTD8"


async def test_websocket() -> None:
    """Test WebSocket connection and user agent creation."""

    # Connect to WebSocket
    uri = f"ws://127.0.0.1:8000/ws?token={TOKEN}"

    try:
        async with websockets.connect(uri) as websocket:
            print("Connected to WebSocket")

            # Set identity
            identity_message = {
                "type": "set_identity",
                "email_address": "user-ea7c88b1-59b1-433b-ae30-0e63d8a762b3@external.local.mind_swarm.ai",
            }
            await websocket.send(json.dumps(identity_message))

            # Wait for identity confirmation
            response = await websocket.recv()
            print(f"Identity response: {response}")

            # Now test that user agent was created in the right directory
            print("WebSocket connection successful!")
            print(
                "Check server logs for user agent creation in user-specific directory"
            )

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(test_websocket())
