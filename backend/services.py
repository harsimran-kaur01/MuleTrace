"""Shared state: one model, one feed, one test world.

`lock` guards quick reads and writes that pages need. `heavy` lines up the slow jobs
(training, stress tests) so that they never make a page wait."""

import random
import threading
from functools import cached_property
from pathlib import Path

import numpy as np

from .detection import model as ml
from .detection.defence import defend
from .detection.world import World
from .investigation.feed import Feed
from .investigation.store import Store
from .security.accounts import Accounts
from .simulation import scams, world as sim

ROOT = Path(__file__).resolve().parent.parent
MODELS, DATA = ROOT / "models", ROOT / "data"


class Services:
    def __init__(self):
        self.lock = threading.RLock()
        self.heavy = threading.Lock()
        self.open(DATA)
        self.candidates = {}  # user -> {"model": ..., "gate": ...}
        self.cache = {}

    def open(self, folder):
        self.store = Store(folder / "muletrace-v2.db")
        self.accounts = Accounts(folder / "accounts.db")

    @cached_property
    def base(self):
        saved = np.load(MODELS / "train.npz")
        return saved["x"], saved["y"], saved["w"]

    @cached_property
    def model(self):
        active = DATA / "active-v2.json"
        return ml.load_model(active if active.exists() else MODELS / "base.json")

    @cached_property
    def feed(self):
        feed = Feed()
        feed.score(self.model)
        return feed

    @cached_property
    def test_world(self):
        """Never used for training: stress tests and model comparisons run here."""
        return World(sim.build_honest(seed=123, newcomer_seed=17))

    def model_for(self, tactics):
        """Detector that has also learned these stress-test tactics (cached between rounds)."""
        if not tactics:
            return self.model
        key = tuple(tuple(sorted(t.items())) for t in tactics)
        if key not in self.cache:
            if len(self.cache) >= 2:
                self.cache.pop(next(iter(self.cache)))
            self.cache[key] = ml.fit(self.base, tactics)
        return self.cache[key]

    def evaluate(self, model, threshold=0.9):
        rng = random.Random(77)
        results = [
            defend(
                model, self.test_world, scams.random_tactic(rng), threshold, 500 + i
            )[0]
            for i in range(12)
        ]
        return {
            "stopped_share": float(np.mean([r["stopped_share"] for r in results])),
            "honest_frozen": float(np.mean([r["honest_frozen"] for r in results])),
        }

    def train_candidate(self, user):
        with self.lock:
            x, y = self.feed.labelled(self.store.latest(user))
            live = self.model
        model = ml.fit(self.base, labelled=(x, y))
        current, candidate = self.evaluate(live), self.evaluate(model)
        outcome = gate(current, candidate)
        with self.lock:
            if live is self.model:  # an admin may have changed the live model meanwhile
                if len(self.candidates) >= 4:
                    self.candidates.pop(next(iter(self.candidates)))
                self.candidates[user] = {"model": model, "gate": outcome}
        return {
            "current": current,
            "candidate": candidate,
            "gate": outcome,
            "labelled_payments": len(y),
        }

    def use(self, model):
        self.__dict__["model"] = model
        self.cache.clear()
        self.candidates.clear()
        self.feed.score(model)

    def promote(self, user):
        model = self.candidates[user]["model"]
        DATA.mkdir(exist_ok=True)
        model.save_model(DATA / "active-v2.json")
        self.use(model)

    def restore(self):
        (DATA / "active-v2.json").unlink(missing_ok=True)
        self.use(ml.load_model(MODELS / "base.json"))


def gate(current, candidate):
    """Guards retraining against bad or malicious labels: a candidate that does clearly
    worse on unseen attacks cannot be promoted, even by an admin."""
    if candidate["stopped_share"] < current["stopped_share"] - 0.02:
        return {
            "passed": False,
            "why": "Blocked: it stops noticeably less stolen money than the live model.",
        }
    if candidate["honest_frozen"] > current["honest_frozen"] * 1.25 + 2:
        return {
            "passed": False,
            "why": "Blocked: it freezes noticeably more honest accounts than the live model.",
        }
    return {
        "passed": True,
        "why": "Passed: no worse than the live model on unseen attacks.",
    }


services = Services()


