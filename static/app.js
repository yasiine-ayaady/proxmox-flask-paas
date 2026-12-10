const form = document.getElementById("deploy-form");
const message = document.getElementById("form-message");
const list = document.getElementById("deployments");
const total = document.getElementById("deployment-total");
const listCount = document.getElementById("list-count");
const navCount = document.getElementById("nav-count");
let renderedSignature = null;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function statusLabel(status) {
  return ({
    queued: "En attente",
    provisioning: "Création en cours",
    online: "En ligne",
    failed: "Échec",
    deleting: "Suppression",
    deleted: "Supprimé"
  })[status] || status;
}

async function showLogs(id, output) {
  output.textContent = "Chargement du journal…";
  try {
    const response = await fetch("/api/deployments/" + encodeURIComponent(id) + "/logs");
    const data = await response.json();
    output.textContent = data.logs || "Aucun journal pour le moment.";
  } catch {
    output.textContent = "Impossible de charger le journal.";
  }
}

function detail(label, value) {
  const line = element("span", null, "detail-item");
  line.append(element("span", label));
  line.append(element("strong", value || "—"));
  return line;
}

function renderDeployment(item) {
  const card = element("article", null, "deployment-card");
  const top = element("div", null, "deployment-top");
  const identity = element("div", null, "deployment-identity");
  identity.append(element("span", (item.name || "a").slice(0, 1), "app-mark"));

  const copy = element("div");
  copy.append(element("h3", item.name, "deployment-title"));
  copy.append(element("p", (item.framework || "Flask") + " · " + (item.repository_url || ""), "deployment-subtitle"));
  identity.append(copy);
  top.append(identity);
  top.append(element("span", statusLabel(item.status), "status status-" + item.status));
  card.append(top);

  const details = element("div", null, "deployment-details");
  details.append(detail("IP", item.ip));
  details.append(detail("VM", item.vm_id));
  details.append(detail("Branche", item.branch));
  card.append(details);

  const actions = element("div", null, "deployment-actions");
  if (item.url && item.status === "online") {
    const link = element("a", null, "external-link");
    link.href = item.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.append(element("span", "Ouvrir l’application"));
    const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    icon.setAttribute("viewBox", "0 0 24 24");
    icon.setAttribute("aria-hidden", "true");
    const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
    path.setAttribute("d", "M14 4h6v6m-1-5-9 9M18 13v6a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h6");
    icon.append(path);
    link.append(icon);
    actions.append(link);
  }

  const logs = element("details", null, "deployment-logs");
  logs.dataset.deploymentId = item.id;
  const summary = element("summary", "Voir les journaux");
  const output = element("pre", "");
  let loaded = false;
  logs.addEventListener("toggle", function () {
    if (logs.open && !loaded) {
      loaded = true;
      showLogs(item.id, output);
    }
  });
  logs.append(summary, output);
  actions.append(logs);

  if (item.error) actions.append(element("p", item.error, "deployment-error"));

  if (item.status === "online" || item.status === "failed") {
    const remove = element("button", "Supprimer", "delete-button");
    remove.type = "button";
    remove.addEventListener("click", async function () {
      if (!window.confirm("Supprimer cette application et sa VM Proxmox ?")) return;
      remove.disabled = true;
      try {
        const response = await fetch("/api/deployments/" + encodeURIComponent(item.id), { method: "DELETE" });
        const data = await response.json();
        if (!response.ok) message.textContent = data.error || "La suppression a échoué.";
        else message.textContent = "Suppression de la VM demandée.";
      } catch {
        message.textContent = "Impossible de contacter le backend Flask.";
      }
      refreshDeployments();
    });
    actions.append(remove);
  }

  card.append(actions);
  return card;
}

function renderEmptyState() {
  const empty = element("div", null, "empty-state");
  const iconWrap = element("span", null, "empty-icon");
  const icon = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  icon.setAttribute("viewBox", "0 0 24 24");
  icon.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", "M4 7.5 12 3l8 4.5v9L12 21l-8-4.5v-9ZM4.5 7.8 12 12l7.5-4.2M12 12v8.5");
  icon.append(path);
  iconWrap.append(icon);
  const copy = element("div", null, "empty-copy");
  copy.append(element("strong", "Aucune application pour le moment"));
  copy.append(element("p", "Votre premier déploiement apparaîtra ici."));
  empty.append(iconWrap, copy);
  return empty;
}

async function refreshDeployments() {
  try {
    const response = await fetch("/api/deployments");
    if (!response.ok) throw new Error("Chargement impossible");
    const items = await response.json();
    const signature = JSON.stringify(items);
    total.textContent = String(items.length);
    listCount.textContent = String(items.length);
    navCount.textContent = String(items.length);
    if (signature === renderedSignature && list.childElementCount > 0) return;
    renderedSignature = signature;
    list.replaceChildren();
    if (!items.length) {
      list.append(renderEmptyState());
      return;
    }
    items.forEach(function (item) { list.append(renderDeployment(item)); });
  } catch {
    renderedSignature = null;
    list.replaceChildren(element("div", "Impossible de charger les applications. Vérifiez que Flask est lancé.", "empty-state"));
  }
}

form.addEventListener("submit", async function (event) {
  event.preventDefault();
  message.textContent = "Envoi de la demande…";
  const button = form.querySelector("button[type=submit]");
  button.disabled = true;
  const payload = Object.fromEntries(new FormData(form).entries());
  payload.framework = "flask";
  try {
    const response = await fetch("/api/deploy", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) {
      message.textContent = [data.error, ...(data.details || [])].filter(Boolean).join(" ");
    } else {
      message.textContent = "Demande reçue. La VM est en cours de préparation.";
      form.reset();
      form.elements.branch.value = "main";
      form.elements.entrypoint.value = "app:app";
    }
    refreshDeployments();
  } catch {
    message.textContent = "Impossible de contacter le backend Flask.";
  } finally {
    button.disabled = false;
  }
});

refreshDeployments();
window.setInterval(refreshDeployments, 4000);
