from typing import Any

from fastapi import APIRouter
from sqlmodel import col, func, select

from app.api.deps import CurrentTeam, SessionDep
from app.models import (
    ProductUpdate,
    ProductUpdateCreate,
    ProductUpdatePublic,
    ProductUpdatesPublic,
)

router = APIRouter(prefix="/product-updates", tags=["product-updates"])


@router.post("/", response_model=ProductUpdatePublic, status_code=201)
def create_product_update(
    session: SessionDep, team: CurrentTeam, update_in: ProductUpdateCreate
) -> Any:
    """Record a product change, so later feedback can be compared against it."""
    update = ProductUpdate.model_validate(update_in, update={"team_id": team.id})
    session.add(update)
    session.commit()
    session.refresh(update)
    return update


@router.get("/", response_model=ProductUpdatesPublic)
def list_product_updates(session: SessionDep, team: CurrentTeam) -> Any:
    """This team's product changes, newest first."""
    cond = ProductUpdate.team_id == team.id
    count = session.exec(
        select(func.count()).select_from(ProductUpdate).where(cond)
    ).one()
    rows = session.exec(
        select(ProductUpdate)
        .where(cond)
        .order_by(col(ProductUpdate.released_at).desc())
    ).all()
    return ProductUpdatesPublic(
        data=[ProductUpdatePublic.model_validate(r) for r in rows], count=count
    )
