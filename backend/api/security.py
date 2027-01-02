from fastapi import APIRouter, Depends

from ..security import guard
from ..services import services

router = APIRouter(prefix="/api/security", tags=["security"])


@router.get("/audit")
def audit(_=Depends(guard.user)):
    """Re-check every signature in the decision log."""
    return services.store.verify()
