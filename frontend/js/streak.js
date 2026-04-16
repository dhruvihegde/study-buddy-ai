// ============================================================
//   FILE: frontend/js/streaks.js
//   Streak System + Badges — fully localStorage based
//   Drop this file in js/ and add <script src="js/streaks.js">
//   BEFORE your dashboard script tag.
// ============================================================

// ─────────────────────────────────────────────
//  BADGE DEFINITIONS
// ─────────────────────────────────────────────
const BADGES = [
  // Streak badges
  {
    id: "streak_3",
    icon: "🔥",
    name: "On Fire",
    desc: "3-day streak",
    check: (s) => s.currentStreak >= 3,
  },
  {
    id: "streak_7",
    icon: "⚡",
    name: "Week Warrior",
    desc: "7-day streak",
    check: (s) => s.currentStreak >= 7,
  },
  {
    id: "streak_30",
    icon: "🌟",
    name: "Month Master",
    desc: "30-day streak",
    check: (s) => s.currentStreak >= 30,
  },

  // Quiz count badges
  {
    id: "quiz_1",
    icon: "🎯",
    name: "First Quiz",
    desc: "Completed 1st quiz",
    check: (s) => s.totalQuizzes >= 1,
  },
  {
    id: "quiz_10",
    icon: "📝",
    name: "Quiz Addict",
    desc: "Completed 10 quizzes",
    check: (s) => s.totalQuizzes >= 10,
  },
  {
    id: "quiz_25",
    icon: "📚",
    name: "Study Grinder",
    desc: "Completed 25 quizzes",
    check: (s) => s.totalQuizzes >= 25,
  },
  {
    id: "quiz_50",
    icon: "🏆",
    name: "Quiz Champion",
    desc: "Completed 50 quizzes",
    check: (s) => s.totalQuizzes >= 50,
  },

  // Score badges
  {
    id: "score_100",
    icon: "💯",
    name: "Perfect Score",
    desc: "Got 100% on a quiz",
    check: (s) => s.hasPerfectScore,
  },
  {
    id: "score_avg80",
    icon: "⭐",
    name: "High Achiever",
    desc: "Average score above 80%",
    check: (s) => s.averageScore >= 80,
  },

  // Subject badges
  {
    id: "subj_3",
    icon: "🌐",
    name: "Explorer",
    desc: "Studied 3 subjects",
    check: (s) => s.subjectCount >= 3,
  },
  {
    id: "subj_6",
    icon: "🧠",
    name: "All-Rounder",
    desc: "Studied 6 subjects",
    check: (s) => s.subjectCount >= 6,
  },

  // Special
  {
    id: "early_bird",
    icon: "🌅",
    name: "Early Bird",
    desc: "Studied before 8 AM",
    check: (s) => s.studiedEarlyMorning,
  },
  {
    id: "night_owl",
    icon: "🦉",
    name: "Night Owl",
    desc: "Studied after 10 PM",
    check: (s) => s.studiedLateNight,
  },
];

// ─────────────────────────────────────────────
//  STORAGE HELPERS
// ─────────────────────────────────────────────
function getStreakData() {
  try {
    return JSON.parse(localStorage.getItem("sb_streak") || "{}");
  } catch {
    return {};
  }
}

function saveStreakData(data) {
  localStorage.setItem("sb_streak", JSON.stringify(data));
}

function getEarnedBadges() {
  try {
    return JSON.parse(localStorage.getItem("sb_badges") || "[]");
  } catch {
    return [];
  }
}

function saveEarnedBadges(badges) {
  localStorage.setItem("sb_badges", JSON.stringify(badges));
}

// ─────────────────────────────────────────────
//  STREAK LOGIC
// ─────────────────────────────────────────────
function todayStr() {
  return new Date().toISOString().split("T")[0]; // "2025-03-29"
}

function yesterdayStr() {
  const d = new Date();
  d.setDate(d.getDate() - 1);
  return d.toISOString().split("T")[0];
}

/**
 * Call this whenever a user does any study activity
 * (login, quiz taken, question asked). Returns updated streak data.
 */
function recordStudyActivity() {
  const data = getStreakData();
  const today = todayStr();

  // Already recorded today — no change
  if (data.lastActiveDate === today) return data;

  const yesterday = yesterdayStr();

  if (data.lastActiveDate === yesterday) {
    // Consecutive day — extend streak
    data.currentStreak = (data.currentStreak || 0) + 1;
  } else {
    // Streak broken or first time — reset to 1
    data.currentStreak = 1;
  }

  data.lastActiveDate = today;
  data.longestStreak = Math.max(data.longestStreak || 0, data.currentStreak);
  data.totalDays = (data.totalDays || 0) + 1;

  // Track early / late study time
  const hour = new Date().getHours();
  if (hour < 8) data.studiedEarlyMorning = true;
  if (hour >= 22) data.studiedLateNight = true;

  saveStreakData(data);
  return data;
}

function getStreakInfo() {
  const data = getStreakData();
  return {
    currentStreak: data.currentStreak || 0,
    longestStreak: data.longestStreak || 0,
    totalDays: data.totalDays || 0,
    lastActiveDate: data.lastActiveDate || null,
  };
}

// ─────────────────────────────────────────────
//  BADGE CHECKING
// ─────────────────────────────────────────────
/**
 * Pass in current stats object, returns array of newly earned badge ids.
 * Also persists newly earned badges and shows toast notifications.
 */
function checkAndAwardBadges(stats) {
  const earned = getEarnedBadges();
  const earnedIds = new Set(earned.map((b) => b.id));
  const newlyEarned = [];

  BADGES.forEach((badge) => {
    if (!earnedIds.has(badge.id) && badge.check(stats)) {
      const record = { id: badge.id, earnedAt: new Date().toISOString() };
      earned.push(record);
      newlyEarned.push(badge);
    }
  });

  if (newlyEarned.length) {
    saveEarnedBadges(earned);
    // Show toast for each new badge (staggered)
    newlyEarned.forEach((badge, i) => {
      setTimeout(() => {
        showBadgeToast(badge);
      }, i * 1200);
    });
  }

  return newlyEarned;
}

function showBadgeToast(badge) {
  if (typeof showToast === "function") {
    showToast(
      `🏅 Badge Unlocked: ${badge.icon} ${badge.name} — ${badge.desc}`,
      "success",
    );
  }
}

/**
 * Build the stats object needed for badge checking from localStorage.
 */
function buildStatsForBadges() {
  const streak = getStreakData();
  const history = getLocalQuizHistory ? getLocalQuizHistory() : [];
  const lStats = getLocalStats ? getLocalStats() : {};

  const totalQuizzes = lStats.total_quizzes_taken || history.length || 0;
  const averageScore = lStats.average_quiz_score || 0;
  const hasPerfectScore = history.some((h) => h.percentage === 100);
  const subjects = new Set(history.map((h) => h.subject));

  return {
    currentStreak: streak.currentStreak || 0,
    totalQuizzes,
    averageScore,
    hasPerfectScore,
    subjectCount: subjects.size,
    studiedEarlyMorning: streak.studiedEarlyMorning || false,
    studiedLateNight: streak.studiedLateNight || false,
  };
}

// ─────────────────────────────────────────────
//  CALL ON PAGE LOAD (records today's visit)
// ─────────────────────────────────────────────
(function init() {
  const streakData = recordStudyActivity();
  const stats = buildStatsForBadges();
  // Merge streak into stats for badge checking
  stats.currentStreak = streakData.currentStreak || 0;
  checkAndAwardBadges(stats);
})();

// ─────────────────────────────────────────────
//  CALL THIS after every quiz completion too
// ─────────────────────────────────────────────
function onQuizCompleted(subject, score, total) {
  recordStudyActivity();
  const stats = buildStatsForBadges();
  checkAndAwardBadges(stats);
}

// ─────────────────────────────────────────────
//  RENDER: Streak Banner (call from dashboard)
// ─────────────────────────────────────────────
function renderStreakBanner(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return;

  const { currentStreak, longestStreak, totalDays } = getStreakInfo();

  const flames =
    currentStreak === 0
      ? "💤"
      : currentStreak < 3
        ? "🔥"
        : currentStreak < 7
          ? "🔥🔥"
          : "🔥🔥🔥";

  const msg =
    currentStreak === 0
      ? "Start your streak today! Open the app daily to keep it going."
      : currentStreak === 1
        ? "Day 1! Come back tomorrow to start your streak! 💪"
        : `Amazing! You've studied ${currentStreak} days in a row!`;

  el.innerHTML = `
    <div class="streak-banner">
      <div class="streak-left">
        <div class="streak-flame">${flames}</div>
        <div class="streak-info">
          <div class="streak-num">${currentStreak} <span>day streak</span></div>
          <div class="streak-msg">${msg}</div>
        </div>
      </div>
      <div class="streak-stats">
        <div class="streak-stat">
          <div class="streak-stat-val">${longestStreak}</div>
          <div class="streak-stat-lbl">Best</div>
        </div>
        <div class="streak-stat">
          <div class="streak-stat-val">${totalDays}</div>
          <div class="streak-stat-lbl">Total Days</div>
        </div>
      </div>
    </div>`;
}

// ─────────────────────────────────────────────
//  RENDER: Badges Grid (call from dashboard)
// ─────────────────────────────────────────────
function renderBadges(containerId) {
  const el = document.getElementById(containerId);
  if (!el) return;

  const earnedIds = new Set(getEarnedBadges().map((b) => b.id));

  const html = BADGES.map((badge) => {
    const earned = earnedIds.has(badge.id);
    return `
      <div class="badge-item ${earned ? "badge-earned" : "badge-locked"}" title="${badge.desc}">
        <div class="badge-icon">${earned ? badge.icon : "🔒"}</div>
        <div class="badge-name">${badge.name}</div>
        <div class="badge-desc">${badge.desc}</div>
        ${earned ? '<div class="badge-check">✓</div>' : ""}
      </div>`;
  }).join("");

  const earnedCount = earnedIds.size;
  el.innerHTML = `
    <div class="badges-header-row">
      <span>${earnedCount} / ${BADGES.length} badges earned</span>
      <div class="badges-progress-bar">
        <div class="badges-progress-fill" style="width:${Math.round((earnedCount / BADGES.length) * 100)}%"></div>
      </div>
    </div>
    <div class="badges-grid">${html}</div>`;
}
