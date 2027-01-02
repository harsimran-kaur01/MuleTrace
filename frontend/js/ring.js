// One ring drawn left to right in the direction the money moved.
import { api, h, rupees, table, gauge } from "./ui.js";

function ringMap(ring) {
  const members = new Set(ring.members.map((m) => m.id));
  const ids = [...new Set(ring.links.flatMap((l) => [l.from, l.to]))];
  const depth = new Map(ids.map((id) => [id, 0]));
  // push each payee one column right of its payer; the pass limit stops loops running forever
  for (let pass = 0; pass < Math.min(ids.length, 8); pass++)
    ring.links.forEach((l) => depth.set(l.to, Math.min(7, Math.max(depth.get(l.to), depth.get(l.from) + 1))));
  const columns = [];
  ids.forEach((id) => (columns[depth.get(id)] ||= []).push(id));
  const used = columns.filter(Boolean);
  const height = Math.max(...used.map((c) => c.length)) * 54 + 30, width = used.length * 170 + 20;
  const pos = new Map();
  used.forEach((column, x) => column.forEach((id, y) => pos.set(id, { x: 90 + x * 170, y: ((y + 0.5) * (height - 20)) / column.length })));
  const svg = h("svg", { width, height, viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `Money flow inside ring ${ring.number}` });
  ring.links.forEach((l) => {
    const p = pos.get(l.from), q = pos.get(l.to), mid = (p.x + q.x) / 2;
    svg.append(h("path", { d: `M${p.x},${p.y} C${mid},${p.y} ${mid},${q.y} ${q.x},${q.y}`, fill: "none", style: "stroke:var(--bad);opacity:.55", "stroke-width": 2.5 }, h("title", {}, `${l.from} to ${l.to}: ${rupees(l.amount)}`)));
  });
  pos.forEach(({ x, y }, id) => {
    const inside = members.has(id);
    const dot = h("circle", { cx: x, cy: y, r: inside ? 11 : 7, style: `fill:var(--${inside ? "accent" : "quiet"})` });
    const label = h("text", { x, y: y + 24, "text-anchor": "middle" }, id);
    svg.append(inside ? h("svg:a", { href: `#case/${id}` }, dot, label) : h("g", {}, dot, label));
  });
  return svg;
}

export async function ringPage(view, number) {
  view.replaceChildren(h("p", { class: "sub" }, "Loading ring..."));
  const ring = await api(`/api/rings/${encodeURIComponent(number)}`);
  view.replaceChildren(
    h("p", {}, h("a", { href: "#alerts" }, "Back to alerts")),
    h("h1", {}, `Ring ${ring.number}`),
    h("p", { class: "sub" }, `${ring.members.length} flagged account(s) moved ${rupees(ring.total)} in flagged payments. Money runs left to right. Large dots are flagged accounts; click one to open it.`),
    h("div", { class: "card flow scroll" }, ringMap(ring)),
    h("div", { class: "card scroll" }, table(["Risk", "Account", "Flagged", "Status"], ring.members.map((m) => h("tr", {},
      h("td", {}, gauge(m.risk)), h("td", {}, h("a", { href: `#case/${m.id}` }, m.id)), h("td", {}, rupees(m.at_risk)), h("td", {}, { open: "Needs a decision", freeze: "Frozen", release: "Released" }[m.status]))))));
}