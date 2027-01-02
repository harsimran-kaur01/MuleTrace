"""Training and scoring of the payment model."""
import random
from functools import lru_cache

import numpy as np
from xgboost import XGBClassifier

from ..simulation import scams, world as sim
from .world import World


def base_tactics():
    rng = random.Random(3)
    return [scams.CARELESS] + [scams.random_tactic(rng) for _ in range(39)]


@lru_cache(maxsize=1)
def train_world():
    return World(sim.build_honest())


@lru_cache(maxsize=8)  # small, to fit a 512 MB host
def examples(items, seed):
    """Training rows for one tactic (items = sorted tactic pairs, so it can be cached)."""
    _, rows, x, _ = train_world().attack(dict(items), seed)
    return x, rows["is_fraud"].to_numpy()


def training_data():
    w = train_world()
    keep = np.random.default_rng(0).choice(len(w.x), min(30000, len(w.x)), replace=False)
    sets = [(w.x[keep], np.zeros(len(keep), dtype=int))]
    sets += [examples(tuple(sorted(t.items())), 1000 + i) for i, t in enumerate(base_tactics())]
    return np.vstack([x for x, _ in sets]), np.concatenate([y for _, y in sets])


def thin(x, y, keep_every=4):
    """All fraud rows and every 4th honest row, weighted to stand for the rest. Saves memory."""
    keep = np.flatnonzero(y == 1)
    keep = np.concatenate([keep, np.flatnonzero(y == 0)[::keep_every]])
    return x[keep], y[keep], np.where(y[keep] == 1, 1.0, keep_every).astype("float32")


def fit(base, tactics=(), labelled=None, label_weight=5.0):
    """base = (x, y) or (x, y, weights). `tactics` were seen in stress tests, `labelled` = analyst decisions (x, y)."""
    xs, ys = [base[0]], [base[1]]
    for i, t in enumerate(tactics):
        for k in range(2):
            x, y = examples(tuple(sorted(t.items())), 2000 + 2 * i + k)
            xs.append(x)
            ys.append(y)
    weights = [base[2] if len(base) > 2 else np.ones(len(base[1]))] + [np.ones(len(y)) for y in ys[1:]]
    if labelled is not None:
        xs.append(labelled[0])
        ys.append(labelled[1])
        weights.append(np.full(len(labelled[1]), label_weight))
    model = XGBClassifier(n_estimators=150, max_depth=5, learning_rate=0.1, n_jobs=2, random_state=0)
    model.fit(np.vstack(xs), np.concatenate(ys), sample_weight=np.concatenate(weights))
    return model


def predict(model, x):
    return model.predict_proba(x)[:, 1] if len(x) else np.zeros(0)


def load_model(path):
    model = XGBClassifier()
    model.load_model(path)
    return model
