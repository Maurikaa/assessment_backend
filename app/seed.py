"""
Seeds a couple of demo users if they don't already exist. Runs on every
startup but is idempotent (checks for existing username first) so it's
safe to call repeatedly. Registration (POST /auth/register) exists too,
but seeding means reviewers can log in immediately without signing up
first — useful for testing the sharing flow between two known accounts.
"""
import logging

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.user import User
from app.services.auth_service import hash_password

logger = logging.getLogger(__name__)

SEED_USERS = [
    {"username": "alice", "email": "alice@example.com", "password": "password123"},
    {"username": "bob", "email": "bob@example.com", "password": "password123"},
]


def seed_users() -> None:
    db: Session = SessionLocal()
    try:
        for entry in SEED_USERS:
            exists = db.query(User).filter(User.username == entry["username"]).first()
            if exists:
                continue
            user = User(
                username=entry["username"],
                email=entry["email"],
                password_hash=hash_password(entry["password"]),
            )
            db.add(user)
            logger.info("Seeded user: %s", entry["username"])
        db.commit()
    finally:
        db.close()
