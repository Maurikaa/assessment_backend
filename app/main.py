"""
Application entrypoint. Responsibilities kept intentionally narrow:
configure logging, create the FastAPI app, attach CORS, register
routers, and run startup tasks (create tables, seed users). Business
logic lives in routers/services, not here.
"""
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import init_db
from app.logging_config import configure_logging
from app.routers import auth, documents, health
from app.seed import seed_users

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title="Collaborative Docs API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(documents.router)


@app.on_event("startup")
def on_startup():
    logger.info("Starting up Collaborative Docs API (environment=%s)...", settings.environment)

    # Fail fast rather than silently running production with a secret
    # that's public in this repo's own .env.example.
    if settings.environment == "production" and settings.jwt_secret == "changeme-generate-a-real-secret":
        raise RuntimeError(
            "JWT_SECRET is still set to its placeholder value. "
            "Generate a real secret (e.g. `openssl rand -hex 32`) and set it "
            "as an environment variable before starting in production."
        )

    init_db()

    if settings.seed_demo_users:
        seed_users()
    else:
        logger.info("SEED_DEMO_USERS is false — skipping demo user seeding.")

    logger.info("Startup complete.")
