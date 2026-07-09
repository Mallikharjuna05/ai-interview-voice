# VoxaPrep — AI Interview Assistant 🎙️

A voice-enabled AI interview practice platform: upload your resume for
personalized questions, answer out loud or by typing, and get instant
AI-generated feedback on communication, confidence, and technical quality —
across HR, Behavioral, DSA, and System Design modes.

Built with **Python, Flask, SQLite, and a self-contained NLP engine** — plus
the browser's native **Web Speech API** for real voice input/output (no
external speech API key required).

---

## ✨ Features

- **Resume upload & personalized questions** — upload a PDF/DOCX resume;
  text is extracted (`pypdf` / `python-docx`) and matched against a skill
  list (Python, SQL, Java, JavaScript, React, AWS, ML) to tailor the
  technical questions to your actual background.
- **Voice-based interview** — speech-to-text via the browser's
  `SpeechRecognition` API transcribes your spoken answers live into the
  answer box; text-to-speech via `speechSynthesis` reads each question
  aloud. Typing always works as a fallback, and the UI detects unsupported
  browsers gracefully instead of breaking.
- **AI feedback on 3 dimensions** — every answer is scored on
  **Communication** (structure, filler words), **Confidence** (hedging
  language), and **Technical Quality** (TF-IDF semantic similarity +
  keyword coverage against a model answer).
- **Interview report** — a final aggregated report with an overall score,
  a verdict, auto-generated **strengths and weaknesses**, and a full
  question-by-question breakdown with tips.
- **Four interview modes** — HR, Behavioral, DSA, System Design — plus a
  fifth **Personalized** mode driven by your resume.
- **Authentication & history** — hashed-password accounts (Werkzeug), and
  every completed session is saved so you can revisit past reports and
  track your average/best scores over time.
- **Error handling** — file-type/size validation, safe fallbacks when
  resume parsing fails or a browser lacks speech support, and custom
  404/413/500 pages so nothing dead-ends in a raw stack trace.

## 🏗️ Architecture

```
ai-interview-voice/
├── app.py               # Flask routes: auth, modes, resume upload, interview flow, history
├── nlp_engine.py          # TF-IDF similarity, keyword coverage, filler/hedge detection, scoring
├── resume_parser.py        # PDF/DOCX text extraction + skill detection
├── database.py               # SQLite schema + persistence (users, sessions, responses)
├── data/questions.json         # Question bank: hr, behavioral, dsa, system_design, skills{}
├── templates/                    # Jinja2 HTML templates
├── static/style.css, script.js     # UI + Web Speech API integration
├── requirements.txt
├── Procfile                          # for Render deployment
└── runtime.txt
```

### Where the "AI" comes from

All scoring runs through `nlp_engine.py` — a hand-built TF-IDF vectorizer +
cosine similarity engine (no scikit-learn, no external API), so the app
works instantly on a free hosting tier with zero API keys. If you want to
swap in a real LLM (OpenAI/Gemini) for even richer feedback or dynamically
generated questions, that's a single, clearly-marked function to replace:
`nlp_engine.generate_feedback()`.

## 🖥️ Run locally

```bash
git clone <your-repo-url>
cd ai-interview-voice
python3 -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Visit `http://127.0.0.1:5000`. The database and uploads folder are created
automatically. **Use Chrome or Edge** for the voice features — Web Speech
API support in Safari/Firefox is limited; typing always works everywhere.

## ☁️ Deploy on Render (free tier)

1. Push this folder to a new GitHub repo.
2. Go to [render.com](https://render.com) → **New +** → **Web Service** → connect your repo.
3. Settings:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app`
4. Add an environment variable `SECRET_KEY` with any random string.
5. Click **Create Web Service** — you'll get a live HTTPS URL like
   `https://voxaprep.onrender.com`. (Voice features need HTTPS, which
   Render provides automatically.)

> ⚠️ Free-tier note: Render's free SQLite storage is **ephemeral** — data
> resets on redeploys/restarts. That's fine for a portfolio demo. For
> persistent data, upgrade to a paid Render disk or an external database.

## 📄 Resume bullet points (matches this project)

- Developed a voice-enabled AI interview preparation platform supporting
  resume-personalized questions, speech-to-text/text-to-speech, and
  multiple interview modes (HR, Behavioral, DSA, System Design).
- Built a custom NLP scoring engine (TF-IDF, cosine similarity, keyword
  coverage) to generate real-time feedback on communication, confidence,
  and technical quality, with a full session report and history tracking.
- Implemented resume parsing (PDF/DOCX) with automatic skill detection to
  personalize technical interview questions to the candidate's background.
- **Technologies:** Python, Flask, SQLite, NLP, Web Speech API, HTML/CSS/JS

## 🔮 Possible extensions

- Swap the local NLP engine for a real LLM (OpenAI/Gemini) for richer,
  more nuanced feedback and dynamically generated questions.
- Add a persistent Postgres database for production use.
- Record and store audio clips alongside transcripts for playback review.
