import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import analyses, health, modules, weight_profiles
from app.config import get_settings
from app.db import connect, disconnect
from app.profiles import reconcile_profiles, seed_default

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    os.makedirs(settings.upload_dir, exist_ok=True)
    await connect()
    await seed_default()
    await reconcile_profiles()
    yield
    await disconnect()


settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description=(
        "Probabilistic tamper analysis for Australian educational credentials. "
        "Outputs are advisory and support human review; they are not a "
        "determination of authenticity."
    ),
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(modules.router)
app.include_router(weight_profiles.router)
app.include_router(analyses.router)
