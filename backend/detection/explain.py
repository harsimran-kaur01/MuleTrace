"""Turn the model's own feature contributions into plain sentences."""
import xgboost as xgb

from .features import FEATURES


def _span(minutes):
    if minutes < 90:
        return f"{minutes:.0f} minutes"
    if minutes < 2880:
        return f"{minutes / 60:.0f} hours"
    return f"{minutes / 1440:.0f} days"


TEXT = {
    "amount": lambda v: f"This payment is Rs {v:,.0f}",
    "inflow": lambda v: f"Rs {v:,.0f} came in shortly before",
    "inflow_72h": lambda v: f"Rs {v:,.0f} received in the last 8 days",
    "mins_since_inflow": lambda v: f"Paying out {_span(v)} after the large credit",
    "mins_since_any_inflow": lambda v: f"Last money in was {_span(v)} ago",
    "forwarded": lambda v: f"{v:.0%} of that credit has gone to new payees" if v <= 1.05 else f"Paid new payees {v:.1f} times what came in",
    "payments_since": lambda v: f"{v:.0f} payment(s) to new payees since the credit",
    "payees_since": lambda v: f"{v:.0f} new payee(s) since the credit",
    "spike": lambda v: f"The credit is {v:,.0f} times the usual incoming amount",
    "age_minutes": lambda v: f"Account first seen {_span(v)} earlier",
    "n_out_before": lambda v: f"Only {v:.0f} earlier outgoing payment(s)" if v < 5 else f"{v:.0f} earlier outgoing payments",
    "n_in_before": lambda v: f"{v:.0f} earlier credit(s)",
    "funders": lambda v: f"Large credits from {v:.0f} different account(s) recently",
    "payee_age": lambda v: "The payee has no large credits yet" if v < 0 else f"The payee started receiving large sums {_span(v)} ago",
    "payee_funders": lambda v: f"The payee recently took large sums from {v:.0f} account(s)",
    "payee_credits": lambda v: f"The payee has {v:.0f} recent large credit(s)",
    "round_amount": lambda v: "A round amount" if v else "An uneven amount",
    "hour": lambda v: f"Sent around {v:.0f}:00",
    "balance_left": lambda v: f"{v:.0%} of the recent money would be left",
    "gap_since_last_out": lambda v: "First ever outgoing payment" if v < 0 else f"{_span(v)} since the last outgoing payment",
    "amount_vs_usual": lambda v: "No earlier spending to compare with" if v < 0 else f"{v:.1f} times the account's usual payment",
}


def reasons(model, row, top=4):
    """The features that pushed this payment's score up the most."""
    contrib = model.get_booster().predict(xgb.DMatrix(row.reshape(1, -1)), pred_contribs=True)[0][:-1]
    order = sorted(range(len(FEATURES)), key=lambda i: -contrib[i])
    total = sum(c for c in contrib if c > 0) or 1.0
    return [{"text": TEXT[FEATURES[i]](float(row[i])), "weight": round(float(contrib[i] / total), 3)}
            for i in order[:top] if contrib[i] > 0]
