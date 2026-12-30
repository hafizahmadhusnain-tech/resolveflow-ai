from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

Kind = Literal["support", "invoice"]
Choice = Literal["approve", "reject"]
Status = Literal["pending", "approved", "rejected", "blocked", "completed"]
ACTIONS = {"support": "mock_reply", "invoice": "mock_payable"}


class Start(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Kind
    source_id: int = Field(strict=True, gt=0, le=2147483647)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Choice
    fingerprint: str = Field(pattern="^[a-f0-9]{64}$")


class Summary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    kind: Kind
    source_id: int
    status: Status
    reason: str | None
    fingerprint: str
    decision: Choice | None
    decided_at: datetime | None
    created: datetime
    action: Literal["mock_reply", "mock_payable"]


class Source(BaseModel):
    payload: dict
    fingerprint: str
    reason: str | None
