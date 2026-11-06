from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from ..core.enums import AREAS, PRIORITIES, STATUSES, TYPES


class TicketBase(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    body_md: str = Field(default="", max_length=100_000)
    area: str
    status: str = "TODO"
    priority: str = "MEDIUM"
    type: str = "TASK"
    assignees: list[int] = Field(default_factory=list)
    labels: list[str] = Field(default_factory=list)
    due_date: Optional[date] = None

    @field_validator("area")
    @classmethod
    def _area(cls, v: str) -> str:
        if v not in AREAS:
            raise ValueError(f"area must be one of {AREAS}")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: str) -> str:
        if v not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        return v

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in TYPES:
            raise ValueError(f"type must be one of {TYPES}")
        return v

    @field_validator("labels")
    @classmethod
    def _labels(cls, v: list[str]) -> list[str]:
        cleaned = [str(s).strip() for s in v if str(s).strip()]
        seen: set[str] = set()
        out: list[str] = []
        for s in cleaned:
            if s not in seen:
                out.append(s)
                seen.add(s)
        return out

    @field_validator("assignees")
    @classmethod
    def _assignees(cls, v: list[int]) -> list[int]:
        # Dedupe, preserve order.
        seen: set[int] = set()
        out: list[int] = []
        for i in v:
            if i not in seen:
                out.append(i)
                seen.add(i)
        return out


class TicketCreate(TicketBase):
    pass


class TicketPatch(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=500)
    body_md: Optional[str] = Field(default=None, max_length=100_000)
    area: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    type: Optional[str] = None
    assignees: Optional[list[int]] = None
    labels: Optional[list[str]] = None
    due_date: Optional[date] = None

    @field_validator("area")
    @classmethod
    def _area(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in AREAS:
            raise ValueError(f"area must be one of {AREAS}")
        return v

    @field_validator("status")
    @classmethod
    def _status(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in STATUSES:
            raise ValueError(f"status must be one of {STATUSES}")
        return v

    @field_validator("priority")
    @classmethod
    def _priority(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}")
        return v

    @field_validator("type")
    @classmethod
    def _type(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in TYPES:
            raise ValueError(f"type must be one of {TYPES}")
        return v


class BulkPatchItem(TicketPatch):
    id: int


class BulkPatchRequest(BaseModel):
    items: list[BulkPatchItem] = Field(min_length=1, max_length=500)


class UserLite(BaseModel):
    id: int
    username: str
    name: str

    model_config = {"from_attributes": True}


class TicketResponse(BaseModel):
    id: int
    title: str
    body_md: str
    area: str
    status: str
    priority: str
    type: str
    assignees: list[int]     # user IDs
    reporter_id: int
    labels: list[str]
    due_date: Optional[date]
    created_at: datetime
    updated_at: datetime
    closed_at: Optional[datetime]


class TicketListResponse(BaseModel):
    items: list[TicketResponse]
    total: int
    limit: int
    offset: int
