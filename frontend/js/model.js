import { api, h, pct, rupees, session, table, tile } from "./ui.js";

const PLAIN = {
  gap_since_last_out: "Time since the last outgoing payment", amount_vs_usual: "Amount compared with usual", amount: "Amount",
  balance_left: "Share of recent money left behind", forwarded: "Share of a large credit forwarded", payee_credits: "Large credits to the payee",
  inflow: "Size of the recent large credit", age_minutes: "Account age", payee_funders: "Accounts funding the payee", payee_age: "How long the payee has received money",
  funders: "Accounts funding the sender", n_out_before: "Earlier outgoing payments", hour: "Hour of day", spike: "Credit compared with usual",
  mins_since_inflow: "Minutes since the large credit", inflow_72h: "Money received in 8 days", n_in_before: "Earlier credits", round_amount: "Round amount",
  payments_since: "Payments to new payees", payees_since: "New payees", mins_since_any_inflow: "Minutes since any credit",
};
const bars = (rows) => rows.map(([name, value, used]) => h("div", { class: "compare" }, h("span", { class: used ? "used" : "" }, name),
  h("div", { class: "bar" }, h("i", { style: `width:${value * 100}%` })), h("span", {}, pct(value))));

/** Slide the freeze threshold and see the cost of being strict or lenient. */
function tradeoff(points) {
  let at = points.findIndex((p) => p.threshold === 0.9), price = 5000;
  const out = h("div", { "aria-live": "polite" });
  const cost = (p) => p.escaped + p.honest * price;
  const draw = () => {
    const p = points[at];
    const best = points.reduce((a, b) => (cost(b) < cost(a) ? b : a));
    const stat = (value, label) => h("div", {}, h("span", { class: "huge" }, value), h("span", {}, label));
    out.replaceChildren(
      h("h3", {}, `Freeze at a risk of ${pct(p.threshold)} or more`),
      h("div", { class: "band" }, stat(pct(p.stopped_share), "of stolen money stopped"), stat(String(p.flagged), "accounts flagged"),
        stat(String(p.missed), "mules missed"), stat(String(p.honest), "honest accounts flagged")),
      h("p", {}, `Total cost here: ${rupees(cost(p))}. The cheapest setting at this price is ${pct(best.threshold)}, costing ${rupees(cost(best))}.`));
  };
  draw();
  return h("div", { class: "card" }, h("h2", {}, "Strict or lenient?"),
    h("p", { class: "note" }, "A low threshold catches more mules and bothers more honest people. Put a price on a wrong freeze to find the cheapest setting."),
    h("div", { class: "form" },
      h("label", {}, "Freeze threshold", h("input", { type: "range", min: 0, max: points.length - 1, value: at, oninput: (e) => { at = Number(e.target.value); draw(); } })),
      h("label", {}, "Cost of freezing one honest account (Rs)", h("input", { type: "number", min: 0, max: 10000000, step: 500, value: price, oninput: (e) => { price = Math.max(0, Number(e.target.value) || 0); draw(); } }))),
    out, h("p", { class: "note" }, "Worked out on the month in the queue, where the simulator knows the truth. Missed mules mostly move small sums, so little money escapes through them."));
}

export async function modelPage(view) {
  view.replaceChildren(h("p", { class: "sub" }, "Loading..."));
  const [m, report, points] = await Promise.all([api("/api/model"), api("/api/model/report"), api("/api/model/tradeoff")]);
  const out = h("div"), status = h("p", { role: "status" });
  const train = async (e) => {
    e.target.disabled = true;
    status.textContent = "Training a candidate and testing both models on 12 unseen tactics...";
    try {
      const r = await api("/api/model/train", {});
      status.textContent = "";
      out.replaceChildren(h("div", { class: "card scroll" }, h("h2", {}, "Current model against candidate"),
        table(["Measure", "Current", "Candidate"], [
          h("tr", {}, h("td", {}, "Stolen money stopped"), h("td", {}, pct(r.current.stopped_share)), h("td", {}, pct(r.candidate.stopped_share))),
          h("tr", {}, h("td", {}, "Honest accounts frozen"), h("td", {}, r.current.honest_frozen.toFixed(1)), h("td", {}, r.candidate.honest_frozen.toFixed(1)))]),
        h("p", { class: r.gate.passed ? "good" : "bad" }, r.gate.why),
        h("p", { class: "note" }, `The candidate also learned from ${r.labelled_payments} payments you labelled.`),
        session.role === "admin"
          ? h("button", { class: "primary", disabled: !r.gate.passed, onclick: async () => { await api("/api/model/promote", {}); status.textContent = "Candidate is now live. Alerts have been re-scored."; out.replaceChildren(); } }, "Use candidate")
          : h("p", { class: "note" }, "Only an admin can put a candidate live, so one visitor's labels cannot change the model for everyone.")));
    } catch (err) { status.textContent = err.message; }
    e.target.disabled = false;
  };
  const entries = Object.entries(report.models);
  view.replaceChildren(h("h1", {}, "Model"), h("p", { class: "sub" }, "How well it does on scams it never saw, what it looks at, and how it learns from you."),
    entries.length ? h("div", { class: "card" }, h("h2", {}, "Fraud payments caught, by approach"),
      h("p", { class: "note" }, `Each threshold lets through 0.5% of honest payments. Mean of ${report.test.sets} sets of ${report.test.tactics} unseen tactics.`),
      bars(entries.map(([name, r]) => [name, r.recall, name.includes("used in the app")])),
      h("p", { class: "note" }, "A random forest scores about the same as XGBoost. XGBoost is used because it can say how much each factor added to a score.")) : h("div", { class: "card" }, "Run python -m scripts.evaluate to fill in the comparison."),
    entries.length ? h("div", { class: "two" },
      h("div", { class: "card" }, h("h2", {}, "What the model leans on"), bars(report.importance.map(([k, v]) => [PLAIN[k] || k, v, true]))),
      h("div", { class: "card" }, h("h2", {}, "Read these numbers with care"),
        h("p", {}, "Every payment here is simulated. The model has not been tested on real bank data, so we do not know how it would score there."),
        h("p", {}, "The test sets contain far more fraud than real traffic, which flatters precision."),
        h("p", {}, "Timing since the last payment dominates. Part of that may be how the simulator spaces honest payments, so the model was also tested without it and still caught most fraud."))) : null,
    tradeoff(points),
    h("h2", {}, "Teach it"),
    m.decisions < 5 ? h("p", {}, `Training needs ${5 - m.decisions} more decision(s). `, h("a", { href: "#alerts" }, "Go to Alerts and freeze or release some accounts")) : null,
    h("div", { class: "two" }, tile(m.decisions, "cases you have decided"), tile(m.decisions ? pct(m.correct / m.decisions) : "-", "of your decisions were right")),
    h("div", { class: "card" }, h("div", { class: "row" }, h("button", { class: "primary", disabled: m.decisions < 5, onclick: train }, "Train on my decisions"),
      h("button", { onclick: async () => { if (confirm("Start your decisions over? The log keeps the old entries.")) { await api("/api/model/reset", {}); modelPage(view); } } }, "Start over")), status),
    out,
    h("div", { class: "card scroll" }, h("h2", {}, "Your decision log"), m.history.length ? table(["Account", "Decision", "Note"], m.history.map((d) => h("tr", {}, h("td", {}, d.case_id), h("td", {}, d.action), h("td", {}, d.note)))) : "No decisions yet."));
}