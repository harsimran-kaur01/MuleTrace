"""Run one scam tactic against a model and measure what got away."""
from ..simulation import scams
from .model import predict
from .money import cashed, replay


def defend(model, world, tactic, threshold, seed):
    fraud, rows, x, unaffected = world.attack(tactic, seed)
    hit = predict(model, x) >= threshold
    hops = replay(fraud, set(zip(rows["sender"][hit], rows["minute"][hit])))
    free = replay(fraud, set())
    mules = {h["from"] for h in free if not h["victim"]}
    honest = set(rows["sender"][hit & (rows["is_fraud"] == 0).to_numpy()])
    honest |= set(world.senders[unaffected & (world.honest_scores(model) >= threshold)])
    escaped, without = float(cashed(hops)), float(cashed(free))
    return {
        "stolen": float(sum(h["amount"] for h in free if h["victim"])),
        "cashed": escaped,
        "stopped_share": 1 - escaped / without if without else 0.0,
        "honest_frozen": len(honest - mules),
    }, hops


def round_of_war(model, world, current, seed, rng, threshold, tries=8):
    """The fraudster tries variations of its tactic and keeps the most profitable one."""
    best = None
    for tactic in [current] + [scams.mutate(current, rng) for _ in range(tries - 1)]:
        stats, _ = defend(model, world, tactic, threshold, seed)
        profit = stats["cashed"] / max(stats["stolen"], 1) - scams.effort(tactic)
        if best is None or profit > best[0]:
            best = (profit, tactic, stats)
    return best[1], best[2]
