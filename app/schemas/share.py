"""
Pydantic schemas for document sharing.

ShareCreate accepts a username OR email (resolved server-side) rather
than requiring the frontend to look up a user_id first — keeps the
"share with someone" UX to a single input field.
"""
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.user import UserOut


class ShareCreate(BaseModel):
    username_or_email: str


class ShareOut(BaseModel):
    id: uuid.UUID
    user: UserOut  # who the doc is shared with

    # The DocumentShare model has both a `shared_by` UUID column (the FK)
    # and a `sharer` relationship (the loaded User object). We want this
    # field to serialize the full user, so it reads from `.sharer`, not
    # from the raw `.shared_by` UUID — hence the validation_alias below.
    shared_by: UserOut = Field(validation_alias="sharer")

    created_at: datetime

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
