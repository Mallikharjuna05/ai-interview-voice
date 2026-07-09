"""
app.py
-------
AI Interview Assistant (voice-enabled) — Flask application entry point.

Flow:
    /register, /login, /logout        -> auth
    /modes                             -> pick HR / Behavioral / DSA / System Design / Personalized
    /upload-resume                     -> (personalized mode) upload + parse resume
    /interview/<session_id>            -> live interview page (voice + text)
    /interview/submit                  -> (POST, AJAX) score an answer, return next question or completion
    /interview/<session_id>/report     -> final AI-generated report
    /history                           -> past interview sessions
"""

import os
import random
import json
import functools
import traceback

from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

import database
import nlp_engine
import resume_parser

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-key-change-in-production")
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB upload cap

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", os.path.join(BASE_DIR, "uploads"))
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
ALLOWED_EXTENSIONS = {"pdf", "docx"}

QUESTIONS_PATH = os.path.join(BASE_DIR, "data", "questions.json")
with open(QUESTIONS_PATH, "r") as f:
    QUESTION_BANK = json.load(f)

MODE_LABELS = {
    "hr": "HR Interview",
    "behavioral": "Behavioral Interview",
    "dsa": "Data Structures & Algorithms",
    "system_design": "System Design",
    "personalized": "Personalized (Resume-Based)",
}
QUESTIONS_PER_SESSION = 5

# Flat lookup: question_id -> question object, built once at startup.
ALL_QUESTIONS = {}
for mode_key in ("hr", "behavioral", "dsa", "system_design"):
    for q in QUESTION_BANK.get(mode_key, []):
        ALL_QUESTIONS[q["id"]] = q
for skill_key, qs in QUESTION_BANK.get("skills", {}).items():
    for q in qs:
        ALL_QUESTIONS[q["id"]] = q

database.init_db()


# ---------- Helpers ----------

def login_required(view):
    @functools.wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


@app.context_processor
def inject_user():
    return {"current_name": session.get("name")}


def pick_question_ids(mode, detected_skills=None, count=QUESTIONS_PER_SESSION):
    """Selects a randomized, non-repeating set of question IDs for a session."""
    if mode in QUESTION_BANK and mode != "skills":
        pool = [q["id"] for q in QUESTION_BANK[mode]]
        random.shuffle(pool)
        return pool[:count]

    if mode == "personalized":
        ids = []
        skills = detected_skills or []
        skill_bank = QUESTION_BANK.get("skills", {})
        if skills:
            per_skill = max(1, count // max(len(skills), 1))
            for skill in skills:
                skill_qs = [q["id"] for q in skill_bank.get(skill, [])]
                random.shuffle(skill_qs)
                ids.extend(skill_qs[:per_skill])
        # Pad with HR questions (and general skills) if we don't have enough yet.
        if len(ids) < count:
            filler_pool = [q["id"] for q in QUESTION_BANK.get("hr", [])]
            random.shuffle(filler_pool)
            for fid in filler_pool:
                if fid not in ids:
                    ids.append(fid)
                if len(ids) >= count:
                    break
        if len(ids) < count:
            all_skill_ids = [qid for qs in skill_bank.values() for qid in [x["id"] for x in qs]]
            random.shuffle(all_skill_ids)
            for aid in all_skill_ids:
                if aid not in ids:
                    ids.append(aid)
                if len(ids) >= count:
                    break
        random.shuffle(ids)
        return ids[:count]

    return []


# ---------- Auth ----------

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        try:
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")

            if not name or not email or not password:
                flash("Please fill out all fields.", "error")
                return render_template("register.html")
            if len(password) < 6:
                flash("Password must be at least 6 characters.", "error")
                return render_template("register.html")
            if database.get_user_by_email(email):
                flash("An account with that email already exists.", "error")
                return render_template("register.html")

            user_id = database.create_user(name, email, generate_password_hash(password))
            session["user_id"] = user_id
            session["name"] = name
            flash(f"Welcome, {name}! Let's get you interview-ready.", "success")
            return redirect(url_for("modes"))
        except Exception:
            traceback.print_exc()
            flash("Something went wrong creating your account. Please try again.", "error")
            return render_template("register.html")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = database.get_user_by_email(email)
            if not user or not check_password_hash(user["password_hash"], password):
                flash("Invalid email or password.", "error")
                return render_template("login.html")
            session["user_id"] = user["id"]
            session["name"] = user["name"]
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(url_for("modes"))
        except Exception:
            traceback.print_exc()
            flash("Something went wrong logging you in. Please try again.", "error")
            return render_template("login.html")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


# ---------- Public / Home ----------

@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("modes"))
    return render_template("index.html")


# ---------- Mode selection & resume upload ----------

@app.route("/modes")
@login_required
def modes():
    return render_template("modes.html", mode_labels=MODE_LABELS)


@app.route("/interview/start", methods=["POST"])
@login_required
def start_interview():
    mode = request.form.get("mode", "")
    if mode not in MODE_LABELS:
        flash("Please choose a valid interview mode.", "error")
        return redirect(url_for("modes"))

    if mode == "personalized":
        return redirect(url_for("upload_resume"))

    try:
        question_ids = pick_question_ids(mode)
        if not question_ids:
            flash("No questions are available for that mode right now.", "error")
            return redirect(url_for("modes"))

        session_id = database.create_session(session["user_id"], mode)
        session["active_session_id"] = session_id
        session["question_queue"] = question_ids
        session["current_index"] = 0
        return redirect(url_for("interview", session_id=session_id))
    except Exception:
        traceback.print_exc()
        flash("Could not start the interview. Please try again.", "error")
        return redirect(url_for("modes"))


@app.route("/upload-resume", methods=["GET", "POST"])
@login_required
def upload_resume():
    if request.method == "POST":
        try:
            file = request.files.get("resume")
            if not file or file.filename == "":
                flash("Please choose a resume file to upload.", "error")
                return render_template("upload_resume.html")

            if not resume_parser.allowed_file(file.filename, ALLOWED_EXTENSIONS):
                flash("Only PDF and DOCX files are supported.", "error")
                return render_template("upload_resume.html")

            filename = secure_filename(f"{session['user_id']}_{file.filename}")
            filepath = os.path.join(UPLOAD_FOLDER, filename)
            file.save(filepath)

            result = resume_parser.process_resume(filepath)
            detected_skills = result.get("skills", [])

            if not result.get("success"):
                flash("We couldn't read text from that resume, so we'll use a general question set instead.", "error")

            question_ids = pick_question_ids("personalized", detected_skills)
            session_id = database.create_session(
                session["user_id"], "personalized", filename, detected_skills
            )
            session["active_session_id"] = session_id
            session["question_queue"] = question_ids
            session["current_index"] = 0

            if detected_skills:
                flash(f"Resume analyzed — personalizing questions for: {', '.join(detected_skills)}.", "success")
            else:
                flash("Resume uploaded — using a general mixed question set.", "success")

            return redirect(url_for("interview", session_id=session_id))
        except Exception:
            traceback.print_exc()
            flash("Something went wrong processing your resume. Please try again.", "error")
            return render_template("upload_resume.html")

    return render_template("upload_resume.html")


# ---------- Interview flow ----------

@app.route("/interview/<int:session_id>")
@login_required
def interview(session_id):
    if session.get("active_session_id") != session_id:
        flash("That interview session is not active.", "error")
        return redirect(url_for("modes"))

    idx = session.get("current_index", 0)
    queue = session.get("question_queue", [])
    if idx >= len(queue):
        return redirect(url_for("interview_report", session_id=session_id))

    question_id = queue[idx]
    question = ALL_QUESTIONS.get(question_id)
    if not question:
        # Skip any bad/missing id defensively rather than crashing.
        session["current_index"] = idx + 1
        return redirect(url_for("interview", session_id=session_id))

    db_session = database.get_session(session_id)
    mode_label = MODE_LABELS.get(db_session["mode"], db_session["mode"]) if db_session else ""

    return render_template(
        "interview.html",
        question=question,
        question_number=idx + 1,
        total_questions=len(queue),
        mode_label=mode_label,
        session_id=session_id,
    )


@app.route("/interview/submit", methods=["POST"])
@login_required
def submit_answer():
    try:
        data = request.get_json(force=True, silent=True) or {}
        session_id = data.get("session_id")
        question_id = data.get("question_id")
        answer = (data.get("answer") or "").strip()

        if session.get("active_session_id") != session_id:
            return jsonify({"error": "invalid_session"}), 400

        question = ALL_QUESTIONS.get(question_id)
        if not question:
            return jsonify({"error": "invalid_question"}), 400

        feedback = nlp_engine.generate_feedback(
            question["question"], answer, question["model_answer"], question["keywords"]
        )
        database.save_response(session_id, question_id, question["question"], answer, feedback)

        idx = session.get("current_index", 0) + 1
        session["current_index"] = idx
        queue = session.get("question_queue", [])
        done = idx >= len(queue)

        response = {"feedback": feedback, "done": done}
        if not done:
            next_q = ALL_QUESTIONS.get(queue[idx])
            response["next_question"] = {
                "id": next_q["id"], "question": next_q["question"],
                "number": idx + 1, "total": len(queue),
            }
        return jsonify(response)
    except Exception:
        traceback.print_exc()
        return jsonify({"error": "server_error"}), 500


@app.route("/interview/<int:session_id>/report")
@login_required
def interview_report(session_id):
    db_session = database.get_session(session_id)
    if not db_session or db_session["user_id"] != session["user_id"]:
        flash("Interview report not found.", "error")
        return redirect(url_for("modes"))

    responses = database.get_session_responses(session_id)

    if db_session["status"] != "completed":
        feedback_list = []
        for r in responses:
            feedback_list.append({
                "overall_score": r["overall_score"],
                "communication_score": r["communication_score"],
                "confidence_score": r["confidence_score"],
                "technical_score": r["technical_score"],
            })
        report = nlp_engine.aggregate_report(feedback_list)
        database.complete_session(session_id, report)
        db_session = database.get_session(session_id)

    for r in responses:
        r["tips"] = json.loads(r["tips"]) if r["tips"] else []

    strengths = json.loads(db_session["strengths"]) if db_session["strengths"] else []
    weaknesses = json.loads(db_session["weaknesses"]) if db_session["weaknesses"] else []

    # Clear active-session tracking now that it's complete.
    if session.get("active_session_id") == session_id:
        session.pop("active_session_id", None)
        session.pop("question_queue", None)
        session.pop("current_index", None)

    return render_template(
        "report.html",
        db_session=db_session,
        responses=responses,
        strengths=strengths,
        weaknesses=weaknesses,
        mode_label=MODE_LABELS.get(db_session["mode"], db_session["mode"]),
    )


# ---------- History ----------

@app.route("/history")
@login_required
def history():
    sessions = database.get_user_history(session["user_id"])
    for s in sessions:
        s["mode_label"] = MODE_LABELS.get(s["mode"], s["mode"])
    stats = database.get_user_stats(session["user_id"])
    return render_template("history.html", sessions=sessions, stats=stats, mode_labels=MODE_LABELS)


# ---------- Error handlers ----------

@app.errorhandler(404)
def not_found(e):
    return render_template("error.html", code=404, message="Page not found."), 404


@app.errorhandler(413)
def too_large(e):
    return render_template("error.html", code=413, message="File too large — please upload a resume under 8MB."), 413


@app.errorhandler(500)
def server_error(e):
    return render_template("error.html", code=500, message="Something went wrong on our end. Please try again."), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
