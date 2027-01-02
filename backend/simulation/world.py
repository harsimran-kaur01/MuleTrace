"""A small UPI-style world: honest payments plus scam money moving through mules."""
import numpy as np
import pandas as pd

DAYS = 30
STUDENTS = [f"STU{i}" for i in range(1500)]
EMPLOYEES = [f"EMP{i}" for i in range(3000)]
SHOPS = [f"SHOP{i}" for i in range(500)]
SUPPLIERS = [f"SUP{i}" for i in range(20)]
COMPANIES = [f"COMP{i}" for i in range(30)]
PEOPLE = STUDENTS + EMPLOYEES
COLUMNS = ["minute", "sender", "receiver", "amount", "is_fraud"]


def build_honest(seed=42, newcomer_seed=7):
    rng = np.random.default_rng(seed)
    parent = {s: rng.choice(EMPLOYEES) for s in STUDENTS}
    favourites = {u: rng.choice(SHOPS, 8, replace=False) for u in PEOPLE}
    supplier_of = {s: rng.choice(SUPPLIERS) for s in SHOPS}
    rows, takings = [], {s: 0.0 for s in SHOPS}

    def pay(minute, sender, receiver, amount):
        rows.append((int(minute), str(sender), str(receiver), round(float(amount), 2), 0))

    for day in range(DAYS):
        start = day * 1440
        if day == 0:  # salaries and pocket money
            for e in EMPLOYEES:
                pay(start + rng.integers(540, 720), rng.choice(COMPANIES), e, rng.integers(25000, 90000))
            for s in STUDENTS:
                pay(start + rng.integers(720, 900), parent[s], s, rng.integers(3000, 10000))
        for u in PEOPLE:
            for _ in range(rng.poisson(1.5)):
                shop = rng.choice(favourites[u])
                amt = rng.lognormal(4.5 if u.startswith("STU") else 5.8, 0.9)
                pay(start + rng.integers(420, 1320), u, shop, amt)
                takings[shop] += amt
            if rng.random() < 0.1:
                pay(start + rng.integers(420, 1380), u, rng.choice(PEOPLE), rng.lognormal(6, 1))
        if day % 3 == 2:  # shops pay suppliers
            for s in SHOPS:
                if takings[s] > 0:
                    pay(start + rng.integers(1320, 1440), s, supplier_of[s], 0.8 * takings[s])
                    takings[s] = 0.0
    rows.sort(key=lambda r: r[0])

    for _ in range(3000):  # honest large transfers
        a, b, c = rng.choice(PEOPLE, 3, replace=False)
        t = int(rng.integers(1, DAYS - 1)) * 1440 + int(rng.integers(420, 1320))
        amt = int(rng.integers(20000, 90000))
        rows.append((t, str(a), str(b), float(amt), 0))
        if rng.random() < 0.5:
            rows.append((t + int(rng.integers(5, 600)), str(b), str(c), round(amt * 0.95, 2), 0))

    rng = np.random.default_rng(newcomer_seed)
    for i in range(600):  # honest brand-new accounts
        acc = f"NEWH{i}"
        t = int(rng.integers(0, DAYS - 2)) * 1440 + int(rng.integers(540, 1200))
        amt = float(rng.integers(3000, 90000))
        rows.append((t, str(rng.choice(EMPLOYEES)), acc, amt, 0))
        if rng.random() < 0.3:
            rows.append((t + int(rng.integers(5, 300)), acc, str(rng.choice(PEOPLE)), amt * 0.9, 0))
        for _ in range(rng.integers(2, 15)):
            rows.append((t + int(rng.integers(10, 5000)), acc, str(rng.choice(SHOPS)),
                         round(float(rng.lognormal(5.8, 0.9)), 2), 0))
    world = pd.DataFrame(rows, columns=COLUMNS)
    return world.sort_values("minute", kind="stable").reset_index(drop=True)


def make_scams(tactic, n_scams=150, seed=1):
    """Return (fraud payments, mule account names) for one fraudster tactic."""
    rng = np.random.default_rng(seed)
    rows, mules = [], set()
    n = tactic["chain_length"]
    last_start = DAYS - int(n * tactic["wait_minutes"] * 1.5 / 1440)

    for i in range(n_scams):
        picks = [str(x) for x in rng.choice(PEOPLE, n + 1, replace=False)]
        chain = picks[1:] if tactic["mule_type"] == "old" else [f"NEW{seed}_{i}_{k}" for k in range(n)]
        mules.update(chain)

        t = int(rng.integers(1, last_start)) * 1440 + int(rng.integers(540, 1200))
        money = float(rng.integers(20000, 90000))
        rows.append((t, picks[0], chain[0], money, 1, i))

        for mule, nxt in zip(chain, chain[1:] + [f"CASH{rng.integers(20)}"]):
            t += max(1, int(tactic["wait_minutes"] * rng.uniform(0.5, 1.5)))
            money *= 0.98
            times = t + rng.integers(0, 15, tactic["pieces"])
            shares = rng.dirichlet(np.ones(tactic["pieces"]) * 20)
            for when, share in zip(times, shares):
                rows.append((int(when), mule, nxt, round(money * share, 2), 1, i))
            t = int(times.max())
    return pd.DataFrame(rows, columns=COLUMNS + ["scam"]), mules


def combine(honest, fraud):
    return pd.concat([honest, fraud[COLUMNS]], ignore_index=True).sort_values("minute").reset_index(drop=True)
