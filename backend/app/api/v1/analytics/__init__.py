from fastapi import APIRouter
from app.api.v1.analytics.kpis import router as kpis_router

router = APIRouter()
router.include_router(kpis_router)
