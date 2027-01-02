export const rupees = (v) => "Rs " + Math.round(v).toLocaleString("en-IN");
export const pct = (v) => (v > 0 && v < 0.01 ? "under 1%" : Math.round(v * 100) + "%");
export const when = (m) => `Day ${Math.floor(m / 1440) + 1}, ${String(Math.floor((m % 1440) / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`;

export const session = { name: null, role: null, csrf: "" };

export async function api(path, body) {
  const options = body === undefined ? undefined
    : { method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": session.csrf }, body: JSON.stringify(body) };
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : `Server returned ${res.status}`), { status: res.status });
  return data;
}

const SVG = new Set(["svg", "g", "path", "line", "rect", "text", "polyline", "circle", "title"]);
/** h("div", {class: "card", onclick: fn}, child, "text") */
export function h(tag, attrs = {}, ...children) {
  const node = SVG.has(tag) || tag === "svg:a" ? document.createElementNS("http://www.w3.org/2000/svg", tag.replace("svg:", "")) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) node[k] = v;
    else if (k === "style") node.style.cssText = v; // allowed by the security policy; a style attribute is not
    else if (v !== false && v !== undefined) node.setAttribute(k, v);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined));
  return node;
}

export const tile = (value, label, tone = "") => h("div", { class: "card" }, h("span", { class: `huge ${tone}` }, String(value)), label);
/** Each cell carries its column name, so phones can show a row as a small card. */
export const table = (heads, rows) => {
  rows.forEach((row) => [...row.children].forEach((cell, i) => cell.setAttribute("data-label", heads[i])));
  return h("table", {}, h("thead", {}, h("tr", {}, heads.map((x) => h("th", {}, x)))), h("tbody", {}, rows));
};
export const gauge = (risk) => h("span", { class: "gauge", role: "img", "aria-label": `Risk ${pct(risk)}`, style: `--turn:${Math.round(risk * 360)}deg;--tone:var(--${risk >= 0.9 ? "bad" : "money"})` }, h("span", {}, pct(risk)));
export const reasonBars = (reasons) => reasons.map((r) => h("div", {}, r.text, h("div", { class: "bar" }, h("i", { style: `width:${Math.round(r.weight * 100)}%` }))));