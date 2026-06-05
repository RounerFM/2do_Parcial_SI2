from fastapi import APIRouter
from app.api.v1.tenants.tenants import router as tenants_router

router = APIRouter()
router.include_router(tenants_router)
