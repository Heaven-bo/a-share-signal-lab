from fastapi import APIRouter, Depends, Query

from app.api.contracts import Accepted, Bar
from app.api.dependencies import require_action
from app.api.snapshot import snapshot
from app.services import research_actions as service
from app.storage.history import status

router = APIRouter(prefix="/api/v1/research", tags=["research_actions"])


@router.get("")
@snapshot
def dashboard(w: int = 1, code: str = Query("", pattern="^([0-9]{6})?$")):
    return service.dashboard(w, code)


@router.post("/favorite", response_model=Accepted, dependencies=[Depends(require_action)])
def favorite(code: str = Query(pattern="^[0-9]{6}$"), add: bool = True):
    return service.favorite(code, add)


@router.get("/history")
def history_status():
    return status()


@router.post("/history", response_model=Accepted, dependencies=[Depends(require_action)])
def history(years: int = 3, action: str = "start"):
    return service.history(years, action)


@router.get("/bars", response_model=list[Bar])
def bars(code: str = Query(pattern="^[0-9]{6}$")):
    return service.bars(code)


@router.get("/minutes")
@snapshot
def minutes(day: str = Query(pattern="^\\d{4}-\\d{2}-\\d{2}$"), code: str = Query(pattern="^[0-9]{6}$")):
    return service.minutes(day, code)
