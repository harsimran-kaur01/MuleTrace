import random
import zlib
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..detection.defence import defend, round_of_war
from ..security import guard
from ..services import services

router = APIRouter(
    prefix="/api/stress", tags=["stress test"], dependencies=[Depends(guard.user)]
)


class Tactic(BaseModel):
    amount: Literal["small", "medium", "large"]
    shape: Literal["chain", "split"]
    pieces: Literal[1, 2, 3, 5, 10, 20]
    wait_minutes: Literal[2, 30, 120, 720, 2880, 7200]
    hops: Literal[1, 2, 3, 4, 6]
    mule_type: Literal["new", "old"]
    camouflage: Literal[0, 3, 10]


class Attack(BaseModel):
    tactic: Tactic
    threshold: float = Field(0.9, ge=0.05, le=0.99)


class Round(Attack):
    learned: list[Tactic] = Field(default_factory=list, max_length=6)
    number: int = Field(1, ge=1, le=20)


@router.post("/attack")
def attack(body: Attack):
    tactic = body.tactic.model_dump()
    seed = 5000 + zlib.crc32(str(sorted(tactic.items())).encode()) % 100000
    with services.heavy:
        stats, _ = defend(
            services.model, services.test_world, tactic, body.threshold, seed
        )
    return stats


@router.post("/round")
def war_round(body: Round):
    """The fraudster picks its best variation, then a copy of the defence learns it."""
    learned = [t.model_dump() for t in body.learned]
    with services.heavy:
        model = services.model_for(learned)
        rng = random.Random(zlib.crc32(f"{body.number}{body.tactic}".encode()))
        seed = 900 + body.number
        tactic, before = round_of_war(
            model,
            services.test_world,
            body.tactic.model_dump(),
            seed,
            rng,
            body.threshold,
        )
        better = services.model_for((learned + [tactic])[-6:])
        after, _ = defend(better, services.test_world, tactic, body.threshold, seed)
    return {"tactic": tactic, "before": before, "after": after}
