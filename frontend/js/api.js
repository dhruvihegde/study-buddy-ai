// ============================================================
//   FILE: frontend/js/api.js
//   All calls to the FastAPI backend
// ============================================================

function resolveApiBase() {
  if (typeof window === "undefined") return "http://127.0.0.1:8000";
  const { protocol, port, pathname } = window.location;
  if (protocol === "file:") return "http://127.0.0.1:8000";
  const p = pathname || "";
  if (p.startsWith("/app") && (port === "8000" || port === "")) {
    return "";
  }
  return "http://127.0.0.1:8000";
}

const API_BASE = resolveApiBase();

// ── Get stored token ────────────────────────────────────────
function getToken() {
  return localStorage.getItem("token");
}

// ── Auth headers ────────────────────────────────────────────
function authHeaders() {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${getToken()}`,
  };
}

/** Authenticated fetch: redirects to login on 401 */
async function authedFetch(path, options = {}) {
  const url = path.startsWith("http") ? path : `${API_BASE}${path}`;
  const res = await fetch(url, {
    ...options,
    headers: { ...authHeaders(), ...options.headers },
  });
  if (res.status === 401) {
    if (typeof showToast === "function") {
      showToast("Session expired. Please login again.", "error");
    }
    logout();
    return null;
  }
  return res;
}

// ── Toast helper ─────────────────────────────────────────────
function showToast(message, type = "info") {
  let container = document.getElementById("toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "toast-container";
    container.className = "toast-container";
    document.body.appendChild(container);
  }

  const toast = document.createElement("div");
  toast.className = `toast toast-${type}`;
  toast.textContent = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.style.opacity = "0";
    toast.style.transform = "translateX(40px)";
    toast.style.transition = "all 0.3s ease";
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

// ════════════════════════════════════════════════════════════
//  AUTH
// ════════════════════════════════════════════════════════════

async function registerStudent(data) {
  const res = await fetch(`${API_BASE}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  return res.json();
}

async function loginStudent(username, password) {
  const form = new URLSearchParams();
  form.append("username", username);
  form.append("password", password);

  const res = await fetch(`${API_BASE}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: form,
  });
  return res.json();
}

async function getMyProfile() {
  const res = await authedFetch("/auth/me", { method: "GET" });
  if (!res) return {};
  return res.json();
}

// ════════════════════════════════════════════════════════════
//  AI CHAT (Gemini)
// ════════════════════════════════════════════════════════════

async function askChat(question, subject = "General", language = "en") {
  const res = await authedFetch("/chat/ask", {
    method: "POST",
    body: JSON.stringify({ question, subject, language }),
  });
  if (!res) return null;
  const data = await res.json();
  if (!res.ok) {
    const msg =
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail.map((d) => d.msg || d).join(", ")
          : "Could not get an answer.";
    throw new Error(msg);
  }
  return data;
}

// ════════════════════════════════════════════════════════════
//  QUIZ
// ════════════════════════════════════════════════════════════

async function generateQuiz(
  subject,
  topic,
  num_questions,
  language,
  difficulty,
) {
  const res = await authedFetch("/quiz/generate", {
    method: "POST",
    body: JSON.stringify({
      subject,
      topic,
      num_questions,
      language,
      difficulty,
    }),
  });
  if (!res) return { questions: [] };
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    let msg = "Could not generate quiz.";
    if (typeof data.detail === "string") msg = data.detail;
    else if (Array.isArray(data.detail))
      msg = data.detail.map((d) => d.msg || String(d)).join(", ");
    return { questions: [], detail: msg };
  }
  return data;
}

async function submitScore(subject, score, total) {
  const res = await authedFetch("/quiz/submit-score", {
    method: "POST",
    body: JSON.stringify({ subject, score, total }),
  });
  if (!res) return {};
  return res.json();
}

// ════════════════════════════════════════════════════════════
//  PROGRESS
// ════════════════════════════════════════════════════════════

async function getProgress() {
  const res = await authedFetch("/progress", { method: "GET" });
  if (!res) return {};
  return res.json();
}

async function getWeakAreas() {
  const res = await authedFetch("/progress/weak-areas", { method: "GET" });
  if (!res) return {};
  return res.json();
}

async function getStrongAreas() {
  const res = await authedFetch("/progress/strong-areas", { method: "GET" });
  if (!res) return {};
  return res.json();
}

async function getSummary() {
  const res = await authedFetch("/progress/summary", { method: "GET" });
  if (!res) return {};
  return res.json();
}

async function getChatHistory() {
  const res = await authedFetch("/chat/history", { method: "GET" });
  if (!res) return [];
  return res.json();
}

async function clearChatHistory() {
  const res = await authedFetch("/chat/history", { method: "DELETE" });
  if (!res) return {};
  return res.json();
}

// ════════════════════════════════════════════════════════════
//  INFO
// ════════════════════════════════════════════════════════════

async function getLanguages() {
  const res = await fetch(`${API_BASE}/info/languages`);
  return res.json();
}

async function getSubjects(studentClass = 5) {
  const res = await fetch(
    `${API_BASE}/info/subjects?student_class=${studentClass}`,
  );
  return res.json();
}

// ════════════════════════════════════════════════════════════
//  TRANSLATION (no auth)
// ════════════════════════════════════════════════════════════

async function translateLine(text, target_lang, source_lang = "auto") {
  const res = await fetch(`${API_BASE}/translate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, target_lang, source_lang }),
  });
  return res.json();
}

// ════════════════════════════════════════════════════════════
//  TEXT TO SPEECH
// ════════════════════════════════════════════════════════════

async function speakText(text, language) {
  if (!text || !String(text).trim()) {
    showToast("Nothing to read aloud.", "error");
    return;
  }
  const snippet = String(text).slice(0, 4500);
  const res = await authedFetch("/tts/speak", {
    method: "POST",
    body: JSON.stringify({ text: snippet, language }),
  });
  if (!res) return;
  const data = await res.json().catch(() => ({}));
  if (!data.success) {
    showToast(data.error || data.detail || "Could not create audio.", "error");
    return;
  }
  if (data.audio_base64) {
    const audio = new Audio(`data:audio/mp3;base64,${data.audio_base64}`);
    try {
      await audio.play();
    } catch {
      showToast("Tap Listen again if audio did not start.", "info");
    }
  }
}

// ════════════════════════════════════════════════════════════
//  UTILITY
// ════════════════════════════════════════════════════════════

function logout() {
  localStorage.removeItem("token");
  localStorage.removeItem("user_name");
  localStorage.removeItem("preferred_language");
  window.location.href = "login.html";
}

function requireLogin() {
  if (!getToken()) {
    window.location.href = "login.html";
  }
}
