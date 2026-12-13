from typing import Any

from pydantic import BaseModel, Field


class EventRequest(BaseModel):
    actor: str = Field(min_length=1, max_length=120)
    action: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=200)
    metadata: dict[str, Any] = Field(default_factory=dict)
