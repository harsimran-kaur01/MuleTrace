"""Follow the stolen rupees: a frozen account cannot send again."""


def replay(fraud, blocked):
    """`blocked` holds (sender, minute) payments the model refused."""
    fraud = fraud[fraud["is_fraud"] == 1].sort_values("minute", kind="stable")
    frozen, balance, started, hops = set(), {}, set(), []
    for minute, sender, receiver, amount, scam in zip(
            fraud["minute"].tolist(), fraud["sender"].tolist(), fraud["receiver"].tolist(),
            fraud["amount"].tolist(), fraud["scam"].tolist()):
        is_victim = scam not in started  # the first payment of a scam is the victim's
        started.add(scam)
        value = amount if is_victim else min(amount, balance.get((scam, sender), 0.0))
        if value <= 0:
            continue
        stop = not is_victim and (sender in frozen or (sender, minute) in blocked)
        hops.append({"scam": scam, "from": sender, "to": receiver, "minute": minute,
                     "amount": value, "blocked": stop, "victim": is_victim})
        if stop:
            frozen.add(sender)
            continue
        if not is_victim:
            balance[(scam, sender)] -= value
        balance[(scam, receiver)] = balance.get((scam, receiver), 0.0) + value
    return hops


def cashed(hops):
    return sum(h["amount"] for h in hops if h["to"].startswith("CASH") and not h["blocked"])
