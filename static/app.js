const requestBox = document.querySelector("#request");
const errorBox = document.querySelector("#error");
const resultPanel = document.querySelector("#result-panel");
const categories = [];
let currentTicket = null;

async function api(path, body) {
  const options = body
    ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
    : {};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Something went wrong.");
  return data;
}

async function loadSamples() {
  const [sampleData, categoryData] = await Promise.all([
    api("/api/samples"),
    api("/api/categories"),
  ]);
  categories.push(...categoryData.categories);
  const list = document.querySelector("#samples");
  sampleData.tickets.forEach((ticket, index) => {
    const button = document.createElement("button");
    button.className = "sample-button";
    button.type = "button";
    const label = document.createElement("span");
    label.textContent = `Sample ${String(index + 1).padStart(2, "0")}`;
    button.append(label, document.createTextNode(ticket.text));
    button.addEventListener("click", () => {
      requestBox.value = ticket.text;
      updateCount();
      requestBox.focus();
    });
    list.append(button);
  });

  const select = document.querySelector("#override-category");
  categories.forEach((category) => {
    const option = document.createElement("option");
    option.value = category.id;
    option.textContent = `${category.label} — ${category.team}`;
    select.append(option);
  });
}

function updateCount() {
  document.querySelector("#char-count").textContent = `${requestBox.value.length} / 2000`;
}

function showError(message) {
  errorBox.textContent = message;
}

function showResult(ticket) {
  currentTicket = ticket;
  const result = ticket.result;
  const assigned = Boolean(result.category);
  resultPanel.hidden = false;
  document.querySelector("#result-title").textContent = assigned
    ? (result.status === "overridden" ? "Team updated" : "Request ready to route")
    : "A little more detail would help";
  const status = document.querySelector("#result-status");
  status.textContent = result.status === "overridden"
    ? "Manual override"
    : assigned ? `${Math.round(result.confidence * 100)}% confidence` : "Needs clarification";
  status.classList.toggle("waiting", !assigned);
  document.querySelector("#result-copy").textContent = assigned
    ? "Based on the request, this team looks like the best fit."
    : "We haven’t sent this to a team yet. A quick answer can help us get it right.";

  const routeCard = document.querySelector("#route-card");
  routeCard.replaceChildren();
  const route = document.createElement("div");
  const title = document.createElement("strong");
  const team = document.createElement("small");
  const evidence = document.createElement("div");
  title.textContent = assigned ? result.category.label : `Possible match: ${result.candidate || "not clear yet"}`;
  team.textContent = assigned ? result.category.team : "No team assigned";
  evidence.className = "route-evidence";
  evidence.textContent = result.status === "overridden"
    ? "Destination selected by staff"
    : result.evidence.length
      ? `Matched: ${result.evidence.join(", ")}`
      : "No matching details found";
  route.append(title, team);
  routeCard.append(route, evidence);

  const followUp = document.querySelector("#follow-up");
  followUp.hidden = assigned;
  document.querySelector("#prompt").textContent = result.prompt || "";
  document.querySelector("#clarification").value = "";

  const reference = document.querySelector("#reference");
  reference.hidden = !result.reference;
  reference.replaceChildren();
  if (result.reference) {
    const heading = document.createElement("strong");
    const text = document.createElement("p");
    heading.textContent = `Local reference · ${result.reference.title}`;
    text.textContent = result.reference.text;
    reference.append(heading, text);
  }
  resultPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

async function classify(text, ticketId = null) {
  showError("");
  const button = document.querySelector("#classify");
  button.disabled = true;
  try {
    const body = { text };
    if (ticketId) body.ticket_id = ticketId;
    const data = await api("/api/classify", body);
    showResult(data.ticket);
  } catch (error) {
    showError(error.message);
  } finally {
    button.disabled = false;
  }
}

document.querySelector("#classify").addEventListener("click", () => classify(requestBox.value));
requestBox.addEventListener("input", updateCount);

document.querySelector("#add-answer").addEventListener("click", () => {
  const answer = document.querySelector("#clarification").value.trim();
  if (!answer) {
    showError("Add a short answer before checking again.");
    return;
  }
  classify(`${currentTicket.text}\n${answer}`, currentTicket.id);
});

document.querySelector("#apply-override").addEventListener("click", async () => {
  showError("");
  if (!currentTicket) return;
  const categoryId = document.querySelector("#override-category").value;
  try {
    const data = await api("/api/override", {
      ticket_id: currentTicket.id,
      category_id: categoryId,
    });
    showResult(data.ticket);
  } catch (error) {
    showError(error.message);
  }
});

loadSamples().catch((error) => showError(`Could not load the demo: ${error.message}`));
