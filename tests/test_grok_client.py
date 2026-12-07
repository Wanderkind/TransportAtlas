import pytest
import json
from unittest.mock import MagicMock
from pydantic import ValidationError

from ingestion.grok_client import fetch_transit_disruptions
from ingestion.schemas import DisruptionResponse, DisruptionItem

MOCK_VALID_JSON = """
{
  "disruptions": [
    {
      "agency": "VR",
      "route": "Helsinki-Joensuu",
      "status": "cancelled",
      "delay_minutes": null,
      "reason": "Tree on track",
      "timestamp": "2026-12-08T03:00:00Z"
    }
  ]
}
"""

MOCK_HALLUCINATED_JSON = """
{
  "disruptions": [
    {
      "agency": "Elron",
      "status": "halted",
      "delay_minutes": "about 45 mins",
      "reason": "Snow",
      "timestamp": "2026-12-08T03:00:00Z",
      "grok_confidence_score": 0.99
    }
  ]
}
"""

def test_fetch_returns_parsed_dict(mocker):
    mock_response = MagicMock()
    mock_response.choices[0].message.content = MOCK_VALID_JSON
    mock_create = mocker.patch("ingestion.grok_client.client.chat.completions.create")
    mock_create.return_value = mock_response

    result = fetch_transit_disruptions(["VR"])
    
    assert isinstance(result, dict)
    assert len(result["disruptions"]) == 1
    assert result["disruptions"][0]["agency"] == "VR"
    mock_create.assert_called_once()

def test_schema_validates_clean_data():
    raw_dict = json.loads(MOCK_VALID_JSON)
    validated = DisruptionResponse(**raw_dict)
    assert len(validated.disruptions) == 1
    assert validated.disruptions[0].status == "cancelled"

def test_schema_catches_hallucinated_fields():
    raw_dict = json.loads(MOCK_HALLUCINATED_JSON)
    with pytest.raises(ValidationError) as excinfo:
        DisruptionResponse(**raw_dict)
    assert "route" in str(excinfo.value)

def test_schema_normalizes_text_status():
    item = DisruptionItem(
        agency="Tallink",
        route="Tallinn-Helsinki",
        status="ferry is suspended due to wind",
        delay_minutes=None,
        timestamp="2026-12-08T03:00:00Z"
    )
    assert item.status == "cancelled"

def test_schema_cleans_string_delays():
    item = DisruptionItem(
        agency="VR",
        route="Joensuu-Helsinki",
        status="delayed",
        delay_minutes="about 45 mins",
        timestamp="2026-12-08T03:00:00Z"
    )
    assert item.delay_minutes == 45
