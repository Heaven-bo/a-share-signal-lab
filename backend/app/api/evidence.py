from fastapi import APIRouter, Query

from app.api.snapshot import snapshot
from app.services import evidence as service

router = APIRouter(prefix="/api/v1", tags=["evidence"])


@router.get("/brief")
@snapshot
def get_brief():
    return service.get_brief()


@router.get("/study")
@snapshot
def get_study(
    w: int = 5,
    code: str = Query("", pattern="^([0-9]{6})?$"),
    kind: str = Query("early", pattern="^(up|down|early|low|high)$"),
    phase: str = Query("", pattern="^(偏强|分化|偏弱|未知)?$"),
):
    return service.get_study(w, code, kind, phase)


@router.get("/profile")
@snapshot
def profile(code: str = Query(pattern="^[0-9]{6}$"), w: int = 5):
    return service.profile(code, w)
