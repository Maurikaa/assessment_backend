"""
Pydantic schemas for documents. Split into three shapes on purpose:

- DocumentCreate / DocumentUpdate: what the client is allowed to send.
  Neither includes owner_id — that comes from the authenticated user,
  never from the request body, so a client can't create a doc "as"
  someone else.
- DocumentListItem: lightweight shape for dashboard list views (no
  `content` payload — that JSONB blob can get large and the dashboard
  doesn't render it, just title/metadata).
- DocumentOut: full shape returned when opening a single document,
  includes `content` for the editor to load.
"""
import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict

from app.schemas.user import UserOut


class DocumentCreate(BaseModel):
    title: Optional[str] = "Untitled Document"


class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[dict[str, Any]] = None


class DocumentOut(BaseModel):
    id: uuid.UUID
    title: str
    content: dict[str, Any]
    owner: UserOut
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentListItem(BaseModel):
    id: uuid.UUID
    title: str
    owner: UserOut
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentListResponse(BaseModel):
    owned: list[DocumentListItem]
    shared: list[DocumentListItem]
