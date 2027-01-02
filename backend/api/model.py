import json

from fastapi import APIRouter, Depends, HTTPException

from ..security import guard
from ..services import ROOT, services

router = APIRouter(prefix="/api/model", tags=["learning"])


@router.get("/report")
def report():
    """Model comparison written by scripts/evaluate.py."""
    file = ROOT / "backend" / "detection" / "report.json"
    return json.loads(file.read_text()) if file.exists() else {"models": {}}


@router.get("/tradeoff")
def tradeoff(_=Depends(guard.user)):
    with services.lock:
        return services.feed.tradeoff()


@router.get("")
def status(user=Depends(guard.user)):
    with services.lock:
        name = user["name"]
        decided = services.store.latest(name)
        correct = sum((a == "freeze") == services.feed.is_mule(c) for c, a in decided.items())
        return {"decisions": len(decided), "correct": correct, "history": services.store.history(name, limit=20)}


@router.post("/train")
def train(user=Depends(guard.user)):
    with services.lock:
        if len(services.store.latest(user["name"])) < 5:
            raise HTTPException(409, "Decide at least 5 cases first")
    with services.heavy:
        return services.train_candidate(user["name"])


@router.post("/promote")
def promote(user=Depends(guard.admin)):
    with services.lock:
        candidate = services.candidates.get(user["name"])
        if candidate is None:
            raise HTTPException(409, "Train a candidate first")
        if not candidate["gate"]["passed"]:
            raise HTTPException(409, candidate["gate"]["why"])
        services.promote(user["name"])
        return {"ok": True}


@router.post("/reset")
def reset(user=Depends(guard.user)):
    """Clears your own decisions. An admin also restores the original model."""
    with services.lock:
        services.store.reset(user["name"])
        services.candidates.pop(user["name"], None)
        if user["role"] == "admin":
            services.restore()
        return {"ok": True}
