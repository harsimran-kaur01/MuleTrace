// Six attacks anyone can try, explained without jargon.
import { api, h, session, table } from "./ui.js";

const PROTECTIONS = [
  ["Tricking the database", "Whatever you type is treated as plain words, never as a command.", "SQL injection"],
  ["Spy code in the page", "Only MuleTrace's own code is allowed to run.", "Cross-site scripting"],
  ["Another website acting as you", "Every change needs a secret pass that only your own page has.", "Request forgery (CSRF)"],
  ["Stolen passwords", "Passwords are scrambled before saving, so nobody can read them.", "scrypt hashing"],
  ["Guessing passwords", "Five wrong tries and you must wait 15 minutes.", "Brute-force lockout"],
  ["Someone reusing your sign-in", "It is hidden from page code, ends after 8 hours and dies when you sign out.", "Session security"],
  ["Looking at other people's work", "Each person sees only their own decisions.", "Access control"],
  ["Rewriting past decisions", "Each decision is sealed, so any change shows up.", "Signed audit log"],
  ["Teaching the detector wrong things", "A retrained detector that does worse is refused.", "Data poisoning"],
  ["Overloading the site", "Too many or too large requests are turned away.", "Rate and size limits"],
];

/** Send a real hostile request and keep exactly what the server said. */
async function send(url, body, headers = {}) {
  const res = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body) });
  const data = await res.json().catch(() => ({}));
  return { status: res.status, reply: `POST ${url}\n${res.status} ${JSON.stringify(data)}` };
}
const WAIT = "Too many attempts, so the site is ignoring you for a while.";

const ATTACKS = [
  {
    title: "Tricking the password box",
    story: "A hacker types a piece of database code instead of a password, hoping the site will obey it and let them in as the admin.",
    button: "Try the trick",
    async run() {
      const r = await send("/api/auth/login", { username: "admin", password: "' OR 1=1 --" });
      const me = await api("/api/auth/me");
      const blocked = r.status !== 200 && me.name === session.name;
      return { ...r, blocked, why: r.status === 429 ? WAIT : "The code was treated as just another wrong password. It did not sign anyone in." };
    },
  },
  {
    title: "Another website pretending to be you",
    story: "While you are signed in here, a bad website quietly tells MuleTrace to erase your decisions, as if you had asked.",
    button: "Send the fake order",
    async run() {
      const before = (await api("/api/model")).decisions;
      const r = await send("/api/model/reset", {});
      const after = (await api("/api/model")).decisions;
      return { ...r, blocked: r.status === 403 && before === after,
        why: `Your own page carries a secret pass that the other website does not have. You had ${before} saved decision(s) before and ${after} after.` };
    },
  },
  {
    title: "Changing how fraud is caught",
    story: "An ordinary user tries to swap the fraud detector, which would affect everybody who uses the site.",
    button: "Try to swap it",
    async run() {
      const r = await send("/api/model/promote", {}, { "X-CSRF-Token": session.csrf });
      if (session.role === "admin") return { ...r, blocked: true, label: "Allowed, because you are the admin",
        why: "The admin is meant to be able to do this. Sign out and continue as a guest to see it refused." };
      return { ...r, blocked: r.status === 403, why: "Only the admin may do this, and you are not the admin." };
    },
  },
  {
    title: "Flooding the site with junk",
    story: "Someone sends a huge pile of rubbish to slow the site down for everyone else.",
    button: "Send the junk",
    async run() {
      const r = await send("/api/model/train", { pad: "x".repeat(20000) }, { "X-CSRF-Token": session.csrf });
      return { ...r, blocked: r.status === 413 || r.status === 429, why: r.status === 429 ? WAIT : "The site saw it was too big and threw it away without reading it." };
    },
  },
  {
    title: "Slipping spy code into the page",
    story: "An attacker adds their own program to this page, to read what you see or press buttons for you.",
    button: "Add the spy code",
    async run() {
      delete document.documentElement.dataset.hacked;
      const script = document.createElement("script");
      script.textContent = "document.documentElement.dataset.hacked = 'yes'";
      document.body.append(script);
      script.remove();
      const ran = document.documentElement.dataset.hacked === "yes";
      return { blocked: !ran, why: ran ? "The spy code ran." : "Your browser was told to run only MuleTrace's own code, so the spy code never started.",
        reply: "Rule sent by the server: script-src 'self'" };
    },
  },
];

function attackCard({ title, story, button, run }) {
  const result = h("div", { class: "result", role: "status" });
  return h("div", { class: "card attack" }, h("h2", {}, title), h("p", {}, story),
    h("button", { onclick: async (e) => {
      e.target.disabled = true;
      try {
        const r = await run();
        result.replaceChildren(h("p", { class: `verdict-line ${r.blocked ? "good" : "bad"}` }, r.label || (r.blocked ? "Stopped" : "It got through")),
          h("p", {}, r.why), h("details", {}, h("summary", {}, "Technical details"), h("pre", {}, r.reply)));
      } catch (error) { result.replaceChildren(h("p", { class: "bad" }, error.message)); }
      e.target.disabled = false;
    } }, button), result);
}

export async function securityPage(view) {
  const audit = h("p", { role: "status" });
  const check = async () => {
    const r = await api("/api/security/audit");
    audit.className = r.intact ? "good" : "bad";
    audit.textContent = !r.intact ? `Warning: decision number ${r.broken_at} was changed after it was saved.`
      : r.entries === 0 ? "There are no saved decisions yet. Freeze or release an account, then check again."
      : `All ${r.entries} saved decision(s) are exactly as they were made.`;
  };
  view.replaceChildren(h("h1", {}, "Security"),
    h("p", { class: "sub" }, "These buttons really attack this website from your browser. Press one to see what happens. Your saved work stays safe."),
    h("div", { class: "two" }, ATTACKS.map(attackCard),
      h("div", { class: "card attack" }, h("h2", {}, "Secretly changing past decisions"),
        h("p", {}, "Someone with access to the database edits an old decision, say from freeze to release, to cover their tracks."),
        h("button", { onclick: check }, "Check the records"), audit)),
    h("div", { class: "card scroll", style: "margin-top:16px" }, h("h2", {}, "Everything that protects you"),
      table(["Danger", "What stops it", "Technical name"], PROTECTIONS.map((row) => h("tr", {}, row.map((cell) => h("td", {}, cell)))))));
}
