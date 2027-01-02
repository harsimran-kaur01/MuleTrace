"""Compare models on scam tactics none of them trained on.  Run: python -m scripts.evaluate

Writes backend/detection/report.json, which the Model page shows.
"""
import json
import random
from pathlib import Path

import numpy as np
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from backend.detection import model as ml
from backend.detection.features import FEATURES
from backend.detection.world import World
from backend.simulation import scams, world as sim

OUT = Path(__file__).resolve().parent.parent / "backend" / "detection" / "report.json"
F = {name: i for i, name in enumerate(FEATURES)}
OLD = 13  # the first 13 features describe only the sender
SEEDS = (77, 31, 99)  # three separate sets of 24 unseen tactics


def test_set(seed):
    """Every scored payment from 24 unseen tactics plus the unseen honest month."""
    world = World(sim.build_honest(seed=123, newcomer_seed=17))
    rng = random.Random(seed)
    xs, ys = [world.x], [np.zeros(len(world.x), int)]
    for i in range(24):
        _, rows, x, _ = world.attack(scams.random_tactic(rng), seed=500 + i)
        fraud = rows["is_fraud"].to_numpy() == 1
        xs.append(x[fraud])
        ys.append(np.ones(fraud.sum(), int))
    return np.vstack(xs), np.concatenate(ys)


def rules(x):
    signs = [x[:, F["forwarded"]] > 0.8, x[:, F["mins_since_inflow"]] < 60, x[:, F["spike"]] > 20,
             x[:, F["age_minutes"]] < 1440, x[:, F["n_out_before"]] < 3]
    return np.mean(signs, axis=0)


def measure(score, y):
    """PR-AUC, and recall when the threshold lets through 0.5% of honest payments."""
    limit = np.quantile(score[y == 0], 0.995)
    hit = score > limit
    return {"pr_auc": round(float(average_precision_score(y, score)), 3),
            "recall": round(float(hit[y == 1].mean()), 3),
            "precision": round(float(y[hit].mean()) if hit.any() else 0.0, 3)}


def average(scorer, tests):
    """Mean of each metric over the test sets, plus the lowest and highest recall."""
    runs = [measure(scorer(tx), ty) for tx, ty in tests]
    out = {k: round(float(np.mean([r[k] for r in runs])), 3) for k in runs[0]}
    out["recall_range"] = [min(r["recall"] for r in runs), max(r["recall"] for r in runs)]
    return out


def main():
    x, y = ml.training_data()
    tests = [test_set(seed) for seed in SEEDS]
    xgb = lambda **kw: XGBClassifier(n_jobs=2, random_state=0, **kw)
    base = dict(n_estimators=150, max_depth=5, learning_rate=0.1)
    results = {"Five hand-written rules": average(rules, tests)}
    candidates = {
        "Logistic regression": make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000)),
        "Random forest": RandomForestClassifier(100, max_depth=14, min_samples_leaf=3, n_jobs=2, random_state=0),
        "XGBoost, sender features only": xgb(**base),
        "XGBoost, all features (used in the app)": xgb(**base),
        "XGBoost, deeper and longer": xgb(n_estimators=400, max_depth=7, learning_rate=0.05,
                                          subsample=0.8, colsample_bytree=0.8),
    }
    for name, model in candidates.items():
        cols = slice(0, OLD) if "sender" in name else slice(None)
        model.fit(x[:, cols], y)
        results[name] = average(lambda t: model.predict_proba(t[:, cols])[:, 1], tests)
        print(name, results[name], flush=True)

    # does an anomaly detector that never saw fraud add anything?
    forest = IsolationForest(n_estimators=100, random_state=0).fit(x[y == 0])
    main_model = candidates["XGBoost, all features (used in the app)"]
    results["Anomaly detector (no fraud labels)"] = average(lambda t: -forest.score_samples(t), tests)

    def blend(t):
        odd = -forest.score_samples(t)
        return 0.85 * main_model.predict_proba(t)[:, 1] + 0.15 * (odd - odd.min()) / np.ptp(odd)

    results["XGBoost + anomaly detector"] = average(blend, tests)

    gain = main_model.get_booster().get_score(importance_type="gain")
    total = sum(gain.values())
    importance = sorted(((FEATURES[int(k[1:])], round(v / total, 3)) for k, v in gain.items()), key=lambda t: -t[1])[:8]
    report = {"test": {"payments": int(np.mean([len(ty) for _, ty in tests])),
                       "fraud": int(np.mean([ty.sum() for _, ty in tests])), "tactics": 24, "sets": len(SEEDS)},
              "models": results, "importance": importance}
    OUT.write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
