from fastapi import APIRouter
from backend.app.api.v1 import health, documents, chat

api_router = APIRouter()
api_router.include_router(health.router, tags=["Health"])
api_router.include_router(documents.router, tags=["Documents"])
api_router.include_router(chat.router, tags=["Chat"])
