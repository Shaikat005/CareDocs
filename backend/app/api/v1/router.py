"""Version 1 HTTP routes."""

from fastapi import APIRouter

from app.api.v1 import auth, documents, health, invoices, reconciliation, search, system

router = APIRouter()
router.include_router(health.router)
router.include_router(system.router)
router.include_router(auth.router)
router.include_router(documents.router)
router.include_router(invoices.router)
router.include_router(reconciliation.router)
router.include_router(search.router)
