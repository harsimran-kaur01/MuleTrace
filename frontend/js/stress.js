import { api, h, pct, rupees, table, tile } from "./ui.js";

const FIELDS = [
  ["amount", "Stolen per victim", [["small", "Rs 5k to 15k"], ["medium", "Rs 20k to 90k"], ["large", "Rs 90k to 3 lakh"]], "medium"],
  ["shape", "Shape", [["chain", "Straight chain"], ["split", "Split and regroup"]], "chain"],
  ["pieces", "Pieces per transfer", [1, 2, 3, 5, 10, 20].map((v) => [v, v]), 1],
  ["wait_minutes", "Wait before forwarding", [[2, "2 minutes"], [30, "30 minutes"], [120, "2 hours"], [720, "12 hours"], [2880, "2 days"], [7200, "5 days"]], 120],
  ["hops", "Mule layers", [1, 2, 3, 4, 6].map((v) => [v, v]), 3],
  ["mule_type", "Mule accounts", [["new", "Brand new"], ["old", "Established"]], "new"],
  ["camouflage", "Cover purchases", [[0, "None"], [3, "3"], [10, "10"]], 0],
];
const chosen = Object.fromEntries(FIELDS.map(([k, , , d]) => [k, d]));
const describe = (t) => FIELDS.map(([k, label, options]) => `${label.toLowerCase()}: ${options.find((o) => o[0] === t[k])[1]}`).join(", ");

function chart(rounds) {
  const y = (v) => 180 - v * 165, x = (i) => 80 + i * 82;
  const svg = h("svg", { viewBox: "0 0 700 210", role: "img", "aria-label": "Share of stolen money stopped each round" });
  [0, 0.5, 1].forEach((v) => svg.append(h("line", { x1: 45, x2: 690, y1: y(v), y2: y(v), style: "stroke:var(--line)" }), h("text", { x: 4, y: y(v) + 4 }, pct(v))));
  for (let i = 0; i < 8; i++) svg.append(h("text", { x: x(i) - 7, y: 202 }, `R${i + 1}`));
  for (const [key, colour] of [["before", "bad"], ["after", "good"]]) {
    const points = rounds.map((r, i) => [x(i), y(r[key].stopped_share)]);
    svg.append(h("polyline", { points: points.join(" "), fill: "none", style: `stroke:var(--${colour})`, "stroke-width": 2.5 }));
    points.forEach(([cx, cy]) => svg.append(h("circle", { cx, cy, r: 4, style: `fill:var(--${colour})` })));
  }
  return svg;
}

// The run lives here, not in the page, so it carries on while you look elsewhere.
let job = { running: false, status: "", once: null, rounds: [] };
let paint = () => {};
const update = (run, changes) => { Object.assign(run, changes); if (run === job) paint(); };
export function resetStress() { job = { running: false, status: "", once: null, rounds: [] }; }

async function once() {
  const run = job;
  update(run, { running: true, once: null, rounds: [], status: "Launching 100 scams..." });
  try {
    const r = await api("/api/stress/attack", { tactic: { ...chosen } });
    update(run, { once: r, status: "" });
  } catch (e) { update(run, { status: e.message }); }
  update(run, { running: false });
}

async function war() {
  const run = job;
  let tactic = { ...chosen };
  const learned = [];
  update(run, { running: true, once: null, rounds: [] });
  try {
    for (let number = 1; number <= 8 && run === job; number++) {
      update(run, { status: `Round ${number} of 8: the fraudster is trying 8 variations. You can use other pages meanwhile.` });
      const r = await api("/api/stress/round", { tactic, learned, number });
      tactic = r.tactic;
      learned.push(tactic);
      if (learned.length > 6) learned.shift();
      update(run, { rounds: [...run.rounds, r] });
    }
    update(run, { status: `Finished ${run.rounds.length} rounds. The live model was not changed.` });
  } catch (e) { update(run, { status: e.message }); }
  update(run, { running: false });
}

export function stressPage(view) {
  const out = h("div"), status = h("p", { role: "status" });
  const selects = FIELDS.map(([key, label, options]) => h("label", {}, label, h("select", { onchange: (e) => (chosen[key] = options[e.target.selectedIndex][0]) },
    options.map(([value, text]) => h("option", { selected: chosen[key] === value }, String(text))))));
  const buttons = [h("button", { class: "primary", onclick: once }, "Run this attack"), h("button", { onclick: war }, "Let the fraudster adapt (8 rounds)")];

  paint = () => {
    status.textContent = job.status;
    buttons.forEach((b) => (b.disabled = job.running));
    const r = job.once;
    if (r) return out.replaceChildren(h("div", { class: "two" }, tile(pct(r.stopped_share), "of stolen money stopped", "good"), tile(rupees(r.cashed), "got away", "bad"), tile(r.honest_frozen, "honest accounts frozen")));
    if (!job.rounds.length) return out.replaceChildren();
    out.replaceChildren(h("div", { class: "card" }, h("h2", {}, "Money stopped each round"), h("p", { class: "note" }, "Red: when the new tactic first appears. Green: after a copy of the model learns it (best case)."), chart(job.rounds)),
      h("div", { class: "card scroll" }, table(["Round", "Stopped", "After learning", "Honest frozen", "Tactic"], job.rounds.map((x, i) =>
        h("tr", {}, h("td", {}, i + 1), h("td", {}, pct(x.before.stopped_share)), h("td", {}, pct(x.after.stopped_share)), h("td", {}, x.after.honest_frozen), h("td", {}, describe(x.tactic)))))));
  };

  view.replaceChildren(h("h1", {}, "Stress test"), h("p", { class: "sub" }, "You are the scammer now. Design an attack and run it against payments the model never trained on."),
    h("div", { class: "card" }, h("div", { class: "form" }, selects, buttons), status), out);
  paint();
}
