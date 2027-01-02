# MuleTrace

Find money mules (accounts that pass stolen money along), explain why they were flagged, and learn from the investigator's decisions.

**Live demo:** _add your link here_

![Alert queue](docs/alerts.png)
![A case](docs/case.png)

## Features
- **Investigation desk:** alerts grouped into fraud rings, with search, sorting, a preview panel and keyboard shortcuts.
- **Case view** with the model's own feature contributions, a money trail and a timeline.
- **Sign-in and private queues**, or one-click guest access.
- **Tamper-evident decision log.** The simulation's answer is revealed only after you decide.
- **Ring map** with one-click freezing of a whole ring.
- **Threshold trade-off:** price a wrong freeze and find the cheapest setting.
- **Downloadable case report.**
- **Guarded retraining:** a candidate that does worse on unseen attacks is blocked.
- **Stress test:** design a scam, or let an auto-fraudster search for a way past the defence.
- **Security page** that runs real hostile requests against the app. See [SECURITY.md](SECURITY.md).

## Architecture
```
frontend/               plain HTML, CSS and JavaScript modules
backend/api/            FastAPI routes: auth, cases, model, stress, security
backend/security/       accounts, sessions, request checks
backend/investigation/  payment feed, rings, decision log (SQLite)
backend/detection/      21 streaming features, XGBoost, explanations, money replay
backend/simulation/     honest payments and scam tactics
```
Features are computed one payment at a time from the past only. Rings are found with union-find
over flagged payments; shops, billers and ATMs never link two accounts.

## Measured results (simulated data)
Share of fraud payments caught while flagging 0.5% of honest ones, mean of 3 sets of 24 unseen tactics:

| Approach | Caught |
|---|---|
| Five hand-written rules | under 1% |
| Logistic regression | 25% |
| XGBoost, sender features only | 90% |
| **XGBoost, all 21 features** | **95%** |
| Random forest | 96% |

XGBoost is kept although a random forest scores about the same, because it gives per-score contributions.

| In the app | Value |
|---|---|
| Stolen money stopped, 12 unseen tactics, threshold 0.9 | 92% |
| Honest accounts frozen in that test, mean | 6.5 |
| Alerts in the queue that are mules | 370 of 445 (83%) |

## Run it
```
pip install -r requirements-dev.txt
python -m scripts.build_models      # about a minute
python -m uvicorn backend.main:app  # http://localhost:8000
python -m pytest -q
python -m scripts.evaluate          # optional, redoes the comparison (several minutes)
```
To be able to put a retrained model live, set `ADMIN_PASSWORD` before starting and sign in as `admin`.
On a host behind a proxy, such as Render, also set `TRUST_PROXY=1`.

## Limitations
- All payments are simulated. The model has not been tested on real bank data.
- The features were designed knowing how the simulator behaves. Time since the last outgoing payment
  carries about half the model's weight; without it, one test set still gave 90% caught.
- The test sets hold far more fraud than real traffic, which flatters precision.
- "Held" and "frozen" are recorded states. No real payment system is connected.