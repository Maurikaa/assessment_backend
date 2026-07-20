"""
Reusable FastAPI dependencies. `get_current_user` is the auth gate every
protected route depends on — centralizing it here means there's exactly
one place that decides "is this request authenticated," instead of
duplicating token-parsing logic in every router.

`get_document_and_access` is the equivalent gate for document-level
authorization: does this user own the document, or does it have a
DocumentShare row for them? Every document route depends on this instead
of re-implementing the owner-or-shared check inline.
"""
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.document import Document
from app.models.share import DocumentShare
from app.models.user import User
from app.services.auth_service import decode_access_token

bearer_scheme = HTTPBearer()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    user_id = decode_access_token(credentials.credentials)
    if user_id is None:
        raise unauthorized

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise unauthorized

    return user


def get_document_and_access(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> tuple[Document, bool]:
    """
    Returns (document, is_owner) if current_user may access the document,
    otherwise raises 404 (doc doesn't exist) or 403 (exists, no access).

    404-before-403 is deliberate: it avoids confirming a document's
    existence to a user who has no access to it.
    """
    document = db.query(Document).filter(Document.id == document_id).first()
    if document is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    is_owner = document.owner_id == current_user.id
    has_share = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.document_id == document_id,
            DocumentShare.user_id == current_user.id,
        )
        .first()
        is not None
    )

    if not (is_owner or has_share):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    return document, is_owner
