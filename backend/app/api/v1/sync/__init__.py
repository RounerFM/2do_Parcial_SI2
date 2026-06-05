from fastapi import APIRouter
from app.api.v1.sync.sync import router as sync_router

router = APIRouter()
router.include_router(sync_router)
