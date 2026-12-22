const $ = (selector) => document.querySelector(selector);

const STATUS_EVERY_MS = 4000;
const POD_MEMORY_MS = 30000; // a pod that has not answered for this long drops off the page
const POD_COLOURS = ["#00bceb", "#f2a93b", "#8bd17c", "#d58be0", "#ff8f6b", "#c9d64b", "#7aa7ff", "#f07ca8"];

const podColour = new Map();
const podsSeen = { frontend: new Map(), payments_api: new Map(), authorizer: new Map() };
let knownIds = null;

// Requests ------------------------------------------------------------------

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`/api${path}`, {
      ...options,
      headers: { "Content-Type": "application/json", ...options.headers },
    });
  } catch {
    throw new Error("The web page cannot reach the cluster. Check your connection.");
  }
  sawPod("frontend", response.headers.get("X-Frontend-Pod"));
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `Request failed with status ${response.status}.`);
  return body;
}

// Pods ----------------------------------------------------------------------

const shortName = (pod) => pod.split("-").pop().slice(-5);

function sawPod(tier, pod) {
  if (!pod) return;
  if (!podColour.has(pod)) podColour.set(pod, POD_COLOURS[podColour.size % POD_COLOURS.length]);
  podsSeen[tier].set(pod, Date.now());
}

function podTag(pod) {
  const tag = document.createElement("span");
  if (!pod) {
    tag.textContent = "none";
    tag.className = "detail";
    return tag;
  }
  if (!podColour.has(pod)) podColour.set(pod, POD_COLOURS[podColour.size % POD_COLOURS.length]);
  tag.className = "pod";
  tag.style.setProperty("--pod", podColour.get(pod));
  tag.title = pod;
  tag.textContent = shortName(pod);
  return tag;
}

function drawStation(tier, up, text) {
  const station = $(`#station-${tier}`);
  station.classList.toggle("up", up);
  station.classList.toggle("down", !up);
  const seen = podsSeen[tier];
  if (seen) {
    for (const [pod, at] of seen) if (!up || Date.now() - at > POD_MEMORY_MS) seen.delete(pod);
    station.querySelector(".pods").replaceChildren(
      ...[...seen.keys()].map((pod) => {
        const item = document.createElement("li");
        item.append(podTag(pod));
        return item;
      }),
    );
    text ??= seen.size === 1 ? "1 pod answering" : `${seen.size} pods answering`;
  }
  station.querySelector(".state").textContent = text;
}

async function refreshStatus() {
  try {
    const status = await api("/status");
    sawPod("payments_api", status.payments_api.pod);
    sawPod("authorizer", status.authorizer.pod);
    drawStation("frontend", true);
    drawStation("payments_api", true);
    drawStation("authorizer", status.authorizer.ok, status.authorizer.ok ? undefined : "Not answering");
    drawStation("database", status.database.ok,
      status.database.ok ? `Version ${status.database.version.split(" ")[0]}` : "Not answering");
    if (status.database.ok) {
      const count = Number(status.database.payments);
      $("#ledger-count").textContent = `${count.toLocaleString("en")} stored in the database`;
    }
  } catch {
    drawStation("frontend", podsSeen.frontend.size > 0, podsSeen.frontend.size > 0 ? undefined : "Not answering");
    drawStation("payments_api", false, "Not answering");
    drawStation("authorizer", false, "Unknown while the API is down");
    drawStation("database", false, "Unknown while the API is down");
  }
}

/** Join the stations: frontend to API, then one branch each to authorizer and database. */
function drawLines() {
  const origin = $(".stations").getBoundingClientRect();
  const at = (tier) => {
    const station = $(`#station-${tier}`).getBoundingClientRect();
    const title = $(`#station-${tier} h2`).getBoundingClientRect();
    return {
      dot: station.left - origin.left + 12,
      end: title.right - origin.left + 14,
      y: title.top + title.height / 2 - origin.top,
    };
  };
  const [frontend, payApi, authorizer, database] = ["frontend", "payments_api", "authorizer", "database"].map(at);
  const stacked = Math.abs(frontend.dot - payApi.dot) < 1; // phone layout: one straight line down
  const branch = (to) => {
    const turn = to.dot - 44;
    return `M${payApi.end} ${payApi.y}H${turn}V${to.y}H${to.dot}`;
  };
  const down = (from, to) => `M${from.dot} ${from.y}V${to.y}`;
  $("#line-payments_api").setAttribute("d", stacked ? down(frontend, payApi) : `M${frontend.end} ${frontend.y}H${payApi.dot}`);
  $("#line-authorizer").setAttribute("d", stacked ? down(payApi, authorizer) : branch(authorizer));
  $("#line-database").setAttribute("d", stacked ? down(authorizer, database) : branch(database));
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Light the stations in the order the payment really passed through them. */
async function tracePath(payment) {
  const steps = ["frontend", "payments_api", payment.authorizer_pod && "authorizer", "database"].filter(Boolean);
  for (const tier of steps) {
    $(`#station-${tier}`).classList.add("lit");
    $(`#line-${tier}`)?.classList.add("lit");
    await wait(180);
  }
  await wait(900);
  document.querySelectorAll(".path .lit").forEach((part) => part.classList.remove("lit"));
}

// Ledger --------------------------------------------------------------------

const money = (amount, currency) =>
  new Intl.NumberFormat("en", { style: "currency", currency }).format(Number(amount));

const RESULT = {
  PENDING: "Waiting", APPROVED: "Approved", DECLINED: "Declined", CAPTURED: "Captured", REFUNDED: "Refunded",
};
const NEXT = { APPROVED: ["Capture", "capture"], CAPTURED: ["Refund", "refund"] };

function cell(content, className) {
  const td = document.createElement("td");
  if (className) td.className = className;
  td.append(content);
  return td;
}

function drawRow(payment) {
  const row = document.createElement("tr");
  row.classList.toggle("declined", payment.status === "DECLINED");
  row.classList.toggle("new", knownIds !== null && !knownIds.has(payment.id));

  const result = document.createElement("span");
  result.textContent = RESULT[payment.status];
  if (payment.status === "DECLINED") {
    const detail = document.createElement("span");
    detail.className = "detail";
    detail.textContent = `, ${payment.response_text.toLowerCase()}`;
    result.append(detail);
  }

  let next = "";
  if (NEXT[payment.status]) {
    const [label, action] = NEXT[payment.status];
    next = document.createElement("button");
    next.type = "button";
    next.className = "link-button";
    next.textContent = label;
    next.setAttribute("aria-label", `${label} ${money(payment.amount, payment.currency)} on card ending ${payment.card_last4}`);
    next.addEventListener("click", async () => {
      next.disabled = true;
      try {
        const updated = await api(`/payments/${payment.id}/${action}`, { method: "POST" });
        say(`${RESULT[updated.status]} ${money(updated.amount, updated.currency)}.`);
      } catch (error) {
        say(error.message, true);
      }
      await refreshLedger();
    });
  }

  row.append(
    cell(payment.response_code ?? "", "code"),
    cell(result),
    cell(`${payment.card_brand} ${payment.card_last4}`),
    cell(money(payment.amount, payment.currency), "num"),
    cell(podTag(payment.api_pod)),
    cell(podTag(payment.authorizer_pod)),
    cell(next),
  );
  return row;
}

async function refreshLedger() {
  try {
    const payments = await api("/payments?limit=25");
    $("#rows").replaceChildren(...payments.map(drawRow));
    $("#empty").hidden = payments.length > 0;
    knownIds = new Set(payments.map((payment) => payment.id));
  } catch (error) {
    if (knownIds === null) say(error.message, true);
  }
}

// Form ----------------------------------------------------------------------

function say(text, bad = false) {
  $("#message").textContent = text;
  $("#message").classList.toggle("bad", bad);
}

let cards = [];

async function loadCards() {
  try {
    cards = await api("/test-cards");
  } catch {
    $("#cards-hint").textContent = "Test cards load when the payments API answers.";
    setTimeout(loadCards, STATUS_EVERY_MS);
    return;
  }
  $("#cards-hint").remove();
  $("#cards").append(...cards.map((card, index) => {
    const label = document.createElement("label");
    label.className = "card-option";
    const input = document.createElement("input");
    Object.assign(input, { type: "radio", name: "card", value: card.token, checked: index === 0 });
    const name = document.createElement("span");
    name.textContent = `${card.brand} ${card.last4}`;
    const expected = document.createElement("span");
    expected.className = "expected";
    expected.textContent = card.expected;
    label.append(input, name, expected);
    return label;
  }));
}

function updatePayButton() {
  const amount = Number($("#amount").value);
  $("#pay-button").textContent = amount > 0 ? `Pay ${money(amount, $("#currency").value)}` : "Pay";
}

/** A new key per payment, so a retried request is never charged twice. */
const newKey = () =>
  Array.from(crypto.getRandomValues(new Uint8Array(16)), (byte) => byte.toString(16).padStart(2, "0")).join("");

async function pay(cardToken, amount, currency) {
  const payment = await api("/payments", {
    method: "POST",
    headers: { "Idempotency-Key": newKey() },
    body: JSON.stringify({ card_token: cardToken, amount, currency }),
  });
  sawPod("payments_api", payment.api_pod);
  sawPod("authorizer", payment.authorizer_pod);
  return payment;
}

function busy(isBusy) {
  $("#pay-button").disabled = isBusy;
  $("#burst-button").disabled = isBusy;
}

$("#pay-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const card = document.querySelector("input[name=card]:checked");
  if (!card) return;
  busy(true);
  try {
    const payment = await pay(card.value, $("#amount").value, $("#currency").value);
    const total = money(payment.amount, payment.currency);
    if (payment.status === "APPROVED") say(`Approved ${total}. Authorisation code ${payment.auth_code}.`);
    else say(`Declined ${total}. ${payment.response_text}, code ${payment.response_code}.`, true);
    tracePath(payment);
  } catch (error) {
    say(error.message, true);
  }
  busy(false);
  await refreshLedger();
  refreshStatus();
});

$("#burst-button").addEventListener("click", async () => {
  busy(true);
  const currency = $("#currency").value;
  let approved = 0;
  let failed = 0;
  for (let sent = 1; sent <= 20; sent += 1) {
    const card = cards[Math.floor(Math.random() * cards.length)];
    const amount = (5 + Math.random() * 495).toFixed(2);
    try {
      const payment = await pay(card.token, amount, currency);
      if (payment.status === "APPROVED") approved += 1;
    } catch {
      failed += 1;
    }
    say(`Sent ${sent} of 20.`);
    if (sent % 5 === 0) await Promise.all([refreshLedger(), refreshStatus()]);
  }
  const lost = failed ? ` ${failed} got no answer.` : "";
  say(`Sent 20 payments, ${approved} approved.${lost}`, failed > 0);
  busy(false);
});

$("#amount").addEventListener("input", updatePayButton);
$("#currency").addEventListener("change", updatePayButton);

new ResizeObserver(drawLines).observe($(".stations"));
document.fonts.ready.then(drawLines);
updatePayButton();
loadCards();
refreshLedger();
refreshStatus();
setInterval(refreshStatus, STATUS_EVERY_MS);
setInterval(refreshLedger, STATUS_EVERY_MS);
