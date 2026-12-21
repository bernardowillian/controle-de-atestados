from fastapi import APIRouter, Depends, Query

from app.backend import audit
from app.backend.auth_service import Authenticated
from app.backend.config import Settings
from app.backend.dependencies import get_settings, ready_user

router = APIRouter(prefix="/auditoria", tags=["auditoria"])


@router.get("")
def list_audit(
    limit: int = Query(default=200, ge=1, le=500),
    settings: Settings = Depends(get_settings),
    session: Authenticated = Depends(ready_user),
) -> dict:
    return {"eventos": audit.list_events(settings, limit=limit, session=session)}
