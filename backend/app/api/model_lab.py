from fastapi import APIRouter, Depends, Query

from app.api.contracts import ModelStarted
from app.api.dependencies import require_action
from app.services import model_lab as service

router = APIRouter(prefix="/api/v1/lab", tags=["model_lab"])


@router.post("/run", response_model=ModelStarted, dependencies=[Depends(require_action)])
def trigger():
    return service.trigger()


@router.get("")
def dashboard(
    task: str = Query("early", pattern="^(early|trend|risk|odd)$"),
    run: int = Query(0, ge=0),
    code: str = Query("", pattern="^([0-9]{6})?$"),
):
    return service.dashboard(task, run, code)


@router.get("/verified")
def verified():
    return service.verified()
