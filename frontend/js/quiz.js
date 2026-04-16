// ============================
// NORMALIZE API QUESTION (option_* vs options[], letter vs text)
// ============================
function stripOptionPrefix(text) {
  var s = String(text == null ? "" : text).trim();
  var m = /^[A-Ea-e][\).\s]\s*/.exec(s);
  return m ? s.slice(m[0].length).trim() : s;
}

function normalizeQuizQuestion(q) {
  var letters = ["A", "B", "C", "D"];
  var opts = [];
  if (Array.isArray(q.options) && q.options.length >= 4) {
    opts = q.options.slice(0, 4).map(stripOptionPrefix);
  } else {
    opts = [
      String(q.option_a != null ? q.option_a : "").trim(),
      String(q.option_b != null ? q.option_b : "").trim(),
      String(q.option_c != null ? q.option_c : "").trim(),
      String(q.option_d != null ? q.option_d : "").trim(),
    ];
  }
  while (opts.length < 4) opts.push("");

  var ca = String(q.correct_answer != null ? q.correct_answer : "").trim();
  var upper = ca.toUpperCase();
  var correctLetter = "A";
  if (/^[ABCD]$/.test(upper)) {
    correctLetter = upper;
  } else {
    for (var i = 0; i < 4; i++) {
      if (
        opts[i] === ca ||
        stripOptionPrefix(q.options && q.options[i]) === ca
      ) {
        correctLetter = letters[i];
        break;
      }
    }
  }

  return {
    question: String(q.question || ""),
    options: opts,
    correct_answer: correctLetter,
    explanation: q.explanation || "No explanation provided.",
    difficulty: q.difficulty || "medium",
  };
}

// ============================
// STATE
// ============================
let questions = [];
let currentIndex = 0;
let score = 0;
let answered = false;
let timerInterval = null;
let timeLeft = 30;
let quizSubject = "";
let quizTopic = "";
let quizDifficulty = "medium";

// ============================
// SCREEN SWITCH
// ============================
function showScreen(id) {
  ["setupScreen", "loadingScreen", "quizScreen", "resultsScreen"].forEach(
    function (s) {
      var el = document.getElementById(s);
      if (el) el.style.display = "none";
    },
  );
  var target = document.getElementById(id);
  if (target) target.style.display = "block";
}

// ============================
// START QUIZ
// ============================
async function startQuiz() {
  quizSubject = document.getElementById("q_subject").value;
  quizTopic = document.getElementById("q_topic").value;
  quizDifficulty = document.getElementById("q_difficulty").value;
  var numQ = parseInt(document.getElementById("q_num").value) || 5;
  var langEl = document.getElementById("q_language");
  var language = langEl
    ? langEl.value
    : localStorage.getItem("preferred_language") || "en";

  if (!quizTopic) {
    showToast("Please select a topic!", "error");
    return;
  }

  showScreen("loadingScreen");

  try {
    var data = await generateQuiz(
      quizSubject,
      quizTopic,
      numQ,
      language,
      quizDifficulty,
    );
    if (!data.questions || data.questions.length === 0) {
      var detail =
        data.detail &&
        (typeof data.detail === "string"
          ? data.detail
          : JSON.stringify(data.detail));
      showToast(
        detail || "Failed to generate quiz. Please try again.",
        "error",
      );
      showScreen("setupScreen");
      return;
    }
    questions = data.questions.map(normalizeQuizQuestion);
  } catch (err) {
    showToast(
      "Could not connect to backend. Is it running on port 8000?",
      "error",
    );
    showScreen("setupScreen");
    console.error(err);
    return;
  }

  currentIndex = 0;
  score = 0;
  answered = false;

  var totalQEl = document.getElementById("totalQ");
  if (totalQEl) totalQEl.textContent = questions.length;

  var titleDisplay = document.getElementById("q_titleDisplay");
  if (titleDisplay) titleDisplay.textContent = quizTopic;

  var headerTitle = document.getElementById("quizHeaderTitle");
  if (headerTitle) headerTitle.textContent = quizTopic;

  showScreen("quizScreen");
  renderQuestion();
}

// ============================
// RENDER QUESTION
// ============================
function renderQuestion() {
  var q = questions[currentIndex];
  answered = false;

  // Update counter + progress
  var currentQEl = document.getElementById("currentQ");
  if (currentQEl) currentQEl.textContent = currentIndex + 1;

  var progressEl = document.getElementById("quizProgress");
  if (progressEl)
    progressEl.style.width =
      ((currentIndex + 1) / questions.length) * 100 + "%";

  // Hide explanation + next button
  var expBox = document.getElementById("explanationBox");
  if (expBox) expBox.style.display = "none";

  var nextBtn = document.getElementById("nextBtn");
  if (nextBtn) nextBtn.style.display = "none";

  // Pre-set explanation text
  var expText = document.getElementById("explanationText");
  if (expText)
    expText.textContent = q.explanation || "No explanation provided.";

  // Build question HTML
  var letters = ["A", "B", "C", "D", "E"];
  var optionsHTML = "";
  for (var i = 0; i < 4; i++) {
    var L = letters[i] || String(i + 1);
    optionsHTML +=
      '<button type="button" class="option-btn" data-option-letter="' +
      L +
      '" onclick="selectAnswer(this)">' +
      '<span class="option-letter">' +
      L +
      "</span>" +
      '<span class="option-text"></span>' +
      "</button>";
  }

  var container = document.getElementById("questionContainer");
  if (!container) return;

  container.innerHTML =
    '<div class="question-number-badge">Question ' +
    (currentIndex + 1) +
    " of " +
    questions.length +
    "</div>" +
    '<p class="question-text" id="questionText"></p>' +
    '<div class="options-grid">' +
    optionsHTML +
    "</div>";

  // Set text safely (no innerHTML injection)
  document.getElementById("questionText").textContent = q.question;
  var optBtns = container.querySelectorAll(".option-btn");
  for (var j = 0; j < optBtns.length; j++) {
    optBtns[j].querySelector(".option-text").textContent = q.options[j];
  }

  startTimer();
}

// ============================
// SELECT ANSWER
// ============================
function selectAnswer(btn) {
  if (answered) return;
  answered = true;
  stopTimer();

  var q = questions[currentIndex];
  var correct = String(q.correct_answer || "A").toUpperCase();
  var selectedLetter = (
    btn.getAttribute("data-option-letter") || ""
  ).toUpperCase();

  // Highlight all buttons
  var allBtns = document.querySelectorAll(".option-btn");
  for (var i = 0; i < allBtns.length; i++) {
    allBtns[i].disabled = true;
    var letter = (
      allBtns[i].getAttribute("data-option-letter") || ""
    ).toUpperCase();
    if (letter === correct) {
      allBtns[i].classList.add("correct");
    } else if (allBtns[i] === btn && selectedLetter !== correct) {
      allBtns[i].classList.add("wrong");
    }
  }

  if (selectedLetter === correct) {
    score++;
    showToast("✅ Correct!", "success");
  } else {
    var idx = "ABCD".indexOf(correct);
    var correctText = idx >= 0 && q.options[idx] ? q.options[idx] : correct;
    showToast("❌ Wrong! Correct: " + correct + ") " + correctText, "error");
  }

  // Show explanation
  var expBox = document.getElementById("explanationBox");
  if (expBox) expBox.style.display = "block";

  // Show next / results button
  var isLast = currentIndex >= questions.length - 1;
  var nextBtn = document.getElementById("nextBtn");
  if (nextBtn) {
    nextBtn.innerHTML = isLast
      ? "<span>See Results 🏁</span>"
      : "<span>Next Question →</span>";
    // ⚠️ KEY FIX: last question button calls showResults() directly, not nextQuestion()
    nextBtn.onclick = isLast
      ? function () {
          showResults();
        }
      : function () {
          nextQuestion();
        };
    nextBtn.style.display = "inline-flex";
  }
}

// ============================
// NEXT QUESTION
// ============================
function nextQuestion() {
  currentIndex++;
  renderQuestion();
}

// ============================
// TIMER
// ============================
function startTimer() {
  stopTimer();
  timeLeft = 30;

  var timerEl = document.getElementById("timer");
  if (timerEl) timerEl.textContent = timeLeft;
  setTimerUrgent(false);

  timerInterval = setInterval(function () {
    timeLeft--;
    var live = document.getElementById("timer");
    if (!live) {
      stopTimer();
      return;
    }
    live.textContent = timeLeft;

    if (timeLeft <= 10) setTimerUrgent(true);

    if (timeLeft <= 0) {
      stopTimer();
      if (!answered) {
        answered = true;
        showToast("⏱ Time's up!", "error");

        // Reveal correct answer
        var q = questions[currentIndex];
        var correct = String(q.correct_answer || "A").toUpperCase();
        var allBtns = document.querySelectorAll(".option-btn");
        for (var i = 0; i < allBtns.length; i++) {
          allBtns[i].disabled = true;
          var letter = (
            allBtns[i].getAttribute("data-option-letter") || ""
          ).toUpperCase();
          if (letter === correct) {
            allBtns[i].classList.add("correct");
          }
        }

        var expBox = document.getElementById("explanationBox");
        if (expBox) expBox.style.display = "block";

        var isLast = currentIndex >= questions.length - 1;
        var nextBtn = document.getElementById("nextBtn");
        if (nextBtn) {
          nextBtn.innerHTML = isLast
            ? "<span>See Results 🏁</span>"
            : "<span>Next Question →</span>";
          nextBtn.onclick = isLast
            ? function () {
                showResults();
              }
            : function () {
                nextQuestion();
              };
          nextBtn.style.display = "inline-flex";
        }
      }
    }
  }, 1000);
}

function stopTimer() {
  if (timerInterval) {
    clearInterval(timerInterval);
    timerInterval = null;
  }
}

// ============================
// RESULTS  ← fixed: no async issues
// ============================
function showResults() {
  stopTimer();

  var total = questions.length;
  var wrong = total - score;
  var percent = total > 0 ? Math.round((score / total) * 100) : 0;

  function el(id) {
    return document.getElementById(id);
  }

  if (el("scorePercent")) el("scorePercent").textContent = percent + "%";
  if (el("resCorrect")) el("resCorrect").textContent = score;
  if (el("resWrong")) el("resWrong").textContent = wrong;
  if (el("resTotal")) el("resTotal").textContent = total;

  if (el("resultTitle")) {
    el("resultTitle").textContent =
      percent >= 80
        ? "Excellent! 🌟"
        : percent >= 60
          ? "Good Job! 👍"
          : "Keep Practising! 💪";
  }
  if (el("resultSub"))
    el("resultSub").textContent = score + " / " + total + " correct";
  if (el("resultEmoji"))
    el("resultEmoji").textContent =
      percent >= 80 ? "🎉" : percent >= 60 ? "😊" : "😅";

  if (typeof updateScoreRing === "function") updateScoreRing(percent);

  // Show results screen FIRST — no await blocking it
  showScreen("resultsScreen");

  // Save locally
  if (typeof saveQuizResult === "function") {
    saveQuizResult(quizSubject || "General", score, total);
  }

  // ── Streak + Badge check ──
  if (typeof onQuizCompleted === "function") {
    onQuizCompleted(quizSubject || "General", score, total);
  }

  // Submit to backend in background — does NOT block results screen
  submitScore(quizSubject, score, total).catch(function (err) {
    console.warn("Backend score submit failed:", err);
  });
}

// ============================
// RESTART / BACK
// ============================
function restartQuiz() {
  resetState();
  showScreen("setupScreen");
}
function goToQuiz() {
  resetState();
  showScreen("setupScreen");
}

function resetState() {
  questions = [];
  currentIndex = 0;
  score = 0;
  answered = false;
  stopTimer();

  var expBox = document.getElementById("explanationBox");
  if (expBox) expBox.style.display = "none";

  var nextBtn = document.getElementById("nextBtn");
  if (nextBtn) {
    nextBtn.style.display = "none";
    nextBtn.onclick = null;
  }
}
