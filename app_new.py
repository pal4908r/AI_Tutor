
import os
import json
import sqlite3
from datetime import datetime

from flask import Flask, render_template, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
from google import genai

load_dotenv()

app = Flask(__name__)
CORS(app) 

app.secret_key = os.getenv("FLASK_SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY missing from .env")

DB_NAME = "tutor.db"

api_key = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

client = genai.Client(api_key=api_key) if api_key else None

print("Gemini API key loaded:", bool(api_key))
print("Gemini model:", MODEL)


TOPICS = [
    "Variables and Constants",
    "Algebraic Expressions",
    "Like and Unlike Terms",
    "Addition and Subtraction of Expressions",
    "Multiplication of Expressions",
    "Simple Linear Equations",
    "Algebraic Word Problems",
    "Basic Algebraic Identities"
]

LEVELS = ["Beginner", "Intermediate", "Advanced"]

SYSTEM_PROMPT = """
You are a friendly Class 8 Mathematics Algebra teacher.

Teach only Class 8 Algebra.

Use simple language, step-by-step explanations,
worked examples, hints and encouragement.

Topics:
Variables and constants, algebraic expressions,
like and unlike terms, addition and subtraction,
multiplication, linear equations, word problems,
and basic algebraic identities.

Adapt to the student's level.
Never shame students.
Check calculations carefully.
Never pretend incorrect answers are correct.
"""


# DATABASE CONNECTION

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn


# DATABASE INITIALIZATION

def init_db():
    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            level TEXT DEFAULT 'Beginner',
            created_at TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER,
            topic TEXT,
            mode TEXT,
            question TEXT,
            answer TEXT,
            correct INTEGER,
            created_at TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS practice_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT UNIQUE,
            answer TEXT,
            explanation TEXT,
            hint TEXT,
            topic TEXT
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS quiz_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            question TEXT UNIQUE,
            options TEXT,
            correct_answer TEXT,
            explanation TEXT,
            topic TEXT
        )
    """)

    conn.commit()
    conn.close()


init_db()


# HELPER FUNCTIONS

def get_student():
    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students ORDER BY id DESC LIMIT 1"
    ).fetchone()

    conn.close()
    return student


def ask_ai(prompt):
    if not client:
        raise RuntimeError("Gemini API key is missing.")

    response = client.models.generate_content(
        model=MODEL,
        contents=SYSTEM_PROMPT + "\n\n" + prompt
    )

    if not response.text:
        raise RuntimeError("Empty AI response.")

    return response.text.strip()


def extract_json(text):
    text = text.strip()
    text = text.replace("```json", "").replace("```", "").strip()

    start = min(
        [i for i in [text.find("{"), text.find("[")] if i >= 0],
        default=-1
    )

    if start < 0:
        raise ValueError("AI did not return JSON.")

    end = max(text.rfind("}"), text.rfind("]"))

    return json.loads(text[start:end + 1])


def clean_topic(topic):
    return topic if topic in TOPICS else TOPICS[0]


def clean_level(level):
    return level if level in LEVELS else "Beginner"


def save_attempt(topic, mode, question, answer, correct):
    student = get_student()

    if not student:
        return

    conn = get_db()

    conn.execute("""
        INSERT INTO attempts
        (student_id, topic, mode, question, answer,
         correct, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        student["id"],
        topic,
        mode,
        question,
        answer,
        int(correct),
        datetime.now().isoformat()
    ))

    conn.commit()
    conn.close()

# ---------------- HOME PAGE ----------------

@app.route("/")
def home():
    return render_template("index.html")


# ---------------- STUDENT PROFILE ----------------

@app.route("/api/profile", methods=["GET", "POST"])
def profile():

    conn = get_db()

    if request.method == "POST":

        data = request.get_json() or {}

        name = str(data.get("name", "")).strip()[:60]
        level = clean_level(data.get("level", "Beginner"))

        if not name:
            conn.close()
            return jsonify({"error": "Enter your name."}), 400

        student = conn.execute(
            "SELECT id FROM students ORDER BY id DESC LIMIT 1"
        ).fetchone()

        if student:

            conn.execute("""
                UPDATE students
                SET name=?, level=?
                WHERE id=?
            """, (name, level, student["id"]))

        else:

            conn.execute("""
                INSERT INTO students
                (name, level, created_at)
                VALUES (?, ?, ?)
            """, (
                name,
                level,
                datetime.now().isoformat()
            ))

        conn.commit()
        conn.close()

        return jsonify({
            "success": True,
            "name": name,
            "level": level
        })

    student = conn.execute(
        "SELECT * FROM students ORDER BY id DESC LIMIT 1"
    ).fetchone()

    conn.close()

    return jsonify(
        dict(student) if student
        else {"name": "", "level": "Beginner"}
    )


# ---------------- TOPICS ----------------

@app.route("/api/topics")
def topics():
    return jsonify(TOPICS)


# ---------------- AI LEARNING MODES ----------------

@app.route("/api/chat", methods=["POST"])
def chat():

    data = request.get_json() or {}

    message = str(data.get("message", "")).strip()[:2000]
    mode = data.get("mode", "learn")

    topic = clean_topic(data.get("topic"))
    level = clean_level(data.get("level"))

    if not message:
        return jsonify({"error": "Enter a message."}), 400

    if mode not in ["learn", "practice", "quiz", "doubt"]:
        return jsonify({"error": "Invalid mode."}), 400

    try:

        # LEARN MODE

        if mode == "learn":

            prompt = f"""
            TEACHING MODE

            Student level: {level}
            Topic: {topic}

            Student request: {message}

            Explain using:

            1. Simple definition
            2. Step-by-step explanation
            3. Worked example
            4. One question to test understanding

            Use language suitable for Class 8.
            """

            answer = ask_ai(prompt)

            return jsonify({
                "success": True,
                "response": answer,
                "mode": mode
            })


        # DOUBT SOLVER MODE

        if mode == "doubt":

            prompt = f"""
            DOUBT SOLVER MODE

            Student level: {level}
            Topic: {topic}

            Student doubt: {message}

            Explain the solution step by step.
            Include calculations and a similar example.
            """

            answer = ask_ai(prompt)

            return jsonify({
                "success": True,
                "response": answer,
                "mode": mode
            })


        # PRACTICE MODE

        if mode == "practice":

            prompt = f"""
            Generate ONE Class 8 algebra practice question.

            Topic: {topic}
            Level: {level}

            Return ONLY valid JSON:

            {{
                "question": "Question",
                "answer": "Correct answer",
                "hint": "Useful hint",
                "explanation": "Step-by-step solution"
            }}

            Make sure there is one unambiguous correct answer.
            Do not reveal the answer in the question.
            """

            result = extract_json(ask_ai(prompt))

            question = str(result["question"]).strip()
            answer = str(result["answer"]).strip()
            hint = str(result.get("hint", ""))
            explanation = str(result.get("explanation", ""))

            conn = get_db()

            conn.execute("""
                INSERT OR REPLACE INTO practice_questions
                (question, answer, explanation, hint, topic)
                VALUES (?, ?, ?, ?, ?)
            """, (
                question,
                answer,
                explanation,
                hint,
                topic
            ))

            conn.commit()
            conn.close()

            display = question

            if hint:
                display += "\n\nHint: " + hint

            return jsonify({
                "success": True,
                "response": display,
                "mode": mode
            })


        # QUIZ MODE

        if mode == "quiz":

            prompt = f"""
            Generate exactly FIVE Class 8 Algebra MCQs.

            Topic: {topic}
            Level: {level}

            Return ONLY valid JSON:

            {{
                "questions": [
                    {{
                        "question": "Question",
                        "options": {{
                            "A": "Option A",
                            "B": "Option B",
                            "C": "Option C",
                            "D": "Option D"
                        }},
                        "correct_answer": "A",
                        "explanation": "Explanation"
                    }}
                ]
            }}

            Rules:
            - Exactly five questions.
            - Four options per question.
            - Only one correct answer.
            - Check mathematical accuracy.
            """

            result = extract_json(ask_ai(prompt))

            questions = result.get("questions", [])

            if len(questions) != 5:
                raise ValueError("Five questions were not generated.")

            conn = get_db()

            conn.execute("DELETE FROM quiz_questions")

            display_parts = []

            for index, item in enumerate(questions):

                question = str(item["question"]).strip()
                options = item["options"]
                correct = str(item["correct_answer"]).upper()

                if set(options) != {"A", "B", "C", "D"}:
                    raise ValueError("Invalid quiz options.")

                if correct not in ["A", "B", "C", "D"]:
                    raise ValueError("Invalid correct answer.")

                conn.execute("""
                    INSERT INTO quiz_questions
                    (question, options, correct_answer, explanation, topic)
                    VALUES (?, ?, ?, ?, ?)
                """, (
                    question,
                    json.dumps(options),
                    correct,
                    str(item.get("explanation", "")),
                    topic
                ))

                block = f"Q{index + 1}. {question}\n"

                for letter in ["A", "B", "C", "D"]:
                    block += f"{letter}) {options[letter]}\n"

                display_parts.append(block)

            conn.commit()
            conn.close()

            return jsonify({
                "success": True,
                "response": "\n".join(display_parts),
                "mode": mode
            })

    except Exception:

        app.logger.exception("AI generation failed")

        return jsonify({
            "error": "AI generation failed. Check your Gemini API key and internet connection."
        }), 502

# ---------------- ANSWER EVALUATION ----------------

@app.route("/api/evaluate", methods=["POST"])
def evaluate():

    data = request.get_json() or {}

    question = str(data.get("question", "")).strip()[:1500]
    answer = str(data.get("answer", "")).strip()[:500]

    if not question or not answer:
        return jsonify({
            "error": "Question and answer are required."
        }), 400

    
    import re

    # Normalize the question received from the frontend.
    # Remove quiz options and practice hints.

    lookup_question = question.split("\nOptions:", 1)[0].strip()

    lookup_question = re.split(
    r"\n\s*Hint:",
    lookup_question,
    maxsplit=1,
    flags=re.IGNORECASE
    )[0].strip()

    # Remove quiz numbering such as Q1. or Q2)
    lookup_question = re.sub(
    r"^\s*Q\s*\d+\s*[.):]\s*",
    "",
    lookup_question,
    flags=re.IGNORECASE
    )

    conn = get_db()

    quiz = conn.execute("""
    SELECT * FROM quiz_questions
    WHERE question = ?
    """, (lookup_question,)).fetchone()


    if quiz:

        options = json.loads(quiz["options"])
        correct_letter = quiz["correct_answer"]

        import re

        match = re.match(
            r"^([A-D])(?:\s*[).:]|\s*$)",
            answer,
            re.IGNORECASE
        )

        selected = match.group(1).upper() if match else None

        if not selected:
            for letter, option in options.items():
                if answer.casefold() == option.casefold():
                    selected = letter
                    break

        correct = selected == correct_letter

        feedback = (
            "RESULT: CORRECT\n\n"
            if correct else "RESULT: INCORRECT\n\n"
        )

        feedback += (
            f"CORRECT ANSWER: {correct_letter}) "
            f"{options[correct_letter]}\n\n"
            f"EXPLANATION:\n{quiz['explanation']}\n\n"
            "Keep practising. You are improving!"
        )

        topic = quiz["topic"]

        conn.close()

        save_attempt(
            topic,
            "quiz",
            question,
            answer,
            correct
        )

        return jsonify({
            "success": True,
            "correct": correct,
            "feedback": feedback
        })


    # CHECK IF IT IS A PRACTICE QUESTION

    practice = conn.execute("""
        SELECT * FROM practice_questions
        WHERE question = ?
     """, (lookup_question,)).fetchone()

    conn.close()

    if practice:

        prompt = f"""
        Evaluate this Class 8 Algebra answer.

        Question: {question}

        Student answer: {answer}

        Correct answer: {practice['answer']}

        Explanation: {practice['explanation']}

        Accept mathematically equivalent answers.

        First line must be exactly:

        RESULT: CORRECT

        or

        RESULT: INCORRECT

        Then explain the answer step by step.
        """

        try:

            feedback = ask_ai(prompt)

            first_line = feedback.splitlines()[0].strip().upper()

            correct = first_line == "RESULT: CORRECT"

            save_attempt(
                practice["topic"],
                "practice",
                question,
                answer,
                correct
            )

            return jsonify({
                "success": True,
                "correct": correct,
                "feedback": feedback
            })

        except Exception:

            app.logger.exception("Practice evaluation failed")

            return jsonify({
                "error": "Unable to evaluate the answer."
            }), 502


    # GENERAL ALGEBRA ANSWER EVALUATION

    try:

        feedback = ask_ai(f"""
        Evaluate this Class 8 algebra answer.

        Question: {question}

        Student answer: {answer}

        Solve the question independently.

        First line must be exactly:
        RESULT: CORRECT
        or
        RESULT: INCORRECT

        Then provide the correct answer and explanation.
        """)

        first_line = feedback.splitlines()[0].strip().upper()

        correct = first_line == "RESULT: CORRECT"

        save_attempt(
            "Variables and Constants",
            "practice",
            question,
            answer,
            correct
        )

        return jsonify({
            "success": True,
            "correct": correct,
            "feedback": feedback
        })

    except Exception:

        app.logger.exception("Evaluation failed")

        return jsonify({
            "error": "Unable to evaluate your answer."
        }), 502

# ---------------- PROGRESS DASHBOARD ----------------

@app.route("/api/progress")
def progress():

    student = get_student()

    if not student:
        return jsonify({
            "attempted": 0,
            "correct": 0,
            "incorrect": 0,
            "accuracy": 0,
            "strengths": [],
            "weaknesses": [],
            "recommendation": "Start learning algebra!"
        })

    conn = get_db()

    stats = conn.execute("""
        SELECT
            COUNT(*) AS attempted,
            COALESCE(SUM(correct), 0) AS correct
        FROM attempts
        WHERE student_id = ?
    """, (student["id"],)).fetchone()

    topic_stats = conn.execute("""
        SELECT
            topic,
            COUNT(*) AS total,
            SUM(correct) AS correct
        FROM attempts
        WHERE student_id = ?
        GROUP BY topic
    """, (student["id"],)).fetchall()

    conn.close()

    attempted = stats["attempted"]
    correct = stats["correct"]
    incorrect = attempted - correct

    accuracy = (
        round(correct / attempted * 100)
        if attempted else 0
    )

    strengths = []
    weaknesses = []

    for item in topic_stats:

        if item["correct"] / item["total"] >= 0.7:
            strengths.append(item["topic"])
        else:
            weaknesses.append(item["topic"])

    if weaknesses:
        recommendation = "Practice " + weaknesses[0] + " more."

    elif attempted == 0:
        recommendation = "Complete your first practice question."

    elif accuracy >= 80:
        recommendation = "Excellent! Try advanced algebra."

    else:
        recommendation = "Continue practising algebra."

    return jsonify({
        "attempted": attempted,
        "correct": correct,
        "incorrect": incorrect,
        "accuracy": accuracy,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "recommendation": recommendation
    })


# ---------------- RESET PROGRESS ----------------

@app.route("/api/reset", methods=["POST"])
def reset():

    student = get_student()

    if student:

        conn = get_db()

        conn.execute(
            "DELETE FROM attempts WHERE student_id = ?",
            (student["id"],)
        )

        conn.commit()
        conn.close()

    return jsonify({
        "success": True,
        "message": "Progress reset successfully."
    })


# ---------------- START APPLICATION ----------------

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

