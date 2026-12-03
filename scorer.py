"""
scorer.py
---------
Scores job fit (0-100) against the candidate's Master Resume using local Ollama
via llm.py, with a keyword-overlap fallback when Ollama is unavailable or JD
text is minimal.
"""

import re
from llm import call_llm_json

_STOPWORDS = frozenset({
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "will", "have", "has", "had", "not", "but", "you", "your", "our", "can",
    "all", "any", "into", "more", "other", "such", "than", "then", "them",
    "these", "they", "who", "what", "when", "where", "which", "while", "work",
    "working", "team", "role", "job", "company", "looking", "experience",
    "years", "ability", "strong", "good", "knowledge", "skills", "using",
})


def _heuristic_score(jd_text: str, master_resume_text: str) -> tuple[int, str]:
    """Keyword overlap scorer used as fallback when LLM fails."""
    if not jd_text or "Could not find JD for" in jd_text:
        return 0, "Could not retrieve valid job description"

    resume_lower = master_resume_text.lower()
    jd_tokens = set(re.findall(r"[a-zA-Z][a-zA-Z0-9\+\#\.]{1,20}", jd_text.lower()))
    jd_keywords = {t for t in jd_tokens if t not in _STOPWORDS and len(t) > 2}
    if not jd_keywords:
        return 0, "Insufficient keywords in JD"

    matched = [kw for kw in jd_keywords if kw in resume_lower]
    ratio = len(matched) / max(len(jd_keywords), 1)
    score = min(95, max(25, int(ratio * 160)))
    top_matches = ", ".join(sorted(matched)[:6])
    return score, f"Heuristic keyword match ({len(matched)} terms matched: {top_matches})"


def score_job(jd_text: str, master_resume_text: str) -> tuple[int, str]:
    if not jd_text or not master_resume_text:
        return 0, "Missing JD or Master Resume"

    if jd_text.startswith("Could not find JD for"):
        return 0, "Job description unavailable"

    prompt = f"""
Compare the following Job Description (JD) with the Master Resume.
Score the candidate's fit from 0 to 100 based on technical skills, projects, and experience level.

JD:
\"\"\"{jd_text[:2500]}\"\"\"

Master Resume:
\"\"\"{master_resume_text[:2500]}\"\"\"

Respond ONLY with a JSON object: {{"score": 85, "reason": "Short explanation"}}
"""

    result = call_llm_json(prompt, temperature=0.2)
    if isinstance(result, dict) and "score" in result:
        try:
            score = int(float(result.get("score", 0)))
            score = max(0, min(100, score))
            reason = str(result.get("reason") or "Scored by LLM")
            return score, reason
        except (ValueError, TypeError):
            pass

    return _heuristic_score(jd_text, master_resume_text)


if __name__ == "__main__":
    jd = "Seeking a Python developer with experience in Playwright and LLMs."
    resume = "I am a senior developer skilled in Python, web automation with Playwright, and AI integration."
    print(score_job(jd, resume))
