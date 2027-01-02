import { homePage } from "./home.js";
import { alertsPage } from "./alerts.js";
import { casePage } from "./case.js";
import { stressPage, resetStress } from "./stress.js";
import { modelPage } from "./model.js";
import { securityPage } from "./security.js";
import { signInPage } from "./signin.js";
import { ringPage } from "./ring.js";
import { api, h, session } from "./ui.js";

const PAGES = { home: homePage, alerts: alertsPage, case: casePage, ring: ringPage, stress: stressPage, model: modelPage, security: securityPage };
const view = document.querySelector("#view");
const who = document.querySelector("#who");

function showUser() {
  document.body.classList.toggle("signed-out", !session.name);
  who.replaceChildren(...(session.name ? [h("span", {}, session.name), h("button", { onclick: signOut }, "Sign out")] : []));
}

async function signOut() {
  await api("/api/auth/logout", {}).catch(() => {}); // an expired session is already signed out
  forget();
  if (location.hash === "#home") route();
  else location.hash = "home";
}

function forget() {
  Object.assign(session, { name: null, role: null, csrf: "" });
  resetStress();
  showUser();
}

function signedIn() {
  showUser();
  if (location.hash === "#home") route();
  else location.hash = "home";
}

async function route() {
  const [name, id] = (location.hash.slice(1) || "home").split("/");
  const page = PAGES[name] ? name : "home";
  document.querySelectorAll("nav [data-page]").forEach((a) => a.classList.toggle("active", a.dataset.page === (page === "case" || page === "ring" ? "alerts" : page)));
  const slot = h("div");  // a slow page cannot overwrite the one opened after it
  view.replaceChildren(slot);
  window.scrollTo(0, 0);
  if (!session.name) return signInPage(slot, signedIn, name === "register");
  try {
    await PAGES[page](slot, id && decodeURIComponent(id));
  } catch (error) {
    if (error.status === 401) { forget(); return route(); }
    slot.replaceChildren(h("div", { class: "card" }, `Could not load this page. ${error.message}. `, h("a", { href: "#alerts" }, "Go to alerts")));
  }
}

const toggle = document.querySelector("#theme");
const root = document.documentElement;
toggle.setAttribute("aria-checked", String(root.dataset.theme === "dark"));
toggle.onclick = () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  toggle.setAttribute("aria-checked", String(root.dataset.theme === "dark"));
  try { localStorage.setItem("theme", root.dataset.theme); } catch { /* private window */ }
};

window.onhashchange = route;
api("/api/auth/me").then((me) => Object.assign(session, me)).catch(() => {}).finally(() => { showUser(); route(); });