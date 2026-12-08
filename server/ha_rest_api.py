import os
import httpx
from typing import Any, Dict, Optional
import asyncio

HA_URL = os.getenv("HA_URL", "http://192.168.2.215:8123")

# Long-lived HA access token. Accepts HA_TOKEN or API_KEY from the environment.
HA_TOKEN = os.getenv("HA_TOKEN") or os.getenv("API_KEY", "")

async def call_ha_script(script_name: str, variables: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:

    if not HA_TOKEN:
        return {
            "success": False,
            "error": "Home Assistant token not set (set the HA_TOKEN or API_KEY environment variable)",
        }

    endpoint = f"{HA_URL}/api/services/script/turn_on"
    
    headers = {
        "Authorization": f"Bearer {HA_TOKEN}",
        "Content-Type": "application/json",
    }
    
    # Structure the payload exactly as Home Assistant requires
    payload = {
        "entity_id": f"script.{script_name}"
    }
    if variables:
        payload["variables"] = variables

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(endpoint, headers=headers, json=payload, timeout=10.0)
            response.raise_for_status()
            
            return {
                "success": True,
                "data": response.json()
            }
            
        except httpx.HTTPStatusError as exc:
            # Captures HA-specific errors (e.g., 401 Unauthorized, 404 Not Found)
            return {
                "success": False,
                "error": f"Home Assistant returned status {exc.response.status_code}: {exc.response.text}"
            }
        except httpx.RequestError as exc:
            # Captures network/connection issues
            return {
                "success": False,
                "error": f"Failed to connect to Home Assistant: {str(exc)}"
            }


if __name__ == "__main__":

    script_name = "presonus_fade_channel"

    variables = {
        "channel": 1,
        "percent": 50,
        "rate": 10
    }

    result = asyncio.run(call_ha_script(script_name, variables))
    print(result)