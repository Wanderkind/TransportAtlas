import os
import json
from openai import OpenAI

client = OpenAI(
    api_key=os.environ.get("XAI_API_KEY"),
    base_url="https://api.x.ai/v1",
)

def fetch_transit_disruptions(agencies: list) -> dict:
    agency_list = ", ".join(agencies)
    system_prompt = """
    You are a real-time transit disruption monitor. 
    You must search X (Twitter) for the latest posts regarding train, ferry, or bus delays.
    You must return ONLY valid JSON matching this exact schema:
    {
      "disruptions": [
        {
          "agency": "string",
          "route": "string",
          "status": "string (e.g., 'suspended', 'delayed', 'cancelled')",
          "reason": "string (brief)",
          "timestamp": "ISO 8601 string"
        }
      ]
    }
    If there are no disruptions, return an empty list for "disruptions".
    """

    user_prompt = f"Check the live X stream for the latest service updates or delays from these agencies: {agency_list} over the last 4 hours."

    try:
        response = client.chat.completions.create(
            model="grok-4.7",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,
            response_format={"type": "json_object"}
        )
        return json.loads(response.choices[0].message.content)
    except json.JSONDecodeError as e:
        print(f"JSON Parsing Error: {e}")
        return {"disruptions": []}
    except Exception as e:
        print(f"API Error: {e}")
        return {"disruptions": []}
