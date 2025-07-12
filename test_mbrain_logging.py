#!/usr/bin/env python3
"""Test script to trigger M-brain execution and verify LLM logging."""

import asyncio
import json

import aiohttp


async def send_mail_to_agent() -> None:
    """Send a test mail to trigger M-brain execution."""
    agent_email = "ui_2e5ed7bf@ui_agents.local.mind-swarm.ai"

    payload = {
        "to": agent_email,
        "subject": "Test LLM Logging",
        "body": "Please analyze this message and respond with your thoughts on the current state of AI development.",
    }

    async with aiohttp.ClientSession() as session:
        try:
            # Try WebSocket approach first
            import websockets

            ws_url = "ws://localhost:8000/ws"

            async with websockets.connect(ws_url) as websocket:
                # Send mail command
                message = {"type": "send_mail", "data": payload}

                await websocket.send(json.dumps(message))

                # Wait for response
                response = await websocket.recv()
                print(f"WebSocket response: {response}")

        except Exception as e:
            print(f"WebSocket failed: {e}")

            # Fallback to HTTP if available
            try:
                async with session.post(
                    "http://localhost:8000/api/mail/send", json=payload
                ) as response:
                    if response.status == 200:
                        result = await response.json()
                        print(f"Mail sent successfully: {result}")
                    else:
                        print(f"Failed to send mail: {response.status}")
            except Exception as e2:
                print(f"HTTP also failed: {e2}")


if __name__ == "__main__":
    asyncio.run(send_mail_to_agent())
