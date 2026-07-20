"""
Document table. `content` is stored as JSONB holding Tiptap's native JSON
document format — this avoids writing a serializer between the editor and
the DB, and keeps the door open for a version-history stretch goal later
(diffing JSON snapshots is easier than diffing HTML strings).
"""
import uuid
from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import relationship

from app.database import Base


class Document(Base):
    __tablename__ = "documents"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False, default="Untitled Document")
    content = Column(JSONB, nullable=False, default=dict)
    owner_id = Column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    owner = relationship("User", back_populates="documents")
    shares = relationship(
        "DocumentShare", back_populates="document", cascade="all, delete-orphan"
    )
