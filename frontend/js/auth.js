// ============================================================
//   FILE: frontend/js/auth.js
//   Handles Login & Register logic
// ============================================================

const LANG_NAMES = {
  en: "English",
  hi: "Hindi",
  ta: "Tamil",
  te: "Telugu",
  bn: "Bengali",
  mr: "Marathi",
  gu: "Gujarati",
  kn: "Kannada",
  ml: "Malayalam",
  pa: "Punjabi",
  ur: "Urdu",
  or: "Odia",
};

// ─────────────────────────────────────────────
//  LOGIN
// ─────────────────────────────────────────────
async function handleLogin() {
  const username = document.getElementById("username")?.value.trim();
  const password = document.getElementById("password")?.value.trim();
  const btn = document.getElementById("loginBtn");

  if (!username || !password) {
    showToast("Please enter both username and password!", "error");
    return;
  }
  if (username.length < 3) {
    showToast("Username must be at least 3 characters!", "error");
    return;
  }
  if (password.length < 6) {
    showToast("Password must be at least 6 characters!", "error");
    return;
  }

  btn.disabled = true;
  btn.innerHTML = '<div class="spinner"></div>&nbsp; Logging in...';

  try {
    const data = await loginStudent(username, password);

    if (data.access_token) {
      localStorage.setItem("token", data.access_token);
      localStorage.setItem("user_name", data.user_name);
      localStorage.setItem("preferred_language", data.preferred_language);
      showToast(`Welcome back, ${data.user_name}!`, "success");
      setTimeout(() => (window.location.href = "dashboard.html"), 1000);
    } else {
      showToast(
        data.detail || "Login failed. Check your credentials.",
        "error",
      );
      btn.disabled = false;
      btn.innerHTML = "Login →";
      shakeForm();
    }
  } catch (err) {
    showToast(
      "Cannot connect to server. Is the backend running on port 8000?",
      "error",
    );
    btn.disabled = false;
    btn.innerHTML = "Login →";
    console.error("Login error:", err);
  }
}

// ─────────────────────────────────────────────
//  REGISTER
// ─────────────────────────────────────────────
async function handleRegister() {
  const name = document.getElementById("name")?.value.trim();
  const username = document.getElementById("username")?.value.trim();
  const password = document.getElementById("password")?.value.trim();
  const student_class = parseInt(
    document.getElementById("student_class")?.value || "5",
  );
  const preferred_language =
    document.getElementById("preferred_language")?.value || "en";
  const district = document.getElementById("district")?.value.trim() || "";
  const btn = document.getElementById("registerBtn");

  // Validation
  if (!name || !username || !password) {
    showToast("Please fill in name, username and password!", "error");
    return;
  }
  if (name.length < 2) {
    showToast("Name must be at least 2 characters!", "error");
    return;
  }
  if (username.length < 3) {
    showToast("Username must be at least 3 characters!", "error");
    return;
  }
  if (!/^[a-zA-Z0-9_]+$/.test(username)) {
    showToast("Username: only letters, numbers, underscores allowed!", "error");
    return;
  }
  if (password.length < 6) {
    showToast("Password must be at least 6 characters!", "error");
    return;
  }

  btn.disabled = true;
  btn.innerHTML = '<div class="spinner"></div>&nbsp; Creating account...';

  try {
    const data = await registerStudent({
      name,
      username,
      password,
      student_class,
      preferred_language,
      district,
    });

    if (data.user_id) {
      showToast(`Account created! Welcome, ${name}!`, "success");

      // Auto-login
      const loginData = await loginStudent(username, password);
      if (loginData.access_token) {
        localStorage.setItem("token", loginData.access_token);
        localStorage.setItem("user_name", loginData.user_name);
        localStorage.setItem(
          "preferred_language",
          loginData.preferred_language,
        );
        showToast("You're all set! Taking you to your dashboard...", "info");
        setTimeout(() => (window.location.href = "dashboard.html"), 1200);
      }
    } else {
      showToast(
        data.detail || "Registration failed. Try a different username.",
        "error",
      );
      btn.disabled = false;
      btn.innerHTML = "Create Account →";
    }
  } catch (err) {
    showToast(
      "Cannot connect to server. Is the backend running on port 8000?",
      "error",
    );
    btn.disabled = false;
    btn.innerHTML = "Create Account →";
    console.error("Register error:", err);
  }
}

// ─────────────────────────────────────────────
//  PASSWORD TOGGLE
// ─────────────────────────────────────────────
function togglePassword(inputId, btnId) {
  const input = document.getElementById(inputId);
  const btn = document.getElementById(btnId);
  if (!input) return;
  if (input.type === "password") {
    input.type = "text";
    if (btn) btn.textContent = "🙈";
  } else {
    input.type = "password";
    if (btn) btn.textContent = "👁️";
  }
}

// ─────────────────────────────────────────────
//  PASSWORD STRENGTH
// ─────────────────────────────────────────────
function checkPasswordStrength() {
  const input = document.getElementById("password");
  const bar = document.getElementById("strengthBar");
  const label = document.getElementById("strengthLabel");
  if (!input || !bar) return;

  const value = input.value;
  let strength = 0;

  if (value.length >= 6) strength++;
  if (value.length >= 10) strength++;
  if (/[A-Z]/.test(value)) strength++;
  if (/[0-9]/.test(value)) strength++;
  if (/[^A-Za-z0-9]/.test(value)) strength++;

  const levels = [
    { color: "#c0415a", text: "Weak", width: "20%" },
    { color: "#c0415a", text: "Weak", width: "40%" },
    { color: "#ffb347", text: "Fair", width: "60%" },
    { color: "#ffb347", text: "Good", width: "80%" },
    { color: "#2ec99a", text: "Strong 💪", width: "100%" },
  ];

  const level = levels[Math.min(strength, 4)];
  bar.style.width = value.length ? level.width : "0%";
  bar.style.background = level.color;
  if (label) {
    label.textContent = value.length ? level.text : "";
    label.style.color = level.color;
  }
}

// ─────────────────────────────────────────────
//  SHAKE FORM ON WRONG LOGIN
// ─────────────────────────────────────────────
function shakeForm() {
  const form = document.querySelector(".auth-right");
  if (!form) return;
  form.style.animation = "none";
  // inject shake keyframe once
  if (!document.getElementById("shakeStyle")) {
    const style = document.createElement("style");
    style.id = "shakeStyle";
    style.textContent = `
      @keyframes shake {
        0%,100%{transform:translateX(0)}
        20%{transform:translateX(-8px)}
        40%{transform:translateX(8px)}
        60%{transform:translateX(-6px)}
        80%{transform:translateX(6px)}
      }`;
    document.head.appendChild(style);
  }
  form.style.animation = "shake 0.4s ease";
  setTimeout(() => (form.style.animation = ""), 400);
}

// ─────────────────────────────────────────────
//  DOMContentLoaded
// ─────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {
  // Redirect if already logged in
  if (localStorage.getItem("token")) {
    window.location.href = "dashboard.html";
    return;
  }

  // Enter key → login
  if (document.getElementById("loginBtn")) {
    document.addEventListener("keydown", (e) => {
      if (e.key === "Enter") handleLogin();
    });
  }

  // Enter key → register
  if (document.getElementById("registerBtn")) {
    document.addEventListener("keydown", (e) => {
      if (e.key === "Enter") handleRegister();
    });
  }

  // Pre-fill saved language on register page
  const langSelect = document.getElementById("preferred_language");
  if (langSelect) {
    const saved = localStorage.getItem("preferred_language");
    if (saved) langSelect.value = saved;
  }
});
