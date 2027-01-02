from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from ..security import guard
from ..services import services

router = APIRouter(prefix="/api", tags=["investigation"])
Account = Path(pattern=r"^[a-z]+-[0-9A-Za-z_]{1,20}$")


class Decision(BaseModel):
    action: Literal["freeze", "release"]
    note: str = Field("", max_length=300)


def _clean(note):
    return "".join(c for c in note if c.isprintable()).strip()


def _known(account):
    if account not in services.feed.alerts.index:
        raise HTTPException(404, "No alert for this account")


@router.get("/alerts")
def alerts(user=Depends(guard.user)):
    """Every alert with this user's status. Searching and sorting happen in the browser."""
    with services.lock:
        feed, decided = services.feed, services.store.latest(user["name"])
        items = [
            {**feed.summary(a), "status": decided.get(a, "open")}
            for a in feed.alerts.index
        ]
        return {"items": items}


@router.get("/cases/{account}")
def case(account: str = Account, user=Depends(guard.user)):
    with services.lock:
        _known(account)
        history = services.store.history(user["name"], account)
        status = history[0]["action"] if history else "open"
        body = {**services.feed.case(account), "status": status, "history": history}
        if history:  # the answer is only shown once a decision exists
            body["truth"] = "mule" if services.feed.is_mule(account) else "honest"
        return body


@router.post("/cases/{account}/decision")
def decide(decision: Decision, account: str = Account, user=Depends(guard.user)):
    note = _clean(decision.note)
    with services.lock:
        _known(account)
        services.store.decide(user["name"], account, decision.action, note)
        return {"ok": True}


@router.get("/cases/{account}/report", response_class=PlainTextResponse)
def report(account: str = Account, user=Depends(guard.user)):
    """A plain-text case file an investigator could hand on."""
    with services.lock:
        _known(account)
        body = services.feed.case(account)
        history = services.store.history(user["name"], account)

    def when(m):
        return f"Day {m // 1440 + 1} {m % 1440 // 60:02d}:{m % 60:02d}"

    lines = [
        f"SUSPICIOUS ACTIVITY REPORT  {account}",
        "All data is simulated.",
        "",
        f"Prepared by: {user['name']}",
        f"Risk score: {body['risk']:.0%}",
        f"Flagged: Rs {body['at_risk']:,} in {body['payments']} payment(s), ring {body['ring']}",
        "",
        "Why the model flagged it:",
    ]
    lines += [
        f"  - {r['text']} ({r['weight']:.0%} of what raised the score)"
        for r in body["reasons"]
    ]
    lines += ["", "Investigator decisions (newest first):"]
    lines += [f"  {d['at']}  {d['action']}  {d['note']}" for d in history] or [
        "  none yet"
    ]
    lines += ["", "Transactions (* = flagged):"]
    lines += [
        f"  {'*' if t['flagged'] else ' '} {when(t['minute'])}  {t['from']} -> {t['to']}  Rs {t['amount']:,}"
        for t in body["timeline"]
    ]
    return PlainTextResponse(
        "\n".join(lines) + "\n",
        headers={"Content-Disposition": f'attachment; filename="report-{account}.txt"'},
    )


@router.get("/rings/{number}")
def ring(number: int, user=Depends(guard.user)):
    with services.lock:
        body = services.feed.ring(number)
        if body is None:
            raise HTTPException(404, "No such ring")
        decided = services.store.latest(user["name"])
        for member in body["members"]:
            member["status"] = decided.get(member["id"], "open")
        return body


@router.post("/rings/{number}/decision")
def decide_ring(number: int, decision: Decision, user=Depends(guard.user)):
    """One decision for every account in the ring that is still open. Each gets its own log entry."""
    note = _clean(decision.note)
    with services.lock:
        body = services.feed.ring(number)
        if body is None:
            raise HTTPException(404, "No such ring")
        decided = services.store.latest(user["name"])
        waiting = [m["id"] for m in body["members"] if m["id"] not in decided]
        for account in waiting:
            services.store.decide(user["name"], account, decision.action, note)
        return {"decided": len(waiting)}
