// Signing in and creating an account are two separate pages.
import { api, h, session } from "./ui.js";

const RULE = "3 to 24 letters, digits or underscores, with no spaces";

export function signInPage(view, done, registering) {
  const error = h("p", { class: "bad", role: "alert" });
  const username = h("input", { name: "username", autocomplete: "username", required: true, pattern: "[A-Za-z0-9_]{3,24}", title: RULE });
  const secret = (name, autocomplete) => h("input", { name, type: "password", autocomplete, required: true, maxlength: 128 });
  const password = secret("password", registering ? "new-password" : "current-password");
  const again = secret("again", "new-password");

  const enter = async (path, body) => {
    error.textContent = "";
    try {
      Object.assign(session, await api(path, body));
      done();
    } catch (e) {
      error.textContent = e.status === 409 ? "That username is already taken. Sign in with it, or choose another."
        : e.status === 422 ? `Use ${RULE} for the username.` : e.message;
    }
  };
  const submit = (e) => {
    e.preventDefault();
    const body = { username: username.value, password: password.value };
    if (!registering) return enter("/api/auth/login", body);
    if (password.value.length < 10) return (error.textContent = `A password needs at least 10 characters. This one has ${password.value.length}.`);
    if (password.value !== again.value) return (error.textContent = "The two passwords do not match.");
    enter("/api/auth/register", body);
  };

  const form = h("form", { onsubmit: submit },
    h("label", {}, "Username", username),
    h("label", {}, "Password", password),
    registering ? h("label", {}, "Type the password again", again) : null,
    error,
    h("p", { class: "note" }, "Just looking around? ",
      h("button", { type: "button", class: "plain", onclick: () => enter("/api/auth/guest", {}) }, "Continue as guest")),
    h("div", { class: "actions" },
      h("a", { class: "button plain", href: registering ? "#signin" : "#register" }, registering ? "Sign in instead" : "Create account"),
      h("button", { class: "primary", type: "submit" }, registering ? "Create account" : "Sign in")));

  view.replaceChildren(h("div", { class: "signin card" },
    h("div", {},
      h("span", { class: "mark", "aria-hidden": "true" }),
      h("h1", {}, registering ? "Create an account" : "Sign in"),
      h("p", { class: "sub" }, registering ? "Your decisions are saved under this name." : "Use your MuleTrace account")),
    form));
}
