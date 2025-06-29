#!/usr/bin/env python3
"""Test script for UI agent WebSocket connection."""

import asyncio
import json

import websockets


async def test_ui_agent() -> None:
    uri = "ws://127.0.0.1:8000/ws"

    async with websockets.connect(uri) as websocket:
        # Send authentication
        auth_msg = {
            "type": "auth",
            "token": "test-token",
            "user_id": "test-user",
            "email": "test@example.com",
        }
        await websocket.send(json.dumps(auth_msg))

        # Wait for auth response
        response = await websocket.recv()
        print(f"Auth response: {response}")

        # Send set_identity message
        identity_msg = {"type": "set_identity", "email_address": "test@example.com"}
        await websocket.send(json.dumps(identity_msg))

        # Wait for identity response
        response = await websocket.recv()
        print(f"Identity response: {response}")

        # Send a test message
        test_msg = {
            "type": "mail",
            "mail": {
                "headers": {"To": "ui-agent@ui_agents.local.mindswarm.ltngt.ai"},
                "subject": "Test Message",
                "body": "Hello, this is a test message to the UI agent!",
            },
        }
        await websocket.send(json.dumps(test_msg))
        mail_dict = test_msg["mail"]
        if isinstance(mail_dict, dict):
            print(f"Sent test message: {mail_dict['subject']}")

        # Wait for response
        try:
            while True:
                response = await asyncio.wait_for(websocket.recv(), timeout=10.0)
                print(f"Received: {response}")

                # Parse response
                data = json.loads(response)
                if data.get("type") == "mail_notification":
                    print(f"Got mail notification from: {data.get('from')}")
                    print(f"Subject: {data.get('subject')}")
                    print(f"Body: {data.get('body')}")
                    break
        except asyncio.TimeoutError:
            print("Timeout waiting for response")
        except Exception as e:
            print(f"Error: {e}")


if __name__ == "__main__":
    asyncio.run(test_ui_agent())
