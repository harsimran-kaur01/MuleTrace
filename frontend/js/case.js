import { api, h, rupees, table, when, gauge, reasonBars } from "./ui.js";
import { flowChart } from "./flow.js";

export async function casePage(view, id) {
  view.replaceChildren(h("p", { class: "sub" }, "Loading case..."));
  const c = await api(`/api/cases/${encodeURIComponent(id)}`);
  const note = h("textarea", { placeholder: "Why did you decide this? Saved with the decision.", maxlength: 300, "aria-label": "Decision note" });
  const decide = async (action) => {
    view.querySelectorAll("button").forEach((b) => (b.disabled = true));
    await api(`/api/cases/${encodeURIComponent(id)}/decision`, { action, note: note.value });
    casePage(view, id);
  };
  const next = async () => {
    const open = (await api("/api/alerts")).items.find((a) => a.status === "open");
    location.hash = open ? `case/${open.id}` : "alerts";
  };
  const right = (c.status === "freeze") === (c.truth === "mule");
  view.replaceChildren(
    h("p", {}, h("a", { href: "#alerts" }, "Back to alerts")),
    h("div", { class: "row" }, gauge(c.risk), h("h1", {}, c.id), h("span", { class: "tag" }, `Ring ${c.ring}`)),
    h("p", {}, h("a", { class: "button", href: `/api/cases/${encodeURIComponent(c.id)}/report`, download: "" }, "Download report")),
    h("p", { class: "sub" }, `${rupees(c.at_risk)} flagged across ${c.payments} payment(s), first on ${when(c.minute)}. ${c.auto_frozen ? "The model is holding these payments." : "Below the automatic hold level."}`),
    h("div", { class: "two" },
      h("div", { class: "card" }, h("h2", {}, "Why the model flagged it"), reasonBars(c.reasons),
        h("p", { class: "note" }, "Bars show each factor's share of what raised the score.")),
      h("div", { class: "card" }, h("h2", {}, "Your decision"),
        c.status === "open"
          ? [note, h("div", { class: "row" }, h("button", { class: "danger", onclick: () => decide("freeze") }, "Freeze as mule"), h("button", { onclick: () => decide("release") }, "Release as honest"))]
          : [h("p", {}, c.status === "freeze" ? "You froze this account." : "You released this account."),
             h("p", { class: right ? "good" : "bad" }, `Simulation answer: this account was ${c.truth === "mule" ? "a mule" : "honest"}. ${right ? "You were right." : "That was a miss."}`),
             c.history.map((d) => h("p", { class: "note" }, `${new Date(d.at).toLocaleString()}: ${d.action}. ${d.note}`)),
             h("div", { class: "row" }, h("button", { onclick: () => decide(c.status === "freeze" ? "release" : "freeze") }, "Reverse decision"), h("button", { class: "primary", onclick: next }, "Next alert"))])),
    h("div", { class: "card flow scroll" }, h("h2", {}, "Money trail"), flowChart(c), h("p", { class: "note" }, "Left to right: who paid in, this account, where it went, and the next hop.")),
    h("div", { class: "card scroll" }, h("h2", {}, "Activity around the alert"),
      table(["Time", "From", "To", "Amount"], c.timeline.map((t) => h("tr", { class: t.flagged ? "flag" : "" }, h("td", {}, when(t.minute)), h("td", {}, t.from), h("td", {}, t.to), h("td", {}, rupees(t.amount))))),
      h("p", { class: "note" }, "Highlighted rows are the flagged payments.")));
}