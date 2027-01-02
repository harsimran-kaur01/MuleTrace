"""The fraudster: turns a tactic into scam payments."""
import random

import numpy as np
import pandas as pd

from .world import COLUMNS, DAYS, PEOPLE

AMOUNTS = {"small": (5_000, 15_000), "medium": (20_000, 90_000), "large": (90_000, 300_000)}
CHOICES = {
    "amount": ["small", "medium", "large"],
    "shape": ["chain", "split"],
    "pieces": [1, 2, 3, 5, 10, 20],
    "wait_minutes": [2, 30, 120, 720, 2880, 7200],
    "hops": [1, 2, 3, 4, 6],
    "mule_type": ["new", "old"],
    "camouflage": [0, 3, 10],
}
CARELESS = {"amount": "medium", "shape": "chain", "pieces": 1, "wait_minutes": 2,
            "hops": 3, "mule_type": "new", "camouflage": 0}


def random_tactic(rng):
    return {k: rng.choice(v) for k, v in CHOICES.items()}


def mutate(tactic, rng):
    new = dict(tactic)
    for key in rng.sample(list(CHOICES), rng.choice([1, 2])):
        new[key] = rng.choice([v for v in CHOICES[key] if v != new[key]])
    return new


def effort(t):
    """Made-up cost of being clever, as a fraction of the stolen money."""
    i = lambda k: CHOICES[k].index(t[k])
    return (0.012 * i("pieces") + 0.05 * i("wait_minutes") + 0.03 * i("hops")
            + (0.12 if t["mule_type"] == "old" else 0) + 0.04 * i("camouflage")
            + (0.08 if t["shape"] == "split" else 0))


def make_scams(t, n_scams=100, seed=1):
    """Payments for n_scams victims. Columns: COLUMNS plus the scam number."""
    rng = np.random.default_rng(seed)
    rows = []
    low, high = AMOUNTS[t["amount"]]
    width = 3 if t["shape"] == "split" else 1
    need = 1 + t["hops"] * width
    # latest day a scam can start and still finish inside the 30 days
    last_start = max(6, DAYS - 2 - int(t["hops"] * t["wait_minutes"] * 1.5 / 1440))

    for i in range(n_scams):
        victim = str(rng.choice(PEOPLE))
        if t["mule_type"] == "old":
            pool = [str(x) for x in rng.choice(PEOPLE, need + 1, replace=False) if x != victim][:need - 1]
        else:
            pool = [f"NEW{seed}_{i}_{k}" for k in range(need - 1)]
        entry = pool[0]
        layers = [[entry]]
        rest = pool[1:]
        for _ in range(t["hops"] - 1):
            layers.append(rest[:width])
            rest = rest[width:]
        start = int(rng.integers(5, last_start)) * 1440 + int(rng.integers(540, 1200))
        money = float(rng.integers(low, high))

        for mule in pool[:len({m for layer in layers for m in layer})]:
            for _ in range(t["camouflage"]):  # normal-looking shopping beforehand
                when = start - int(rng.integers(60, 4 * 1440))
                rows.append((when, mule, f"BILLER{rng.integers(50)}", round(float(rng.lognormal(5.5, 0.8)), 2), 0, i))

        rows.append((start, victim, entry, money, 1, i))
        held = {entry: (start, money)}
        for level in range(t["hops"]):
            nxt = layers[level + 1] if level + 1 < t["hops"] else [f"CASH{rng.integers(20)}"]
            arrived = {}
            for mule, (got_at, amount) in held.items():
                wait = max(1, int(t["wait_minutes"] * rng.uniform(0.5, 1.5)))
                amount *= 0.98  # the mule keeps a cut
                # every payment goes to someone in the next layer
                count = max(t["pieces"], len(nxt))
                shares = rng.dirichlet(np.ones(count) * 20)
                for p, share in enumerate(shares):
                    when = got_at + wait + int(rng.integers(0, 15))
                    to = nxt[p % len(nxt)]
                    value = round(amount * share, 2)
                    rows.append((when, mule, to, value, 1, i))
                    last, total = arrived.get(to, (0, 0.0))
                    arrived[to] = (max(last, when), total + value)
            held = arrived
    return pd.DataFrame(rows, columns=COLUMNS + ["scam"])
