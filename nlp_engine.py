"""
nlp_engine.py
--------------
Self-contained NLP engine for the AI Interview Assistant — no external API
key required. Implements TF-IDF vectorization, cosine similarity, keyword
coverage, filler-word detection, and a weighted scoring model that produces
Communication, Confidence, and Technical Quality scores plus an aggregate
report with strengths and weaknesses.

To swap in a real LLM (OpenAI / Gemini) instead: replace the body of
`generate_feedback()` with an API call that returns the same dict shape.
"""

import re
from collections import Counter
import numpy as np

STOPWORDS = set("""
a an the is are was were be been being am do does did doing have has had
having i you he she it we they me him her us them my your his its our their
this that these those to of in on at for with as by from up down out over
under again further then once here there when where why how all any both
each few more most other some such no nor not only own same so than too very
can will just should now and or but if because until while about above below
between into through during before after
""".split())

FILLER_WORDS = {
    "um", "uh", "like", "basically", "actually", "literally", "you know",
    "sort of", "kind of", "i mean", "well", "so yeah", "stuff", "things",
    "maybe", "probably", "i guess", "i think", "honestly"
}

HEDGE_WORDS = {"maybe", "probably", "i guess", "i think", "not sure", "kind of", "sort of"}


def tokenize(text: str):
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return text.split()


def remove_stopwords(tokens):
    return [t for t in tokens if t not in STOPWORDS and len(t) > 1]


def sentence_split(text: str):
    sentences = re.split(r'[.!?]+', text)
    return [s.strip() for s in sentences if s.strip()]


class TfidfVectorizer:
    def __init__(self):
        self.vocab = {}

    def fit_transform(self, docs):
        tokenized_docs = [remove_stopwords(tokenize(d)) for d in docs]
        vocab = sorted(set(tok for doc in tokenized_docs for tok in doc))
        self.vocab = {word: i for i, word in enumerate(vocab)}
        n_docs, n_vocab = len(docs), len(vocab)

        tf = np.zeros((n_docs, n_vocab))
        for i, doc in enumerate(tokenized_docs):
            counts = Counter(doc)
            total = max(len(doc), 1)
            for word, c in counts.items():
                tf[i, self.vocab[word]] = c / total

        df = np.count_nonzero(tf > 0, axis=0)
        idf = np.log((1 + n_docs) / (1 + df)) + 1
        return tf * idf


def cosine_similarity(vec_a, vec_b):
    dot = np.dot(vec_a, vec_b)
    norm_a, norm_b = np.linalg.norm(vec_a), np.linalg.norm(vec_b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(dot / (norm_a * norm_b))


def semantic_similarity_score(answer: str, model_answer: str) -> float:
    vectorizer = TfidfVectorizer()
    matrix = vectorizer.fit_transform([answer, model_answer])
    if matrix.shape[1] == 0:
        return 0.0
    sim = cosine_similarity(matrix[0], matrix[1])
    return round(min(sim, 1.0) * 100, 1)


def keyword_coverage_score(answer: str, keywords: list) -> dict:
    answer_lower = answer.lower()
    matched, missed = [], []
    for kw in keywords:
        kw_lower = kw.lower()
        if kw_lower in answer_lower:
            matched.append(kw)
        else:
            parts = [p for p in kw_lower.split() if p not in STOPWORDS]
            if parts and all(p in answer_lower for p in parts):
                matched.append(kw)
            else:
                missed.append(kw)
    coverage_pct = round((len(matched) / len(keywords)) * 100, 1) if keywords else 0.0
    return {"matched": matched, "missed": missed, "coverage_pct": coverage_pct}


def filler_and_hedge_analysis(answer: str) -> dict:
    text = answer.lower()
    filler_found = Counter()
    for phrase in FILLER_WORDS:
        c = text.count(phrase)
        if c:
            filler_found[phrase] = c
    hedge_found = sum(text.count(h) for h in HEDGE_WORDS)
    total_words = max(len(tokenize(answer)), 1)
    filler_ratio = round((sum(filler_found.values()) / total_words) * 100, 1)
    hedge_ratio = round((hedge_found / total_words) * 100, 1)
    return {"filler_counts": dict(filler_found), "filler_ratio_pct": filler_ratio, "hedge_ratio_pct": hedge_ratio}


def structure_analysis(answer: str) -> dict:
    sentences = sentence_split(answer)
    words = tokenize(answer)
    word_count = len(words)
    sentence_count = len(sentences)
    avg_sentence_len = round(word_count / sentence_count, 1) if sentence_count else 0

    if word_count < 12:
        length_verdict = "too_short"
    elif word_count > 220:
        length_verdict = "too_long"
    else:
        length_verdict = "good"

    return {
        "word_count": word_count,
        "sentence_count": sentence_count,
        "avg_sentence_length": avg_sentence_len,
        "length_verdict": length_verdict,
    }


def compute_scores(semantic_score, coverage_pct, filler_ratio, hedge_ratio, structure):
    """Returns communication_score, confidence_score, technical_score (0-100 each)."""
    length_verdict = structure["length_verdict"]

    # Technical quality: how well the content matches expected concepts.
    technical_score = round(0.6 * semantic_score + 0.4 * coverage_pct, 1)
    if length_verdict == "too_short":
        technical_score = max(0, technical_score - 15)

    # Communication: structure quality + filler-word discipline.
    communication_score = 100.0
    communication_score -= min(filler_ratio * 2.5, 30)
    if length_verdict == "too_short":
        communication_score -= 25
    elif length_verdict == "too_long":
        communication_score -= 10
    if structure["sentence_count"] <= 1 and structure["word_count"] > 25:
        communication_score -= 10  # run-on, no sentence breaks
    communication_score = round(max(0, min(100, communication_score)), 1)

    # Confidence: inverse of hedging language + filler ratio.
    confidence_score = 100.0
    confidence_score -= min(hedge_ratio * 4, 35)
    confidence_score -= min(filler_ratio * 1.5, 20)
    if length_verdict == "too_short":
        confidence_score -= 15
    confidence_score = round(max(0, min(100, confidence_score)), 1)

    return communication_score, confidence_score, technical_score


def generate_feedback(question: str, answer: str, model_answer: str, keywords: list) -> dict:
    """Runs the full analysis pipeline for a single answer."""
    answer = (answer or "").strip()
    if not answer:
        return {
            "overall_score": 0, "verdict": "No Answer",
            "communication_score": 0, "confidence_score": 0, "technical_score": 0,
            "keyword_coverage": {"matched": [], "missed": keywords, "coverage_pct": 0},
            "filler_analysis": {"filler_counts": {}, "filler_ratio_pct": 0, "hedge_ratio_pct": 0},
            "structure": {"word_count": 0, "sentence_count": 0, "avg_sentence_length": 0, "length_verdict": "too_short"},
            "tips": ["No answer was recorded for this question — try to always give at least a brief response."],
        }

    semantic_score = semantic_similarity_score(answer, model_answer)
    keyword_result = keyword_coverage_score(answer, keywords)
    filler_result = filler_and_hedge_analysis(answer)
    structure_result = structure_analysis(answer)

    communication, confidence, technical = compute_scores(
        semantic_score, keyword_result["coverage_pct"],
        filler_result["filler_ratio_pct"], filler_result["hedge_ratio_pct"], structure_result
    )
    overall = round((communication + confidence + technical) / 3, 1)

    tips = []
    if structure_result["length_verdict"] == "too_short":
        tips.append("Your answer is quite brief — expand with a concrete example or more depth.")
    elif structure_result["length_verdict"] == "too_long":
        tips.append("Your answer runs long — practice tightening it to the most relevant points.")
    if keyword_result["missed"]:
        preview = ", ".join(keyword_result["missed"][:4])
        tips.append(f"Consider covering key concepts you missed, such as: {preview}.")
    if filler_result["filler_ratio_pct"] > 3:
        tips.append("Reduce filler words (e.g. 'um', 'like') to sound more polished.")
    if filler_result["hedge_ratio_pct"] > 3:
        tips.append("Reduce hedging phrases (e.g. 'I think', 'maybe') to sound more confident.")
    if semantic_score >= 75:
        tips.append("Strong alignment with the core concepts expected for this question.")
    if not tips:
        tips.append("Solid, well-structured answer — keep practicing for consistency under pressure.")

    if overall >= 80:
        verdict = "Excellent"
    elif overall >= 60:
        verdict = "Good"
    elif overall >= 40:
        verdict = "Needs Improvement"
    else:
        verdict = "Weak"

    return {
        "overall_score": overall,
        "verdict": verdict,
        "communication_score": communication,
        "confidence_score": confidence,
        "technical_score": technical,
        "keyword_coverage": keyword_result,
        "filler_analysis": filler_result,
        "structure": structure_result,
        "tips": tips,
    }


def aggregate_report(per_question_feedback: list) -> dict:
    """Combines feedback across all questions in a session into a final report."""
    if not per_question_feedback:
        return {
            "overall_score": 0, "communication_score": 0, "confidence_score": 0,
            "technical_score": 0, "strengths": [], "weaknesses": [], "verdict": "No Data",
        }

    n = len(per_question_feedback)
    avg = lambda key: round(sum(f[key] for f in per_question_feedback) / n, 1)

    overall = avg("overall_score")
    communication = avg("communication_score")
    confidence = avg("confidence_score")
    technical = avg("technical_score")

    dims = {"Communication": communication, "Confidence": confidence, "Technical Quality": technical}
    strengths = [f"{name} ({score}/100)" for name, score in dims.items() if score >= 70]
    weaknesses = [f"{name} ({score}/100)" for name, score in dims.items() if score < 55]
    if not strengths:
        strengths = ["Consistent effort across all questions — keep practicing to build stronger scores."]
    if not weaknesses:
        weaknesses = ["No major weak areas detected — great consistency!"]

    if overall >= 80:
        verdict = "Excellent — Interview Ready"
    elif overall >= 60:
        verdict = "Good — Minor Improvements Needed"
    elif overall >= 40:
        verdict = "Needs Improvement"
    else:
        verdict = "Requires Significant Practice"

    return {
        "overall_score": overall,
        "communication_score": communication,
        "confidence_score": confidence,
        "technical_score": technical,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "verdict": verdict,
    }
