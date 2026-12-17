from fastapi import APIRouter

from app.api.routes import (
    feedback,
    insights,
    items,
    login,
    memory,
    private,
    product_updates,
    themes,
    users,
    utils,
)
from app.core.config import settings

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(items.router)
api_router.include_router(feedback.router)
api_router.include_router(product_updates.router)
api_router.include_router(themes.router)
api_router.include_router(insights.router)
api_router.include_router(memory.router)


if settings.FASTAPI_ENV == "development":
    api_router.include_router(private.router)
