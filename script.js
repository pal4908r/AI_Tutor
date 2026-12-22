
const API_BASE_URL = "https://ai-tutor-27s3.onrender.com"; // <-- Paste your exact Render URL here (no trailing slash)

let studentLevel = "Beginner";
let studentName = "Student";
let currentQuestion = "";
let progressChart = null;
let quizQuestions = [];
let quizAnswers = {};
let busy = false;

// ---------------- API HELPER ----------------

async function api(url, data = null) {
    const options = {
        method: data ? "POST" : "GET",
        headers: {
            "Content-Type": "application/json"
        }
    };

    if (data) {
        options.body = JSON.stringify(data);
    }

    const fullUrl = url.startsWith("http") ? url : `${API_BASE_URL}${url}`;
    const response = await fetch(fullUrl, options);
    const result = await response.json();

    if (!response.ok) {
        throw new Error(result.error || "Something went wrong.");
    }

    return result;
}

// ---------------- INITIALIZATION ----------------

document.addEventListener("DOMContentLoaded", async () => {
    document.querySelectorAll(".nav-link").forEach(button => {
        button.addEventListener("click", () => {
            showPage(button.dataset.page);
        });
    });

    document.getElementById("doubtInput").addEventListener("keydown", e => {
        if (e.key === "Enter") sendMessage("doubt");
    });

    document.getElementById("learnInput").addEventListener("keydown", e => {
        if (e.key === "Enter") sendMessage("learn");
    });

    await loadProfile();
    await loadProgress();
});

// ---------------- NAVIGATION ----------------

function showPage(pageId) {
    document.querySelectorAll(".page").forEach(page => {
        page.classList.remove("active");
    });

    const selected = document.getElementById(pageId);

    if (selected) {
        selected.classList.add("active");
    }

    document.querySelectorAll(".nav-link").forEach(button => {
        button.classList.toggle(
            "active",
            button.dataset.page === pageId
        );
    });

    if (pageId === "progress") {
        loadProgress();
    }
}

// ---------------- PROFILE ----------------

async function loadProfile() {
    try {
        const profile = await api("/api/profile");

        if (profile.name) {
            studentName = profile.name;
            studentLevel = profile.level;
            updateProfileUI();
        } else {
            document.getElementById("profileModal").classList.add("show");
        }
    } catch (error) {
        showToast(error.message);
    }
}

async function saveProfile() {
    const name = document.getElementById("studentName").value.trim();
    const level = document.getElementById("studentLevel").value;

    if (!name) {
        alert("Please enter your name.");
        return;
    }

    try {
        const result = await api("/api/profile", {
            name,
            level
        });

        studentName = result.name;
        studentLevel = result.level;

        updateProfileUI();

        document.getElementById("profileModal")
            .classList.remove("show");

        showToast("Welcome to Algebra AI Tutor!");
    } catch (error) {
        alert(error.message);
    }
}

function updateProfileUI() {
    document.getElementById("headerName").textContent = studentName;
    document.getElementById("headerLevel").textContent = studentLevel;
    document.getElementById("welcomeName").textContent = studentName;
}

// ---------------- CHAT ----------------

function addMessage(chatId, text, type) {
    const chat = document.getElementById(chatId);

    const message = document.createElement("div");
    message.className = type === "user"
        ? "user-message"
        : "bot-message";

    message.textContent = text;

    chat.appendChild(message);
    chat.scrollTop = chat.scrollHeight;

    return message;
}

async function sendMessage(mode) {
    if (busy) return;

    const inputId = mode === "doubt" ? "doubtInput" : "learnInput";
    const chatId = mode === "doubt" ? "doubtChat" : "learnChat";

    const input = document.getElementById(inputId);
    const message = input.value.trim();

    if (!message) return;

    input.value = "";

    addMessage(chatId, message, "user");

    const loading = addMessage(chatId, "AI Tutor is thinking...", "bot");

    busy = true;

    try {
        const topic = mode === "learn"
            ? document.getElementById("learnTopic").value
            : "Class 8 Algebra";

        const result = await api("/api/chat", {
            message,
            mode,
            topic,
            level: studentLevel
        });

        loading.textContent = result.response;
    } catch (error) {
        loading.textContent = "Error: " + error.message;
    } finally {
        busy = false;
    }
}

// ---------------- LEARN MODE ----------------

async function explainTopic() {
    const topic = document.getElementById("learnTopic").value;

    document.getElementById("learnInput").value =
        "Explain " + topic + " with a simple example.";

    await sendMessage("learn");
}

// ---------------- PRACTICE MODE ----------------

async function generatePractice() {
    const topic = document.getElementById("practiceTopic").value;
    const questionBox = document.getElementById("practiceQuestion");

    questionBox.textContent = "Generating your question...";

    document.getElementById("evaluationResult").textContent = "";
    document.getElementById("practiceAnswer").value = "";

    try {
        const result = await api("/api/chat", {
            message: "Generate one new practice question.",
            mode: "practice",
            topic,
            level: studentLevel
        });

        currentQuestion = result.response;

        questionBox.textContent = currentQuestion;

    } catch (error) {
        questionBox.textContent = error.message;
    }
}

async function submitAnswer() {
    const answer = document.getElementById("practiceAnswer").value.trim();
    const resultBox = document.getElementById("evaluationResult");

    if (!currentQuestion) {
        alert("Generate a question first.");
        return;
    }

    if (!answer) {
        alert("Please enter your answer.");
        return;
    }

    resultBox.textContent = "Checking your answer...";

    try {
        const result = await api("/api/evaluate", {
            question: currentQuestion,
            answer,
            topic: document.getElementById("practiceTopic").value,
            level: studentLevel
        });

        resultBox.textContent = result.feedback;

        resultBox.style.background = result.correct
            ? "#e6f8ef"
            : "#fff4eb";

        await loadProgress();

    } catch (error) {
        resultBox.textContent = error.message;
    }
}

// ---------------- QUIZ MODE ----------------

async function startQuiz() {
    const container = document.getElementById("quizContent");
    const topic = document.getElementById("quizTopic").value;

    container.textContent = "Preparing your quiz...";

    try {
        const result = await api("/api/chat", {
            message: "Create five numbered multiple-choice questions.",
            mode: "quiz",
            topic,
            level: studentLevel
        });

        quizQuestions = parseQuiz(result.response);
        quizAnswers = {};

        if (quizQuestions.length === 0) {
            container.textContent =
                "Couldn't read the quiz format. Please generate another quiz.";
            return;
        }

        renderQuiz();

    } catch (error) {
        container.textContent = error.message;
    }
}

function parseQuiz(text) {
    const blocks = text.split(/(?=^\s*Q\s*\d+\s*[.):])/im);

    const questions = [];

    for (const block of blocks) {
        const questionMatch = block.match(
            /^\s*Q\s*\d+\s*[.):]\s*([\s\S]*?)(?=^\s*A\s*[).])/im
        );

        const options = [...block.matchAll(
            /^\s*([A-D])\s*[).]\s*(.+)$/gim
        )];

        if (!questionMatch || options.length < 4) continue;

        questions.push({
            question: questionMatch[1].trim(),
            options: options.slice(0, 4).map(option => ({
                letter: option[1].toUpperCase(),
                text: option[2].trim()
            }))
        });
    }

    return questions.slice(0, 5);
}

function renderQuiz() {
    const container = document.getElementById("quizContent");

    container.replaceChildren();

    const heading = document.createElement("h3");
    heading.textContent = "Your Algebra Quiz";
    container.appendChild(heading);

    quizQuestions.forEach((question, index) => {
        const box = document.createElement("div");
        box.className = "quiz-question";

        const title = document.createElement("h4");
        title.textContent = `${index + 1}. ${question.question}`;
        box.appendChild(title);

        question.options.forEach(option => {
            const label = document.createElement("label");

            const radio = document.createElement("input");
            radio.type = "radio";
            radio.name = "question-" + index;
            radio.value = option.letter;

            radio.addEventListener("change", () => {
                quizAnswers[index] = option.letter;
            });

            label.appendChild(radio);
            label.appendChild(
                document.createTextNode(
                    `${option.letter}) ${option.text}`
                )
            );

            box.appendChild(label);
        });

        container.appendChild(box);
    });

    const button = document.createElement("button");
    button.className = "primary-btn";
    button.textContent = "Submit Quiz";
    button.addEventListener("click", submitQuiz);

    container.appendChild(button);
}

async function submitQuiz() {
    if (Object.keys(quizAnswers).length !== quizQuestions.length) {
        alert("Please answer all questions before submitting.");
        return;
    }

    const container = document.getElementById("quizContent");

    const button = container.querySelector("button");
    button.disabled = true;
    button.textContent = "Evaluating...";

    let correct = 0;

    try {
        for (let i = 0; i < quizQuestions.length; i++) {
            const q = quizQuestions[i];

            const option = q.options.find(
                item => item.letter === quizAnswers[i]
            );

            const result = await api("/api/evaluate", {
                question: q.question + "\nOptions:\n" +
                    q.options.map(o => `${o.letter}) ${o.text}`).join("\n"),
                answer: `${quizAnswers[i]}) ${option.text}`,
                topic: document.getElementById("quizTopic").value,
                level: studentLevel
            });

            if (result.correct) correct++;
        }

        const percentage = Math.round(
            (correct / quizQuestions.length) * 100
        );

        container.replaceChildren();

        const resultBox = document.createElement("div");
        resultBox.className = "quiz-result";

        const heading = document.createElement("h2");
        heading.textContent = "🎉 Quiz Completed!";

        const score = document.createElement("h3");
        score.textContent =
            `Your Score: ${correct}/${quizQuestions.length}`;

        const accuracy = document.createElement("p");
        accuracy.textContent = `Accuracy: ${percentage}%`;

        const message = document.createElement("p");
        message.textContent = percentage >= 80
            ? "Excellent work! You understand this topic well."
            : percentage >= 60
            ? "Good effort! A little more practice will help."
            : "Keep learning! Review the topic and try again.";

        resultBox.append(heading, score, accuracy, message);
        container.appendChild(resultBox);

        const retry = document.createElement("button");
        retry.className = "primary-btn";
        retry.textContent = "Try Another Quiz";
        retry.addEventListener("click", startQuiz);

        container.appendChild(retry);

        await loadProgress();

    } catch (error) {
        button.disabled = false;
        button.textContent = "Retry Quiz Evaluation";
        alert(error.message);
    }
}

// ---------------- PROGRESS ----------------

async function loadProgress() {
    try {
        const data = await api("/api/progress");

        document.getElementById("totalQuestions").textContent =
            data.attempted;

        document.getElementById("correctAnswers").textContent =
            data.correct;

        document.getElementById("accuracy").textContent =
            data.accuracy + "%";

        document.getElementById("progressAttempted").textContent =
            data.attempted;

        document.getElementById("progressCorrect").textContent =
            data.correct;

        document.getElementById("progressAccuracy").textContent =
            data.accuracy + "%";

        document.getElementById("recommendation").textContent =
            data.recommendation;

        document.getElementById("progressRecommendation").textContent =
            data.recommendation;

        updateTags("strengths", data.strengths);
        updateTags("weaknesses", data.weaknesses);

        updateChart(data.correct, data.incorrect);

    } catch (error) {
        console.error(error);
    }
}

function updateTags(id, values) {
    const container = document.getElementById(id);
    container.replaceChildren();

    if (!values || values.length === 0) {
        const span = document.createElement("span");
        span.textContent = "No data yet";
        container.appendChild(span);
        return;
    }

    values.forEach(value => {
        const span = document.createElement("span");
        span.textContent = value;
        container.appendChild(span);
    });
}

function updateChart(correct, incorrect) {
    const canvas = document.getElementById("progressChart");

    if (!canvas) return;

    if (progressChart) {
        progressChart.destroy();
    }

    progressChart = new Chart(canvas, {
        type: "doughnut",
        data: {
            labels: ["Correct Answers", "Incorrect Answers"],
            datasets: [{
                data: [correct, incorrect],
                backgroundColor: ["#21a675", "#f0a15b"],
                borderWidth: 0
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            plugins: {
                legend: {
                    position: "bottom"
                }
            }
        }
    });
}

// ---------------- NOTIFICATIONS ----------------

function showToast(message) {
    const toast = document.createElement("div");

    toast.textContent = message;

    Object.assign(toast.style, {
        position: "fixed",
        bottom: "25px",
        right: "25px",
        background: "#5140bd",
        color: "white",
        padding: "14px 20px",
        borderRadius: "10px",
        zIndex: "200",
        fontSize: "13px",
        boxShadow: "0 5px 20px #0002"
    });

    document.body.appendChild(toast);

    setTimeout(() => toast.remove(), 3000);
}
