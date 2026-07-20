"""
Unauthenticated health check — used by deployment platforms (Render,
Railway) to verify the container is up, and by reviewers to quickly
confirm the backend is reachable before testing the full app.
"""
from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check():
    return {"status": "ok"}
