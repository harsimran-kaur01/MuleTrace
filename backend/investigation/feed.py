"""The month of payments under investigation: honest activity plus scams with unknown tactics."""

import random
import zlib

import numpy as np
import pandas as pd
import xgboost as xgb

from ..detection.explain import TEXT, reasons
from ..detection.features import FEATURES, payment_features
from ..detection.model import predict
from ..detection.money import replay
from ..simulation import scams, world as sim

REVIEW_AT = 0.5  # goes to the analyst queue
AUTO_FREEZE_AT = 0.9
THRESHOLDS = (0.1, 0.3, 0.5, 0.7, 0.8, 0.9, 0.95, 0.99)


def alias(account):
    """Neutral IDs, so the name never gives away whether an account is a mule."""
    if account.startswith("CASH"):
        return f"atm-{account[4:]}"
    kind = (
        "shop"
        if account.startswith("SHOP")
        else "biller"
        if account.startswith(("BILLER", "COMP"))
        else "ac"
    )
    return f"{kind}-{zlib.crc32(account.encode()):08x}"


def build_data(n_campaigns=10, scams_each=10):
    rng = random.Random(21)
    frames = [sim.build_honest(seed=99, newcomer_seed=11).assign(scam=-1)]
    for i in range(n_campaigns):
        fraud = scams.make_scams(scams.random_tactic(rng), scams_each, seed=7000 + i)
        fraud.loc[fraud["scam"] >= 0, "scam"] += 1000 * (i + 1)
        frames.append(fraud)
    data = (
        pd.concat(frames, ignore_index=True)
        .sort_values("minute", kind="stable")
        .reset_index(drop=True)
    )
    names = {
        a: alias(a) for a in pd.unique(data[["sender", "receiver"]].to_numpy().ravel())
    }
    data["sender"], data["receiver"] = (
        data["sender"].map(names),
        data["receiver"].map(names),
    )
    return data


def rings(payments, at_risk):
    """Group alerted accounts that are linked by flagged payments (union-find).
    Shops, billers and ATMs never join rings, or everyone who uses them would merge.
    Returns account -> ring number, 1 being the ring with the most money."""
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for sender, payee in zip(payments["account"], payments["payee"]):
        find(sender)
        if payee.startswith("ac-"):
            parent[find(sender)] = find(payee)
    group = pd.Series({a: find(a) for a in at_risk.index}, dtype=object)
    order = at_risk.groupby(group).sum().sort_values(ascending=False)
    number = {root: i + 1 for i, root in enumerate(order.index)}
    return group.map(number)


class Feed:
    def __init__(self):
        self.data = build_data()
        self.pos, self.x = payment_features(self.data)
        self.sender = self.data["sender"].iloc[self.pos].to_numpy()

    def score(self, model):
        """Rebuild the alert list for this model."""
        self.model = model
        self.p = predict(model, self.x)
        hit = np.flatnonzero(self.p >= REVIEW_AT)
        rows = self.data.iloc[self.pos[hit]]
        table = pd.DataFrame(
            {
                "account": rows["sender"].to_numpy(),
                "p": self.p[hit],
                "amount": rows["amount"].to_numpy(),
                "minute": rows["minute"].to_numpy(),
                "payee": rows["receiver"].to_numpy(),
            }
        )
        g = table.groupby("account").agg(
            risk=("p", "max"),
            at_risk=("amount", "sum"),
            payments=("p", "size"),
            first=("minute", "min"),
            payees=("payee", "nunique"),
        )
        g["priority"] = g["risk"] ** 4 * g["at_risk"]
        g["signal"] = self._signals(table.assign(row=hit))
        g["ring"] = rings(table, g["at_risk"])
        self.flagged = table
        self._tradeoff = None
        self.alerts = g.sort_values("priority", ascending=False)

    def _signals(self, table):
        """One sentence per alert: the behaviour that pushed its riskiest payment up the most.
        The amount alone is skipped, since the queue already shows the money."""
        if not len(table):
            return pd.Series(dtype=str)
        top = table.loc[table.groupby("account")["p"].idxmax()]
        rows = self.x[top["row"].to_numpy()]
        contrib = self.model.get_booster().predict(
            xgb.DMatrix(rows), pred_contribs=True
        )[:, :-1]
        contrib[:, FEATURES.index("amount")] = -np.inf
        best = contrib.argmax(axis=1)
        return pd.Series(
            [TEXT[FEATURES[i]](float(row[i])) for row, i in zip(rows, best)],
            index=top["account"].to_numpy(),
        )

    def summary(self, account):
        a = self.alerts.loc[account]
        return {
            "id": account,
            "risk": round(float(a.risk), 3),
            "at_risk": round(float(a.at_risk)),
            "payments": int(a.payments),
            "payees": int(a.payees),
            "minute": int(a["first"]),
            "auto_frozen": bool(a.risk >= AUTO_FREEZE_AT),
            "ring": int(a.ring),
            "signal": a.signal,
        }

    def case(self, account):
        d = self.data
        first = int(self.alerts.loc[account, "first"])
        near = d[
            ((d["sender"] == account) | (d["receiver"] == account))
            & (d["minute"] >= first - 8 * 1440)
            & (d["minute"] <= first + 8 * 1440)
        ]
        mine = np.flatnonzero(self.sender == account)
        flagged = {int(self.pos[i]) for i in mine if self.p[i] >= REVIEW_AT}
        top = mine[np.argmax(self.p[mine])]

        def links(frame, src, dst):
            g = (
                frame.groupby([src, dst])["amount"]
                .agg(["sum", "size"])
                .sort_values("sum", ascending=False)
                .head(6)
            )
            return [
                {
                    "from": a,
                    "to": b,
                    "amount": round(float(r["sum"])),
                    "count": int(r["size"]),
                }
                for (a, b), r in g.iterrows()
            ]

        sources = links(
            near[(near["receiver"] == account) & (near["minute"] <= first)],
            "sender",
            "receiver",
        )
        outs = links(
            near[(near["sender"] == account) & (near["minute"] >= first)],
            "sender",
            "receiver",
        )
        onward = d[
            d["sender"].isin([o["to"] for o in outs])
            & (d["minute"] >= first)
            & (d["minute"] <= first + 8 * 1440)
            & (d["amount"] >= 1000)
        ]
        timeline = near.sort_values("minute")
        keep = timeline[timeline.index.isin(flagged)]
        rest = (
            timeline.drop(keep.index)
            .assign(gap=lambda t: (t["minute"] - first).abs())
            .nsmallest(max(0, 30 - len(keep)), "gap")
        )
        timeline = pd.concat([keep, rest.drop(columns="gap")]).sort_values("minute")
        return {
            **self.summary(account),
            "reasons": reasons(self.model, self.x[top]),
            "flow": {
                "sources": sources,
                "outs": outs,
                "onward": links(onward, "sender", "receiver"),
            },
            "timeline": [
                {
                    "minute": int(r.minute),
                    "from": r.sender,
                    "to": r.receiver,
                    "amount": round(float(r.amount)),
                    "flagged": int(i) in flagged,
                }
                for i, r in zip(timeline.index, timeline.itertuples())
            ],
        }

    def is_mule(self, account):
        """The simulation's answer. Only revealed after the analyst has decided."""
        d = self.data[(self.data["is_fraud"] == 1)]
        victims = d.sort_values("minute").groupby("scam")["sender"].first()
        return bool(((d["sender"] == account).any()) and account not in set(victims))

    def tradeoff(self):
        """What each freeze threshold would have done over this month."""
        if self._tradeoff is None:
            fraud = self.data[self.data["is_fraud"] == 1]
            free = replay(fraud, set())

            def cashed(hops):  # cash machines are renamed "atm-" in this feed
                return sum(
                    h["amount"]
                    for h in hops
                    if h["to"].startswith("atm-") and not h["blocked"]
                )

            without = cashed(free)
            mules = {h["from"] for h in free if not h["victim"]}
            minute = self.data["minute"].to_numpy()[self.pos]
            points = []
            for t in THRESHOLDS:
                hit = self.p >= t
                flagged = set(self.sender[hit])
                escaped = cashed(
                    replay(fraud, set(zip(self.sender[hit], minute[hit].tolist())))
                )
                points.append(
                    {
                        "threshold": t,
                        "stopped_share": round(float(1 - escaped / without), 4),
                        "escaped": round(float(escaped)),
                        "flagged": len(flagged),
                        "honest": len(flagged - mules),
                        "missed": len(mules - flagged),
                    }
                )
            self._tradeoff = points
        return self._tradeoff

    def ring(self, number):
        """The accounts in one ring and the flagged money between them and their payees."""
        members = self.alerts[self.alerts["ring"] == number]
        if not len(members):
            return None
        mine = self.flagged[self.flagged["account"].isin(members.index)]
        links = mine.groupby(["account", "payee"])["amount"].sum()
        return {
            "number": number,
            "total": round(float(members["at_risk"].sum())),
            "members": [self.summary(a) for a in members.index],
            "links": [
                {"from": a, "to": b, "amount": round(float(v))}
                for (a, b), v in links.items()
            ],
        }

    def labelled(self, decisions):
        """Training rows from analyst decisions: every scored payment of a decided account."""
        idx, y = [], []
        for account, action in decisions.items():
            rows = np.flatnonzero((self.sender == account) & (self.p >= REVIEW_AT))
            idx.extend(rows)
            y.extend([1 if action == "freeze" else 0] * len(rows))
        return self.x[idx], np.array(y, dtype=int)
