// A small 3D view of stolen money moving through mule accounts, drawn on a 2D canvas.
const NODES = [
  { p: [-210, 0, 0], role: "victim", label: "Victim" },
  { p: [-90, 0, 0], role: "mule", label: "Mule" },
  { p: [30, -90, 70], role: "mule" }, { p: [30, 10, -110], role: "mule" }, { p: [30, 95, 60], role: "mule" },
  { p: [135, -35, -20], role: "mule" }, { p: [135, 55, -40], role: "mule" },
  { p: [230, 0, 20], role: "cash", label: "Cash-out" },
];
const EDGES = [[0, 1], [1, 2], [1, 3], [1, 4], [2, 5], [3, 5], [3, 6], [4, 6], [5, 7], [6, 7]];
const STARS = Array.from({ length: 70 }, (_, i) => [Math.sin(i * 12.9) * 280, Math.sin(i * 4.7) * 160, Math.cos(i * 7.3) * 220]);
const HOP = [0, 1, 1, 1, 2, 2, 2, 3, 3, 3]; // which step of the journey each edge is

export function moneyScene(canvas) {
  const ctx = canvas.getContext("2d");
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let yaw = -0.35, pitch = 0.22, frozen = false, drag = null, clock = 0, visible = true;

  const colour = (name) => getComputedStyle(canvas).getPropertyValue(`--${name}`).trim();

  function draw() {
    const w = canvas.clientWidth, height = canvas.clientHeight, dpr = Math.min(devicePixelRatio || 1, 2);
    if (canvas.width !== Math.round(w * dpr)) { canvas.width = Math.round(w * dpr); canvas.height = Math.round(height * dpr); }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, height);
    const scale = Math.min(w / 540, height / 330);
    const project = ([x, y, z]) => {
      const x1 = x * Math.cos(yaw) - z * Math.sin(yaw), z1 = x * Math.sin(yaw) + z * Math.cos(yaw);
      const y1 = y * Math.cos(pitch) - z1 * Math.sin(pitch), z2 = y * Math.sin(pitch) + z1 * Math.cos(pitch);
      const k = 620 / (620 + z2);
      return { x: w / 2 + x1 * k * scale, y: height / 2 + y1 * k * scale, k: k * scale, z: z2 };
    };
    ctx.fillStyle = colour("quiet");
    STARS.map(project).forEach((s) => { ctx.globalAlpha = 0.18 * s.k; ctx.beginPath(); ctx.arc(s.x, s.y, 2 * s.k, 0, 7); ctx.fill(); });
    ctx.globalAlpha = 1;

    const points = NODES.map((n) => project(n.p));
    EDGES.forEach(([a, b], i) => {
      const p = points[a], q = points[b], blocked = frozen && HOP[i] > 0;
      ctx.strokeStyle = colour(blocked ? "line" : "accent");
      ctx.globalAlpha = blocked ? 1 : 0.45;
      ctx.setLineDash(blocked ? [4, 6] : []);
      ctx.lineWidth = 2 * Math.min(p.k, q.k);
      ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke();
      ctx.setLineDash([]); ctx.globalAlpha = 1;
      const t = (clock - HOP[i]) % 4.6;
      if (!blocked && t >= 0 && t <= 1) coin(project(NODES[a].p.map((v, j) => v + (NODES[b].p[j] - v) * t)));
    });

    NODES.map((n, i) => ({ n, s: points[i], i })).sort((a, b) => b.s.z - a.s.z).forEach(({ n, s, i }) => {
      const held = frozen && i === 1;
      const tone = colour(held ? "bad" : n.role === "victim" ? "ink" : n.role === "cash" ? "quiet" : "money");
      const r = (n.role === "mule" ? 15 : 19) * s.k;
      const shine = ctx.createRadialGradient(s.x - r * 0.35, s.y - r * 0.4, r * 0.1, s.x, s.y, r);
      shine.addColorStop(0, "#fff"); shine.addColorStop(0.3, tone); shine.addColorStop(1, tone);
      ctx.fillStyle = shine;
      ctx.beginPath(); ctx.arc(s.x, s.y, r, 0, 7); ctx.fill();
      if (held) { ctx.strokeStyle = tone; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(s.x, s.y, r + 7 * s.k, 0, 7); ctx.stroke(); }
      const label = held ? "Frozen" : n.label;
      if (label) { ctx.fillStyle = colour("ink"); ctx.font = `600 ${Math.max(11, 13 * s.k)}px Figtree, sans-serif`; ctx.textAlign = "center"; ctx.fillText(label, s.x, s.y + r + 18 * s.k); }
    });
  }

  function coin({ x, y, k }) {
    ctx.fillStyle = colour("money");
    ctx.beginPath(); ctx.arc(x, y, 8 * k, 0, 7); ctx.fill();
    ctx.fillStyle = "#1a1400"; ctx.font = `700 ${10 * k}px sans-serif`; ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("₹", x, y + 0.5); ctx.textBaseline = "alphabetic";
  }

  let last = performance.now();
  function frame(now) {
    if (!canvas.isConnected) return observer.disconnect(); // page changed: stop
    const dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (visible && !still) { clock += dt * 0.9; if (!drag) yaw = -0.35 + Math.sin(now / 4200) * 0.45; }
    if (visible) draw();
    requestAnimationFrame(frame);
  }
  const observer = new IntersectionObserver(([e]) => (visible = e.isIntersecting));
  observer.observe(canvas);
  canvas.onpointerdown = (e) => { drag = [e.clientX, e.clientY, yaw, pitch]; canvas.setPointerCapture(e.pointerId); };
  canvas.onpointermove = (e) => {
    if (!drag) return;
    yaw = drag[2] + (e.clientX - drag[0]) / 160;
    pitch = Math.max(-0.7, Math.min(0.7, drag[3] + (e.clientY - drag[1]) / 220));
  };
  canvas.onpointerup = canvas.onpointercancel = () => (drag = null);
  if (still) clock = 0.5;
  requestAnimationFrame(frame);
  return { toggle: () => (frozen = !frozen) };
}
