from fastapi import APIRouter
from app.api.documents import router as documents_router

api_router = APIRouter()
api_router.include_router(documents_router, tags=["documents"])
