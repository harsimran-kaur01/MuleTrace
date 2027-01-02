"""An honest world with cached features, so an attack only recomputes the accounts it touches."""
from weakref import WeakKeyDictionary

import numpy as np
import pandas as pd

from ..simulation import scams
from .features import MIN_INFLOW, payment_features


class World:
    def __init__(self, honest):
        self.honest = honest.reset_index(drop=True)
        pos, self.x = payment_features(self.honest)
        self.senders = self.honest["sender"].iloc[pos].reset_index(drop=True)
        self.cache = WeakKeyDictionary()

    def honest_scores(self, model):
        if model not in self.cache:
            self.cache[model] = model.predict_proba(self.x)[:, 1]
        return self.cache[model]

    def attack(self, tactic, seed, n_scams=100):
        """Fraud rows, the scored payments of touched accounts, and the unaffected honest rows."""
        fraud = scams.make_scams(tactic, n_scams, seed)
        touched = set(fraud["sender"]) | set(fraud["receiver"])
        # honest payers of a touched account see different payee features, so recompute them too
        touched |= set(self.honest.loc[self.honest["receiver"].isin(touched), "sender"])
        near = self.honest[self.honest["sender"].isin(touched) | self.honest["receiver"].isin(touched)
                           | (self.honest["amount"] >= MIN_INFLOW)]
        mixed = pd.concat([near.assign(scam=-1), fraud], ignore_index=True)
        mixed = mixed.sort_values("minute", kind="stable").reset_index(drop=True)
        pos, x = payment_features(mixed)
        rows = mixed.iloc[pos]
        keep = rows["sender"].isin(touched).to_numpy()
        return fraud, rows[keep].reset_index(drop=True), x[keep], ~self.senders.isin(touched).to_numpy()
