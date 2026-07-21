"""Aggregates every v1 sub-router into one router mounted by `main.py`."""
from fastapi import APIRouter

from app.api.v1 import health, incidents, ingest, investigations, websockets

router = APIRouter()

router.include_router(health.router)
router.include_router(incidents.router)
router.include_router(investigations.router)
router.include_router(ingest.router)
router.include_router(websockets.router)
