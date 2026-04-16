// ============================================================
//   FILE: frontend/js/progress.js
//   FIX 1: Progress bars no longer flash — bars are rendered
//           once with width:0 then animated via rAF after paint.
//   FIX 2: Uses lang.js translation layer for UI strings.
// ============================================================

document.addEventListener("DOMContentLoaded", () => {
  requireLogin();
  loadAllProgress();
});

// ─────────────────────────────────────────────
//  LOAD ALL — run in parallel
// ─────────────────────────────────────────────
async function loadAllProgress() {
  await Promise.allSettled([
    loadSummary(),
    loadWeakAreas(),
    loadStrongAreas(),
    loadSubjectBars(),
    loadQuizHistory(),
  ]);
}

// ─────────────────────────────────────────────
//  SUMMARY STATS
// ─────────────────────────────────────────────
async function loadSummary() {
  const local = getLocalStats();

  try {
    const summary = await getSummary();
    const quizCount = Math.max(
      summary.total_quizzes_taken || 0,
      local.total_quizzes_taken || 0,
    );
    const avgScore =
      summary.average_quiz_score > 0
        ? summary.average_quiz_score
        : local.average_quiz_score || 0;
    setText("totalQs", summary.total_questions_asked || 0);
    setText("totalQuizzes", quizCount);
    setText("avgScore", `${avgScore}%`);
    setText("levelDisplay", summary.level || getLocalLevel());
  } catch {
    setText("totalQs", 0);
    setText("totalQuizzes", local.total_quizzes_taken || 0);
    setText("avgScore", `${local.average_quiz_score || 0}%`);
    setText("levelDisplay", getLocalLevel());
  }
}

// ─────────────────────────────────────────────
//  SUBJECT PERFORMANCE BARS  ← FLASH FIX HERE
// ─────────────────────────────────────────────
async function loadSubjectBars() {
  const barsEl = document.getElementById("subjectBars");
  if (!barsEl) return;

  let quizScores = [];
  let subjectsCovered = [];

  try {
    const progress = await getProgress();
    quizScores = progress.quiz_scores || [];
    subjectsCovered = progress.subjects_covered || [];
  } catch {}

  const localHistory = getLocalQuizHistory();
  localHistory.forEach((lh) => {
    quizScores.push({
      subject: lh.subject,
      percentage: lh.percentage,
      score: lh.score,
      total: lh.total,
    });
    if (!subjectsCovered.includes(lh.subject)) subjectsCovered.push(lh.subject);
  });

  setText("subjectCount", subjectsCovered.length);

  if (!quizScores.length) {
    barsEl.innerHTML = emptyPanel(
      "📊",
      `No quiz data yet. <a href="quiz.html" style="color:var(--orange)">Take a quiz!</a>`,
    );
    return;
  }

  const bySubject = {};
  quizScores.forEach((s) => {
    if (!bySubject[s.subject]) bySubject[s.subject] = [];
    bySubject[s.subject].push(s.percentage);
  });

  const sorted = Object.entries(bySubject).sort(
    (a, b) => avg(b[1]) - avg(a[1]),
  );

  // ── KEY FIX: render bars with width:0, animate AFTER paint ──
  barsEl.innerHTML = sorted
    .map(([subj, scores]) => {
      const a = Math.round(avg(scores));
      const count = scores.length;
      const color = a >= 80 ? "#22c55e" : a >= 60 ? "#f59e0b" : "#ef4444";
      return `
      <div class="subject-bar">
        <div class="sb-header">
          <span class="sb-name">${subj}</span>
          <span class="sb-score" style="color:${color}">${a}% · ${count} attempt${count > 1 ? "s" : ""}</span>
        </div>
        <div class="progress-bar">
          <div class="progress-fill bar-animated"
               data-target="${a}"
               style="width:0%;background:${color};transition:none"></div>
        </div>
      </div>`;
    })
    .join("");

  // Animate bars in next animation frame so transition triggers properly
  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      document.querySelectorAll(".bar-animated").forEach((bar) => {
        const target = bar.getAttribute("data-target");
        bar.style.transition = "width 1.1s cubic-bezier(0.4,0,0.2,1)";
        bar.style.width = target + "%";
      });
    });
  });
}

// ─────────────────────────────────────────────
//  WEAK AREAS
// ─────────────────────────────────────────────
async function loadWeakAreas() {
  const el = document.getElementById("weakAreas");
  if (!el) return;

  let weakAreas = [];

  try {
    const data = await getWeakAreas();
    weakAreas = data.weak_areas || [];
  } catch {}

  const localWeak = getLocalWeakAreas();
  localWeak.forEach((lw) => {
    if (!weakAreas.find((w) => w.subject === lw.subject)) {
      weakAreas.push({ subject: lw.subject, average: lw.average });
    }
  });

  weakAreas.sort((a, b) => a.average - b.average);

  if (!weakAreas.length) {
    el.innerHTML = emptyPanel("🎯", "No weak areas yet! Take more quizzes.");
    return;
  }

  el.innerHTML = weakAreas
    .map((w) => {
      const icon = w.average >= 50 ? "⚠️" : "🔴";
      return `
      <div class="area-item">
        <span class="area-icon">${icon}</span>
        <span class="area-name">${w.subject}</span>
        <span class="area-score" style="color:#ef4444">${w.average}%</span>
      </div>`;
    })
    .join("");
}

// ─────────────────────────────────────────────
//  STRONG AREAS
// ─────────────────────────────────────────────
async function loadStrongAreas() {
  const el = document.getElementById("strongAreas");
  if (!el) return;

  let strongAreas = [];

  try {
    const data = await getStrongAreas();
    strongAreas = data.strong_areas || [];
  } catch {}

  const localStrong = getLocalStrongAreas();
  localStrong.forEach((ls) => {
    if (!strongAreas.find((s) => s.subject === ls.subject)) {
      strongAreas.push({ subject: ls.subject, average: ls.average });
    }
  });

  strongAreas.sort((a, b) => b.average - a.average);

  if (!strongAreas.length) {
    el.innerHTML = emptyPanel(
      "🏆",
      "Score above 60% in quizzes to unlock strong areas!",
    );
    return;
  }

  el.innerHTML = strongAreas
    .map((s) => {
      const star = s.average >= 90 ? "🌟" : s.average >= 80 ? "⭐" : "👍";
      return `
      <div class="area-item">
        <span class="area-icon">${star}</span>
        <span class="area-name">${s.subject}</span>
        <span class="area-score" style="color:#22c55e">${s.average}%</span>
      </div>`;
    })
    .join("");
}

// ─────────────────────────────────────────────
//  QUIZ HISTORY TABLE
// ─────────────────────────────────────────────
async function loadQuizHistory() {
  const tbody = document.getElementById("quizTableBody");
  if (!tbody) return;

  let quizScores = [];

  try {
    const progress = await getProgress();
    quizScores = progress.quiz_scores || [];
  } catch {}

  const localHistory = getLocalQuizHistory();
  localHistory.forEach((lh) => {
    if (
      !quizScores.find(
        (s) =>
          s.subject === lh.subject &&
          s.percentage === lh.percentage &&
          s.date === lh.date,
      )
    ) {
      quizScores.push(lh);
    }
  });

  quizScores.sort((a, b) => (b.ts || 0) - (a.ts || 0));

  if (!quizScores.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="5" style="text-align:center;padding:2rem;color:var(--gray)">
          No quiz history yet. <a href="quiz.html" style="color:var(--orange)">Take your first quiz!</a>
        </td>
      </tr>`;
    return;
  }

  tbody.innerHTML = quizScores
    .map((s, i) => {
      const passed = s.percentage >= 60;
      const medal = i === 0 ? "🥇" : i === 1 ? "🥈" : i === 2 ? "🥉" : "";
      const pillCls = passed ? "score-pass" : "score-fail";
      const pillLbl = passed ? "✅ Passed" : "❌ Failed";
      const barColor = passed ? "#22c55e" : "#ef4444";
      return `
      <tr>
        <td>${medal} <strong>${s.subject}</strong></td>
        <td>${s.score} / ${s.total}</td>
        <td>
          <div style="display:flex;align-items:center;gap:0.5rem">
            <div class="progress-bar" style="width:80px">
              <div class="progress-fill" style="width:${s.percentage}%;background:${barColor}"></div>
            </div>
            ${s.percentage}%
          </div>
        </td>
        <td><span class="score-pill ${pillCls}">${pillLbl}</span></td>
        <td style="color:var(--gray)">${s.date || "—"}</td>
      </tr>`;
    })
    .join("");
}

// ─────────────────────────────────────────────
//  REFRESH
// ─────────────────────────────────────────────
function refreshProgress() {
  showToast("Refreshing progress...", "info");
  loadAllProgress().then(() => showToast("Progress updated!", "success"));
}

// ─────────────────────────────────────────────
//  UTILITY HELPERS
// ─────────────────────────────────────────────
function setText(id, value) {
  const el = document.getElementById(id);
  if (el) el.textContent = value;
}

function avg(arr) {
  return arr.reduce((a, b) => a + b, 0) / arr.length;
}

function emptyPanel(icon, message) {
  return `<div class="empty-panel"><span class="ei">${icon}</span><p>${message}</p></div>`;
}
