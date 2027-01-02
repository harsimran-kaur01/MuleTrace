"""Features for each payment, built one payment at a time, so nothing comes from the future.

A payment is only scored when the sender recently received a large sum and is now
paying someone it had not paid before that. Everything else is allowed through.
"""
from collections import deque

import numpy as np

WINDOW = 8 * 1440  # how long the defence remembers money coming in
MIN_INFLOW = 2000
FEATURES = ["amount", "inflow", "inflow_72h", "mins_since_inflow", "mins_since_any_inflow",
            "forwarded", "payments_since", "payees_since", "spike", "age_minutes",
            "n_out_before", "n_in_before", "amount_vs_usual",
            # about where the money came from and where it is going
            "funders", "payee_age", "payee_funders", "payee_credits", "round_amount", "hour",
            "balance_left", "gap_since_last_out"]


class Account:
    __slots__ = ("first_seen", "n_in", "n_out", "sum_in", "sum_out", "paid", "inflows", "since", "credits", "last_out")

    def __init__(self, minute):
        self.first_seen = minute
        self.n_in = self.n_out = 0
        self.sum_in = self.sum_out = 0.0
        self.paid = {}           # payee -> first time paid
        self.inflows = deque()   # (minute, amount, usual inflow before it)
        self.since = deque()     # (minute, amount, payee) recent payments
        self.credits = deque()   # (minute, sender) large credits only
        self.last_out = None


def payment_features(data):
    """data must be sorted by minute. Returns (row positions, feature matrix) of scored payments."""
    accounts = {}
    positions, rows = [], []
    for i, (minute, sender, receiver, amount) in enumerate(zip(
            data["minute"].tolist(), data["sender"].tolist(), data["receiver"].tolist(), data["amount"].tolist())):
        s = accounts.get(sender) or accounts.setdefault(sender, Account(minute))
        while s.inflows and s.inflows[0][0] < minute - WINDOW:
            s.inflows.popleft()
        while s.since and s.since[0][0] < minute - WINDOW:
            s.since.popleft()
        while s.credits and s.credits[0][0] < minute - WINDOW:
            s.credits.popleft()

        if s.inflows:
            got_at, big, usual = max(s.inflows, key=lambda x: x[1])
            first_paid = s.paid.get(receiver, minute)
            if big >= MIN_INFLOW and first_paid >= got_at:
                new = [(a, p) for m, a, p in s.since if m >= got_at and s.paid[p] >= got_at]
                sent = amount + sum(a for a, _ in new)
                positions.append(i)
                p = accounts.get(receiver)
                credits = [x for x in p.credits if x[0] >= minute - WINDOW] if p else []
                recent_in = sum(a for m, a, _ in s.inflows if m >= got_at)
                rows.append((amount, big, sum(x[1] for x in s.inflows), minute - got_at,
                             minute - s.inflows[-1][0], sent / big, len(new) + 1,
                             len({p for _, p in new} | {receiver}), big / (usual + 1),
                             minute - s.first_seen, s.n_out, s.n_in,
                             amount / (s.sum_out / s.n_out + 1) if s.n_out else -1,
                             len({who for _, who in s.credits}),
                             minute - credits[0][0] if credits else -1,
                             len({who for _, who in credits}), len(credits),
                             float(amount % 100 == 0), minute % 1440 // 60,
                             max(0.0, recent_in - sent) / big,
                             minute - s.last_out if s.last_out is not None else -1))

        s.paid.setdefault(receiver, minute)
        s.since.append((minute, amount, receiver))
        s.n_out += 1
        s.last_out = minute
        s.sum_out += amount

        r = accounts.get(receiver) or accounts.setdefault(receiver, Account(minute))
        r.inflows.append((minute, amount, r.sum_in / r.n_in if r.n_in else 0.0))
        r.n_in += 1
        r.sum_in += amount
        if amount >= MIN_INFLOW:  # payee features use large credits only, so they can be recomputed cheaply
            r.credits.append((minute, sender))
            while r.credits[0][0] < minute - WINDOW:
                r.credits.popleft()
    return np.array(positions, dtype=int), np.array(rows, dtype="float32").reshape(-1, len(FEATURES))
