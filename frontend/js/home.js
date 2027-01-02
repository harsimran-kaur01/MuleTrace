import { api, h, pct } from "./ui.js";
import { moneyScene } from "./scene.js";

const QUIZ = [
  ["A student gets Rs 60,000 from a stranger and sends Rs 58,000 to three new people within ten minutes.", true, "Money from a stranger that leaves almost at once, to new people, is the classic mule pattern."],
  ["A shopkeeper receives many small payments all day and pays one supplier every evening.", false, "Money goes out quickly, but to a supplier paid regularly. That is ordinary business."],
  ["An employee gets a salary, then pays rent and shops at the usual places.", false, "A large credit followed by familiar payments is a normal payday."],
  ["An account opened last week receives money from a stranger and forwards it to another new account.", true, "A brand new account that only passes money along is a strong warning sign."],
  ["Someone offers Rs 3,000 to let money pass through your account, and you agree.", true, "That is being recruited as a mule. It can get your account frozen and lead to legal trouble."],
];

function quiz() {
  let i = 0, score = 0;
  const box = h("div", { "aria-live": "polite" });
  function ask() {
    const [story, isMule, why] = QUIZ[i];
    const answer = (guess) => {
      const right = guess === isMule;
      score += right;
      box.querySelectorAll("button").forEach((b) => (b.disabled = true));
      box.append(h("p", { class: right ? "verdict good" : "verdict bad" }, right ? "Correct. " : "Not quite. ", why),
        h("button", { class: "primary", onclick: () => { i += 1; i < QUIZ.length ? ask() : finish(); } }, i + 1 < QUIZ.length ? "Next story" : "See my score"));
    };
    box.replaceChildren(h("p", { class: "note" }, `Story ${i + 1} of ${QUIZ.length}`), h("p", { class: "story" }, story),
      h("div", { class: "row" }, h("button", { onclick: () => answer(true) }, "Looks like a mule"), h("button", { onclick: () => answer(false) }, "Looks normal")));
  }
  function finish() {
    box.replaceChildren(h("p", { class: "story" }, `You got ${score} of ${QUIZ.length}.`),
      h("div", { class: "row" }, h("button", { onclick: () => { i = score = 0; ask(); } }, "Play again"), h("a", { class: "button primary", href: "#alerts" }, "Investigate real cases")));
  }
  ask();
  return box;
}

const coin = (name) => h("div", { class: `coin ${name}`, "aria-hidden": "true" },
  [0, 1, 2, 3, 4].map((i) => h("i", { style: `transform:translateZ(${i * 2 - 5}px)` })), h("i", { style: "transform:translateZ(6px)" }, "₹"));
const payCard = (name, holder, tail) => h("figure", { class: `pay ${name}` }, h("div", { class: "chip" }), h("b", {}, `•••• ${tail}`), h("span", {}, holder));

export function homePage(view) {
  const front = payCard("c", "Mule account", "4821");
  const tilt = h("div", { class: "tilt" }, payCard("a", "Victim", "1093"), payCard("b", "Next mule", "7754"), front, coin("one"), coin("two"));
  const hold = h("button", { class: "button", "aria-pressed": "false", onclick: () => {
    const on = front.classList.toggle("frozen");
    hold.setAttribute("aria-pressed", String(on));
    hold.textContent = on ? "Unfreeze the card" : "Freeze the mule";
    front.querySelector("span").textContent = on ? "Frozen" : "Mule account";
  } }, "Freeze the mule");
  const stage = h("div", { class: "stage", "aria-hidden": "true" }, tilt);
  const hero = h("section", { class: "hero plum", onpointermove: (e) => {
    const box = hero.getBoundingClientRect();
    tilt.style.setProperty("--ry", `${-18 + ((e.clientX - box.left) / box.width - 0.5) * 30}deg`);
    tilt.style.setProperty("--rx", `${8 - ((e.clientY - box.top) / box.height - 0.5) * 22}deg`);
  } },
    h("div", {},
      h("h1", {}, "Stolen money moves in minutes"),
      h("p", { class: "lead" }, "Scammers pass it through other people's accounts. MuleTrace spots those accounts, shows the trail and lets you freeze them."),
      h("div", { class: "row" }, h("a", { class: "button primary", href: "#alerts" }, "Investigate alerts"), h("a", { class: "button", href: "#stress" }, "Play the scammer"), hold)),
    stage);

  const band = h("section", { class: "band" });
  const canvas = h("canvas", { role: "img", "aria-label": "Stolen money moving from a victim through mule accounts to a cash-out. Drag to rotate." });
  const block = h("button", { "aria-pressed": "false" }, "Freeze the first mule");
  view.replaceChildren(hero, band,
    h("div", { class: "bento" },
      h("div", { class: "card netbox plum w4" }, h("h2", {}, "Follow the money"), h("p", { class: "note" }, "Drag to look around, then freeze the first mule and watch the money stop."), canvas, block),
      h("div", { class: "card w2" }, h("h2", {}, "How it gets away"), h("ol", { class: "steps" },
        h("li", {}, h("span", {}, h("b", {}, "Someone is tricked"), "A fake call or job offer gets them to pay.")),
        h("li", {}, h("span", {}, h("b", {}, "A mule receives it"), "An ordinary account, often rented.")),
        h("li", {}, h("span", {}, h("b", {}, "It splits and hops"), "Through more accounts, in pieces.")),
        h("li", {}, h("span", {}, h("b", {}, "It is cashed out"), "Now very hard to recover.")))),
      h("div", { class: "card w4" }, h("h2", {}, "Can you spot the mule?"), quiz()),
      h("div", { class: "card apricot w2" }, h("h2", {}, "Lost money to a scam?"), h("p", {}, "In India, call the cyber crime helpline on 1930 straight away, or report it online. The sooner you call, the better the chance of holding the money."),
        h("p", {}, "Never let anyone move money through your account."),
        h("div", { class: "row" }, h("a", { class: "button", href: "tel:1930" }, "Call helpline 1930"), h("a", { class: "button", href: "https://cybercrime.gov.in", rel: "noopener", target: "_blank" }, "cybercrime.gov.in")),
        h("p", { class: "note" }, "On a computer, dial 1930 from your phone."))));

  const scene = moneyScene(canvas);
  block.onclick = () => {
    const on = scene.toggle();
    block.setAttribute("aria-pressed", String(on));
    block.textContent = on ? "Release the money" : "Freeze the first mule";
  };
  api("/api/model/report").then(({ models, test }) => {
    const used = Object.entries(models).find(([name]) => name.includes("used in the app"))?.[1];
    const rules = models["Five hand-written rules"];
    if (!used || !rules) return;
    const stat = (value, label) => h("div", {}, h("span", { class: "huge" }, value), h("span", {}, label));
    band.replaceChildren(stat(pct(used.recall), "of fraud payments caught on scam tactics the model never saw"),
      stat(pct(rules.recall), "caught by five hand-written rules on the same test"),
      stat("0.5%", "of honest payments flagged at that setting"),
      stat(test.payments.toLocaleString("en-IN"), "simulated payments in each test set"));
  }).catch(() => {});
}