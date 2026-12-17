from fastapi import APIRouter

from app.api.routes import (
    feedback,
    insights,
    login,
    memory,
    product_updates,
    themes,
    users,
    utils,
)

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(feedback.router)
api_router.include_router(product_updates.router)
api_router.include_router(themes.router)
api_router.include_router(insights.router)
api_router.include_router(memory.router)

