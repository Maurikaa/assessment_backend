"""
/documents routes — the core CRUD surface for the app.

Rich text storage format: `content` is stored as Postgres JSONB holding
Tiptap's native ProseMirror JSON document shape, e.g.:

    {
      "type": "doc",
      "content": [
        {"type": "heading", "attrs": {"level": 1}, "content": [...]},
        {"type": "paragraph", "content": [{"type": "text", "text": "..."}]},
        {"type": "bulletList", "content": [...]}
      ]
    }

This is deliberate over storing raw HTML or Markdown as a string:
  - Tiptap emits and consumes this shape natively via
    editor.getJSON() / editor.commands.setContent() — zero serialization
    code between frontend and API.
  - JSONB is indexable and queryable in Postgres if that's ever needed
    (e.g. searching document content), unlike an opaque HTML blob.
  - It's structurally diffable, which matters if the "document version
    history" stretch goal gets picked up later — diffing a JSON tree is
    far more tractable than diffing rendered HTML strings.
  - It can't carry executable markup the way stored raw HTML could if
    ever rendered with dangerouslySetInnerHTML — the frontend renders it
    through Tiptap's schema, not innerHTML injection.

New documents default to an empty ProseMirror doc so the editor always
has something well-formed to open, even before the user types anything.
"""
import logging
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, get_document_and_access
from app.models.document import Document
from app.models.share import DocumentShare
from app.models.user import User
from app.schemas.document import (
    DocumentCreate,
    DocumentListItem,
    DocumentListResponse,
    DocumentOut,
    DocumentUpdate,
)
from app.schemas.share import ShareCreate, ShareOut
from app.services.document_import import (
    SUPPORTED_EXTENSIONS,
    file_to_document_content,
    title_from_filename,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["documents"])

EMPTY_DOC = {"type": "doc", "content": [{"type": "paragraph"}]}

# Generous enough for notes/markdown files while ruling out someone
# accidentally (or deliberately) pointing this at a huge binary.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024


@router.post("", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def create_document(
    payload: DocumentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    document = Document(
        title=payload.title or "Untitled Document",
        content=EMPTY_DOC,
        owner_id=current_user.id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    logger.info("User %s created document %s", current_user.username, document.id)
    return DocumentOut.model_validate(document)


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    filename = file.filename or ""
    extension = f".{filename.rsplit('.', 1)[-1].lower()}" if "." in filename else ""

    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported file type '{extension or 'unknown'}'. "
                "Only .txt and .md files are supported."
            ),
        )

    raw_bytes = await file.read()
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File is too large. Please upload a file under 2MB.",
        )

    try:
        raw_text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Couldn't read this file as text. Please upload a plain .txt or .md file.",
        )

    document = Document(
        title=title_from_filename(filename),
        content=file_to_document_content(filename, raw_text),
        owner_id=current_user.id,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    logger.info(
        "User %s created document %s by uploading %s", current_user.username, document.id, filename
    )
    return DocumentOut.model_validate(document)


@router.get("", response_model=DocumentListResponse)
def list_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owned = (
        db.query(Document)
        .filter(Document.owner_id == current_user.id)
        .order_by(Document.updated_at.desc())
        .all()
    )

    shared_docs = (
        db.query(Document)
        .join(DocumentShare, DocumentShare.document_id == Document.id)
        .filter(DocumentShare.user_id == current_user.id)
        .order_by(Document.updated_at.desc())
        .all()
    )

    return DocumentListResponse(
        owned=[DocumentListItem.model_validate(d) for d in owned],
        shared=[DocumentListItem.model_validate(d) for d in shared_docs],
    )


@router.get("/{document_id}", response_model=DocumentOut)
def open_document(
    access: tuple[Document, bool] = Depends(get_document_and_access),
):
    document, _is_owner = access
    return DocumentOut.model_validate(document)


@router.patch("/{document_id}", response_model=DocumentOut)
def update_document(
    payload: DocumentUpdate,
    access: tuple[Document, bool] = Depends(get_document_and_access),
    db: Session = Depends(get_db),
):
    document, _is_owner = access
    # Note: both owner and shared users can rename/edit in this scope —
    # sharing is all-or-nothing access, not view-only vs edit roles.
    # See ARCHITECTURE.md for why granular roles were cut.

    if payload.title is not None:
        stripped = payload.title.strip()
        if not stripped:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Title cannot be empty",
            )
        document.title = stripped

    if payload.content is not None:
        document.content = payload.content

    db.commit()
    db.refresh(document)
    return DocumentOut.model_validate(document)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    current_user: User = Depends(get_current_user),
    access: tuple[Document, bool] = Depends(get_document_and_access),
    db: Session = Depends(get_db),
):
    document, is_owner = access

    if not is_owner:
        # By this point get_document_and_access has already confirmed the
        # user has *some* access (owner or shared) — so a 403 here only
        # ever tells a shared user "you can't delete this," never leaks
        # existence to someone with no access at all (they got 404/403
        # from the dependency above already).
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner can delete it",
        )

    db.delete(document)
    db.commit()
    logger.info("User %s deleted document %s", current_user.username, document.id)
    return None


@router.post("/{document_id}/share", response_model=ShareOut, status_code=status.HTTP_201_CREATED)
def share_document(
    payload: ShareCreate,
    current_user: User = Depends(get_current_user),
    access: tuple[Document, bool] = Depends(get_document_and_access),
    db: Session = Depends(get_db),
):
    document, is_owner = access

    # Sharing is an ownership action, not something a shared user can
    # delegate further — matches the delete_document restriction above.
    if not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner can share it",
        )

    identifier = payload.username_or_email.strip()
    target_user = (
        db.query(User)
        .filter((User.username == identifier) | (User.email == identifier))
        .first()
    )
    if target_user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No user found with that username or email",
        )

    if target_user.id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You already own this document",
        )

    existing = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.document_id == document.id,
            DocumentShare.user_id == target_user.id,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This document is already shared with that user",
        )

    share = DocumentShare(
        document_id=document.id,
        user_id=target_user.id,
        shared_by=current_user.id,
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    logger.info(
        "User %s shared document %s with %s", current_user.username, document.id, target_user.username
    )
    return ShareOut.model_validate(share)


@router.get("/{document_id}/shares", response_model=list[ShareOut])
def list_document_shares(
    access: tuple[Document, bool] = Depends(get_document_and_access),
    db: Session = Depends(get_db),
):
    # Owner or shared users can both see who has access — this is "who's
    # on this doc," not a sensitive admin view, so it doesn't need the
    # owner-only restriction that share/revoke below have.
    document, _is_owner = access
    shares = (
        db.query(DocumentShare)
        .filter(DocumentShare.document_id == document.id)
        .order_by(DocumentShare.created_at.asc())
        .all()
    )
    return [ShareOut.model_validate(share) for share in shares]


@router.delete("/{document_id}/share/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share(
    user_id: uuid.UUID,
    access: tuple[Document, bool] = Depends(get_document_and_access),
    db: Session = Depends(get_db),
):
    document, is_owner = access

    if not is_owner:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the document owner can revoke access",
        )

    share = (
        db.query(DocumentShare)
        .filter(
            DocumentShare.document_id == document.id,
            DocumentShare.user_id == user_id,
        )
        .first()
    )
    if share is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Share not found")

    db.delete(share)
    db.commit()
    return None
