from fastapi import APIRouter, Depends, Query

from app.api.dependencies import require_action
from app.api.snapshot import snapshot
from app.services import desk as service

router = APIRouter(prefix="/api/v1/desk", tags=["desk"])


@router.get("/opening")
@snapshot
def opening():
    return service.opening()


@router.get("/heat")
@snapshot
def heat(w: int = Query(5)):
    return service.heat(w)


@router.get("/screen")
@snapshot
def screen():
    return service.screen()


@router.get("/chart")
@snapshot
def chart(code: str = Query(pattern="^[0-9]{6}$")):
    return service.chart(code)


@router.get("/quality")
def quality():
    return service.quality()


@router.post("/order", dependencies=[Depends(require_action)])
def order(
    code: str = Query(pattern="^[0-9]{6}$"),
    side: str = Query(pattern="^(buy|sell)$"),
    qty: int = Query(ge=100, le=100000, multiple_of=100),
):
    return service.order(code, side, qty)


@router.post("/cancel", dependencies=[Depends(require_action)])
def cancel(id: int):
    return service.cancel(id)


@router.get("/portfolio")
def portfolio():
    return service.portfolio()
