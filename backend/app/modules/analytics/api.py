from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import DB, Current
from app.core.schemas import Data, Filters
from app.modules.analytics.service import report

router = APIRouter(tags=["Reporting"])


@router.get("/analytics")
async def analytics(db: DB, actor: Current, f: Annotated[Filters, Query()]) -> Data:
    return await report(db, actor, f)
