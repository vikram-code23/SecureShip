
const API = "/api/admin";

let csrfToken = "";
let currentMessages = [];
let selectedMessage = null;
let activeView = "overview";
let refreshTimer = null;

const $ = (id) => document.getElementById(id);

async function apiRequest(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    ...(options.headers || {})
  };

  if (csrfToken && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = csrfToken;
  }

  const response = await fetch(API + path, {
    ...options,
    headers,
    credentials: "same-origin"
  });

  let data = {};
  try {
    data = await response.json();
  } catch {
    data = {};
  }

  if (!response.ok) {
    throw new Error(data.error || data.message || `Request failed (${response.status})`);
  }

  return data;
}

function showDashboard() {
  $("login-section").classList.add("hidden");
  $("dashboard-section").classList.remove("hidden");
}

function showLogin() {
  $("dashboard-section").classList.add("hidden");
  $("login-section").classList.remove("hidden");
  $("password").value = "";
  if (refreshTimer) clearInterval(refreshTimer);
}

function showFeedback(message, isError = false) {
  const element = $("detail-feedback");
  element.textContent = message;
  element.style.color = isError ? "#d94b59" : "#159b70";
}

function safeDate(value) {
  if (!value) return "Date unavailable";

  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";

  return date.toLocaleString([], {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit"
  });
}

function statusLabel(status) {
  const labels = {
    new: "New",
    in_progress: "In progress",
    completed: "Completed"
  };

  return labels[status] || status || "Unknown";
}

function getMessages(data) {
  if (Array.isArray(data)) return data;
  if (Array.isArray(data.messages)) return data.messages;
  if (Array.isArray(data.data)) return data.data;
  return [];
}

function renderMessageList(container, messages) {
  container.replaceChildren();

  if (!messages.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No enquiries found.";
    container.appendChild(empty);
    return;
  }

  messages.forEach((message) => {
    const card = document.createElement("article");
    card.className = "message-card";
    card.tabIndex = 0;
    card.setAttribute("role", "button");
    card.setAttribute("aria-label", `Open enquiry from ${message.name || "customer"}`);

    const avatar = document.createElement("div");
    avatar.className = "message-avatar";
    avatar.textContent = (message.name || "C").trim().charAt(0).toUpperCase();

    const info = document.createElement("div");
    info.className = "message-info";

    const name = document.createElement("strong");
    name.textContent = message.name || "Unknown customer";

    const subject = document.createElement("p");
    subject.textContent = message.subject || message.message || "Customer enquiry";

    info.append(name, subject);

    const meta = document.createElement("div");
    meta.className = "message-meta";

    const date = document.createElement("small");
    date.textContent = safeDate(message.created_at);

    const badge = document.createElement("span");
    badge.className = `status-badge status-${message.status || "new"}`;
    badge.textContent = statusLabel(message.status);

    meta.append(date, badge);
    card.append(avatar, info, meta);

    const open = () => openMessage(message);

    card.addEventListener("click", open);
    card.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        open();
      }
    });

    container.appendChild(card);
  });
}

async function loadSummary() {
  const data = await apiRequest("/summary");

  $("total-count").textContent =
    data.total ?? data.total_count ?? data.total_messages ?? 0;

  $("new-count").textContent =
    data.new ?? data.new_count ?? data.new_messages ?? 0;

  $("progress-count").textContent =
    data.in_progress ?? data.progress_count ?? data.in_progress_count ?? 0;

  $("resolved-count").textContent =
    data.completed ?? data.resolved_count ?? data.completed_count ?? 0;
}

async function loadMessages() {
  const data = await apiRequest("/messages");
  currentMessages = getMessages(data);

  renderMessageList($("message-list"), filteredMessages());

  renderMessageList(
    $("overview-messages"),
    [...currentMessages]
      .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
      .slice(0, 5)
  );

  renderMessageList(
    $("progress-list"),
    currentMessages.filter((m) => m.status === "in_progress")
  );

  renderMessageList(
    $("completed-list"),
    currentMessages.filter((m) => m.status === "completed")
  );
}

function filteredMessages() {
  const query = $("search-input").value.trim().toLowerCase();
  const status = $("status-filter").value;

  return currentMessages.filter((message) => {
    const matchesStatus = status === "all" || message.status === status;

    const searchable = [
      message.name,
      message.email,
      message.subject,
      message.message
    ].join(" ").toLowerCase();

    return matchesStatus && searchable.includes(query);
  });
}

async function refreshDashboard() {
  try {
    await Promise.all([loadSummary(), loadMessages()]);
  } catch (error) {
    console.error("Dashboard refresh failed:", error);
  }
}

function openMessage(message) {
  selectedMessage = message;

  $("detail-subject").textContent = message.subject || "Customer enquiry";
  $("detail-name").textContent = message.name || "Unknown";
  $("detail-email").textContent = message.email || "Not provided";
  $("detail-date").textContent = safeDate(message.created_at);
  $("detail-message").textContent = message.message || "No message content.";
  $("detail-status").value = message.status || "new";

  showFeedback("");

  document.querySelectorAll(".view-section").forEach((section) => {
    section.classList.add("hidden");
  });

  $("message-detail").classList.remove("hidden");
}

function closeMessage() {
  selectedMessage = null;
  $("message-detail").classList.add("hidden");
  showView(activeView);
}

function showView(view) {
  activeView = view;

  $("message-detail").classList.add("hidden");

  document.querySelectorAll(".view-section").forEach((section) => {
    section.classList.add("hidden");
  });

  const section = $(view + "-view");
  if (section) section.classList.remove("hidden");

  document.querySelectorAll(".nav-item").forEach((item) => {
    item.classList.toggle("active", item.dataset.view === view);
  });

  const titles = {
    overview: "Overview",
    inbox: "Customer Inbox",
    progress: "In Progress",
    completed: "Completed"
  };

  $("page-title").textContent = titles[view] || "Dashboard";
}

async function saveStatus() {
  if (!selectedMessage) return;

  const status = $("detail-status").value;
  const button = $("save-status-button");

  button.disabled = true;
  button.textContent = "Saving...";

  try {
    await apiRequest(`/messages/${encodeURIComponent(selectedMessage.id)}`, {
      method: "PATCH",
      body: JSON.stringify({ status })
    });

    showFeedback("Enquiry status updated successfully.");

    selectedMessage.status = status;

    await refreshDashboard();

    setTimeout(() => {
      if (selectedMessage) closeMessage();
    }, 700);

  } catch (error) {
    showFeedback(error.message || "Unable to update status.", true);
  } finally {
    button.disabled = false;
    button.textContent = "Save status";
  }
}

async function login(event) {
  event.preventDefault();

  const button = $("login-button");
  const errorElement = $("login-error");

  errorElement.textContent = "";
  button.disabled = true;
  button.textContent = "Signing in...";

  try {
    const data = await apiRequest("/login", {
      method: "POST",
      body: JSON.stringify({
        username: $("username").value.trim(),
        password: $("password").value
      })
    });

    csrfToken = data.csrf_token || data.csrfToken || "";

    if (!csrfToken) {
      const session = await apiRequest("/session");
      csrfToken = session.csrf_token || session.csrfToken || "";
    }

    showDashboard();
    showView("overview");

    await refreshDashboard();

    if (refreshTimer) clearInterval(refreshTimer);
    refreshTimer = setInterval(refreshDashboard, 30000);

  } catch (error) {
    errorElement.textContent = error.message || "Login failed. Please try again.";
  } finally {
    button.disabled = false;
    button.textContent = "Sign in";
  }
}

async function logout() {
  try {
    await apiRequest("/logout", {
      method: "POST",
      body: JSON.stringify({})
    });
  } catch (error) {
    console.error("Logout request failed:", error);
  } finally {
    csrfToken = "";
    currentMessages = [];
    selectedMessage = null;
    showLogin();
  }
}

async function checkSession() {
  try {
    const data = await apiRequest("/session");

    const authenticated =
      data.authenticated === true ||
      data.logged_in === true ||
      data.loggedIn === true;

    if (!authenticated) {
      showLogin();
      return;
    }

    csrfToken = data.csrf_token || data.csrfToken || "";

    showDashboard();
    showView("overview");

    await refreshDashboard();

    if (refreshTimer) clearInterval(refreshTimer);
    refreshTimer = setInterval(refreshDashboard, 30000);

  } catch {
    showLogin();
  }
}

/* Event listeners */

$("login-form").addEventListener("submit", login);
$("logout-button").addEventListener("click", logout);
$("save-status-button").addEventListener("click", saveStatus);
$("close-detail-button").addEventListener("click", closeMessage);

$("refresh-button").addEventListener("click", refreshDashboard);

$("search-input").addEventListener("input", () => {
  renderMessageList($("message-list"), filteredMessages());
});

$("status-filter").addEventListener("change", () => {
  renderMessageList($("message-list"), filteredMessages());
});

document.querySelectorAll("[data-view]").forEach((item) => {
  item.addEventListener("click", (event) => {
    event.preventDefault();
    showView(item.dataset.view);
  });
});

checkSession();
