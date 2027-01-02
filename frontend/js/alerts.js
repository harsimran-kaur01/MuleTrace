// Investigation desk: alerts grouped into rings, with a preview beside the queue.
import { api, h, rupees, when, gauge, reasonBars } from "./ui.js";
import { flowChart } from "./flow.js";

const FILTERS = [
  ["open", "Needs a decision", (a) => a.status === "open"],
  ["held", "Held by model", (a) => a.status === "open" && a.auto_frozen],
  ["freeze", "Frozen", (a) => a.status === "freeze"],
  ["release", "Released", (a) => a.status === "release"],
];
const SORTS = {
  urgent: ["Most urgent", () => 0], // the server already sends this order
  money: ["Most money", (a, b) => b.at_risk - a.at_risk],
  risk: ["Highest risk", (a, b) => b.risk - a.risk],
  new: ["Newest", (a, b) => b.minute - a.minute],
};
const state = { filter: "open", sort: "urgent", group: true, search: "", selected: null, ring: null, shown: 12 };

export async function alertsPage(view) {
  view.replaceChildren(h("h1", {}, "Alerts"), h("p", { class: "sub" }, "Scoring a month of payments. The first load takes a few seconds."));
  let { items } = await api("/api/alerts");
  const strip = h("div", { class: "strip" }), list = h("div"), side = h("aside", { class: "card side", "aria-live": "polite" });
  const wide = () => matchMedia("(min-width: 981px)").matches;
  let visible = [];

  async function preview(id) {
    state.selected = id;
    list.querySelectorAll("[data-id]").forEach((b) => b.setAttribute("aria-current", String(b.dataset.id === id)));
    if (!id) return side.replaceChildren(h("h2", {}, "Nothing selected"), h("p", { class: "sub" }, "No alert matches. Change the filter or the search."));
    const c = await api(`/api/cases/${encodeURIComponent(id)}`);
    if (state.selected !== id) return; // a later click won
    side.replaceChildren(
      h("div", { class: "row" }, gauge(c.risk), h("h2", {}, c.id), h("span", { class: "tag" }, `Ring ${c.ring}`)),
      h("p", { class: "note" }, `${rupees(c.at_risk)} flagged in ${c.payments} payment(s) from ${when(c.minute)}`),
      h("h3", {}, "Why it was flagged"), ...reasonBars(c.reasons.slice(0, 3)),
      h("div", { class: "flow" }, flowChart(c)),
      h("div", { class: "row" },
        c.status === "open"
          ? [h("button", { class: "danger", onclick: () => decide("freeze") }, "Freeze (F)"), h("button", { onclick: () => decide("release") }, "Release (R)")]
          : h("span", { class: "tag" }, c.status === "freeze" ? "Frozen by you" : "Released by you"),
        h("a", { class: "button", href: `#case/${c.id}` }, "Open full case")),
      h("p", { class: "note" }, "Keys: J and K move, F freezes, R releases."));
  }

  async function decide(action) {
    const id = state.selected, item = items.find((a) => a.id === id);
    if (!item || item.status !== "open") return;
    item.status = action; // stops a double key press sending twice
    const at = visible.indexOf(id);
    try {
      await api(`/api/cases/${encodeURIComponent(id)}/decision`, { action, note: "" });
    } catch (error) {
      item.status = "open";
      return side.prepend(h("p", { class: "bad" }, error.message));
    }
    state.selected = visible[at + 1] || visible[at - 1] || null;
    draw();
  }

  const row = (a) => h("button", { class: "item", "data-id": a.id, "aria-current": String(a.id === state.selected), onclick: () => (wide() ? preview(a.id) : (location.hash = `case/${a.id}`)) },
    gauge(a.risk), h("span", {}, a.id, h("small", {}, a.signal)), h("span", { class: "money" }, rupees(a.at_risk)));

  function ringActions(number) {
    const waiting = items.filter((a) => a.ring === number && a.status === "open").length;
    const freezeAll = async () => {
      if (!confirm(`Freeze all ${waiting} open accounts in ring ${number}? Check the ring map first: a ring can include honest accounts.`)) return;
      await api(`/api/rings/${number}/decision`, { action: "freeze", note: `Froze ring ${number}` });
      items.forEach((a) => { if (a.ring === number && a.status === "open") a.status = "freeze"; });
      state.ring = null;
      draw();
    };
    return h("div", { class: "row ringbar" }, h("a", { class: "button", href: `#ring/${number}` }, "View ring map"),
      waiting > 1 ? h("button", { class: "danger", onclick: freezeAll }, `Freeze all ${waiting}`) : null);
  }

  function ringCard([number, members]) {
    const open = state.ring === number;
    const total = members.reduce((sum, a) => sum + a.at_risk, 0);
    return h("section", { class: "ring" },
      h("button", { "aria-expanded": String(open), onclick: () => { state.ring = open ? null : number; state.selected = open ? state.selected : members[0].id; draw(); } },
        h("span", { class: "faces", "aria-hidden": "true" }, members.slice(0, 5).map((a) => h("i", { class: a.risk >= 0.9 ? "" : "mid" }))),
        h("span", {}, members.length > 1 ? `Ring ${number}` : members[0].id,
          h("small", {}, members.length > 1 ? `${members.length} linked accounts, first seen ${when(Math.min(...members.map((a) => a.minute)))}` : "No links to other alerts")),
        h("span", { class: "money" }, rupees(total))),
      open ? h("div", { class: "items" }, members.length > 1 ? ringActions(Number(number)) : null, members.map(row)) : null);
  }

  function draw() {
    strip.replaceChildren(...FILTERS.map(([key, label, test]) => h("button", { "aria-pressed": String(state.filter === key), onclick: () => { state.filter = key; state.shown = 12; state.ring = null; draw(); } },
      h("b", {}, String(items.filter(test).length)), label)));
    const test = FILTERS.find((f) => f[0] === state.filter)[2];
    const term = state.search.toLowerCase();
    const found = items.filter((a) => test(a) && `${a.id} ring ${a.ring} ${a.signal}`.toLowerCase().includes(term)).sort(SORTS[state.sort][1]);
    let blocks, total;
    if (state.group) {
      const groups = new Map();
      found.forEach((a) => groups.set(a.ring, [...(groups.get(a.ring) || []), a]));
      const sum = (m) => m.reduce((s, a) => s + a.at_risk, 0);
      const ordered = [...groups].sort((a, b) => (state.sort === "urgent" || state.sort === "money" ? sum(b[1]) - sum(a[1]) : 0));
      total = ordered.length;
      const page = ordered.slice(0, state.shown);
      if (state.ring === null && page.length) state.ring = page[0][0];
      visible = page.filter(([n]) => n === state.ring).flatMap(([, m]) => m.map((a) => a.id));
      blocks = page.map(ringCard);
    } else {
      total = found.length;
      visible = found.slice(0, state.shown * 2).map((a) => a.id);
      blocks = found.slice(0, state.shown * 2).map(row);
    }
    list.className = state.group ? "" : "flat";
    const more = total > (state.group ? state.shown : state.shown * 2);
    list.replaceChildren(...blocks, ...(more ? [h("button", { onclick: () => { state.shown += 12; draw(); } }, "Show more")] : []),
      ...(blocks.length ? [] : [h("div", { class: "card" }, state.filter === "open" && !term ? "Queue cleared. Train the model on your decisions from the Model page." : "No alerts match.")]));
    if (wide()) preview(visible.includes(state.selected) ? state.selected : visible[0] || null);
  }

  const search = h("input", { type: "search", placeholder: "Search account, ring or reason", value: state.search, "aria-label": "Search alerts", oninput: (e) => { state.search = e.target.value; state.shown = 12; state.ring = null; draw(); } });
  const sort = h("select", { "aria-label": "Sort alerts", onchange: (e) => { state.sort = e.target.value; state.ring = null; draw(); } },
    Object.entries(SORTS).map(([key, [label]]) => h("option", { value: key, selected: state.sort === key }, label)));
  const grouping = h("button", { onclick: () => { state.group = !state.group; grouping.textContent = label(); draw(); } });
  const label = () => (state.group ? "Show as a flat list" : "Group into rings");
  grouping.textContent = label();

  view.replaceChildren(h("h1", {}, "Alerts"), h("p", { class: "sub" }, "Accounts that pass money between each other are grouped into rings, so you can work a whole network at once."),
    strip, h("div", { class: "tools" }, search, sort, grouping), h("div", { class: "desk" }, list, side));
  draw();

  const keys = (e) => {
    if (!list.isConnected) return document.removeEventListener("keydown", keys); // page changed
    if (e.target.matches("input, textarea, select") || e.ctrlKey || e.metaKey || e.altKey || !wide()) return;
    const at = visible.indexOf(state.selected), key = e.key.toLowerCase();
    if (key === "j" || key === "k") {
      const next = visible[Math.max(0, Math.min(visible.length - 1, at + (key === "j" ? 1 : -1)))];
      if (next) { preview(next); list.querySelector(`[data-id="${next}"]`)?.scrollIntoView({ block: "nearest" }); }
    } else if (key === "f") decide("freeze");
    else if (key === "r") decide("release");
  };
  document.addEventListener("keydown", keys);
}