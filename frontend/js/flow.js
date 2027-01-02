import { h, rupees } from "./ui.js";

/** Who paid in, this account, where it went, and the next hop. */
export function flowChart(c) {
  const { sources, outs, onward } = c.flow;
  const columns = [sources.map((l) => l.from), [c.id], outs.map((l) => l.to), onward.map((l) => l.to)].map((x) => [...new Set(x)]);
  const height = Math.max(...columns.map((x) => x.length), 1) * 56 + 20;
  const pos = columns.map((ids, col) => new Map(ids.map((id, i) => [id, { x: 70 + col * 200, y: ((i + 0.5) * (height - 20)) / ids.length }])));
  const svg = h("svg", { width: 750, height, viewBox: `0 0 750 ${height}`, role: "img", "aria-label": "Money into and out of this account" });
  [[sources, 0, 1], [outs, 1, 2], [onward, 2, 3]].forEach(([links, a, b]) => links.forEach((l) => {
    const p = pos[a].get(l.from), q = pos[b].get(l.to);
    if (!p || !q) return;
    const mid = (p.x + q.x) / 2;
    svg.append(h("path", { d: `M${p.x},${p.y} C${mid},${p.y} ${mid},${q.y} ${q.x},${q.y}`, fill: "none", style: `stroke:var(--${a === 1 ? "bad" : "line"})`, "stroke-width": 3 }, h("title", {}, `${rupees(l.amount)} in ${l.count} payment(s)`)));
    svg.append(h("text", { x: mid, y: (p.y + q.y) / 2 - 5, "text-anchor": "middle" }, rupees(l.amount)));
  }));
  pos.forEach((column) => column.forEach(({ x, y }, id) => {
    svg.append(h("circle", { cx: x, cy: y, r: id === c.id ? 12 : 8, style: `fill:var(--${id === c.id ? "bad" : "accent"})` }));
    svg.append(h("text", { x, y: y + 24, "text-anchor": "middle" }, id));
  }));
  return svg;
}
