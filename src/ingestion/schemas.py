from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field, field_validator, ConfigDict

class DisruptionItem(BaseModel):
    model_config = ConfigDict(extra='ignore')

    agency: str = Field(..., description="The transit operator, e.g., 'VR', 'Elron', 'Tallink'.")
    route: str = Field(..., description="The messy route string from the tweet, e.g., 'Helsinki-Tallinn'.")
    status: str = Field(..., description="The current status of the route.")
    delay_minutes: Optional[int] = Field(default=None, description="Extracted delay in minutes, if explicitly stated.")
    reason: str = Field(default="No reason provided", description="A brief explanation of the disruption.")
    timestamp: datetime = Field(..., description="ISO 8601 timestamp of when the update was posted.")

    @field_validator('status', mode='before')
    @classmethod
    def normalize_status(cls, value: str) -> str:
        if not value:
            return "unknown"
        normalized = value.strip().lower()
        cancellation_keywords = ['cancelled', 'suspended', 'closed', 'halted', 'no service']
        delay_keywords = ['delayed', 'late', 'postponed', 'slow']
        if any(keyword in normalized for keyword in cancellation_keywords):
            return "cancelled"
        elif any(keyword in normalized for keyword in delay_keywords):
            return "delayed"
        return normalized

    @field_validator('delay_minutes', mode='before')
    @classmethod
    def extract_numeric_delay(cls, value):
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            digits = ''.join(filter(str.isdigit, value))
            return int(digits) if digits else None
        return None

class DisruptionResponse(BaseModel):
    model_config = ConfigDict(extra='ignore')
    disruptions: List[DisruptionItem] = Field(default_factory=list, description="A list of active disruptions. Empty if no delays are found.")
