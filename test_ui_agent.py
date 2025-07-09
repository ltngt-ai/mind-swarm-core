#!/usr/bin/env python3
"""Test script to send a message to the UI agent."""

import asyncio
import json

import websockets


async def test_ui_agent():
    uri = "ws://localhost:8000/ws"

    async with websockets.connect(uri) as websocket:
        # Send authentication
        auth_msg = {"type": "auth", "token": "test-token"}
        await websocket.send(json.dumps(auth_msg))

        # Wait for auth response
        response = await websocket.recv()
        print(f"Auth response: {response}")

        # Send a message to the UI agent
        message = {
            "type": "send_mail",
            "to": "ui_agents",
            "subject": "Knowledge Packs Request",
            "body": "Please list all available knowledge packs",
        }

        print(f"Sending: {json.dumps(message, indent=2)}")
        await websocket.send(json.dumps(message))

        # Wait for responses
        while True:
            try:
                response = await asyncio.wait_for(websocket.recv(), timeout=10.0)
                print(f"Received: {response}")

                # Parse and check if it's the mail response
                data = json.loads(response)
                if (
                    data.get("type") == "mail"
                    and "knowledge pack" in data.get("body", "").lower()
                ):
                    print("\nGot response about knowledge packs!")
                    break

            except asyncio.TimeoutError:
                print("Timeout waiting for response")
                break
            except Exception as e:
                print(f"Error: {e}")
                break


if __name__ == "__main__":
    asyncio.run(test_ui_agent())
