"""
parser.py
---------
Extracts structured job postings from raw WhatsApp / social media messages.
Uses local Ollama via llm.py with regex fallback when Ollama is offline.
"""

import re
import config
from llm import call_llm_json

_NON_TECH_KEYWORDS = (
    "professor", "lecturer", "accounts officer", "junior clerk", "clerk",
    "veterinary", "peon", "driver", "stenographer", "nurse", "pharmacist",
)

_TECH_KEYWORDS = (
    "software", "sde", "developer", "engineer", "data", "ai", "ml",
    "machine learning", "frontend", "backend", "full stack", "fullstack",
    "full-stack", "devops", "cloud", "python", "java", "react", "node",
    "intern", "cybersecurity", "security", "analyst", "tech",
)


def _is_relevant_job(job: dict) -> bool:
    role = str(job.get("role") or "").lower()
    company = str(job.get("company") or "").lower()
    batch = str(job.get("batch") or "")

    if any(bad in role or bad in company for bad in _NON_TECH_KEYWORDS):
        return False

    if not any(kw in role for kw in _TECH_KEYWORDS):
        return False

    # Accept if batch matches TARGET_BATCH, or if batch is unspecified / all / fresher / intern
    if not batch or batch.lower() in ("none", "null", "any", "all", "n/a", "fresher"):
        return True
    if config.TARGET_BATCH in batch or config.TARGET_BATCH in role:
        return True
    return False


def _regex_fallback_parse(text: str) -> list[dict]:
    """Fallback heuristic parser if Ollama is unreachable."""
    jobs = []
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for line in lines:
        urls = re.findall(r"https?://\S+", line)
        url = urls[0].rstrip(".,;)") if urls else None

        # Pattern: "<Company> is hiring (for) <Role>"
        m = re.search(
            r"(?:^\d+[\.\)]\s*)?([A-Z][A-Za-z0-9&\.\-\s]{1,35}?)\s+is\s+hiring\s+(?:for\s+)?([A-Za-z0-9/\-\s\(\)]+?)(?:\s+for\s+|\s*[-–|.]|\s+Batch|\s+Stipend|\s+Link|\s+Apply|\s+https?://|$)",
            line,
            re.IGNORECASE,
        )
        if not m:
            continue

        company = m.group(1).strip()
        role = m.group(2).strip()
        batch_match = re.search(r"\b(202[4-8])\b", line)
        batch = batch_match.group(1) if batch_match else config.TARGET_BATCH
        stipend_match = re.search(r"stipend\s*[:\-]?\s*([A-Za-z0-9\.,/\s]+?)(?:\.|\s+Link|\s+https?://|$)", line, re.IGNORECASE)
        stipend = stipend_match.group(1).strip() if stipend_match else None

        candidate = {
            "company": company,
            "role": role,
            "batch": batch,
            "stipend": stipend,
            "location": None,
            "referral_url": url,
        }
        if _is_relevant_job(candidate):
            jobs.append(candidate)
    return jobs


def parse_message(text: str) -> list[dict]:
    if not text or not text.strip():
        return []

    safe_text = text.replace("\\", "\\\\").replace('"', '\\"')
    prompt = f"""
Analyze the following WhatsApp message and extract job details.
A message can contain multiple jobs.
Focus ONLY on Software Engineering, AI, Data Science, or Tech-related internships/full-time roles.
Ignore roles like Professor, Accounts, Clerk, or non-tech positions.

Format the output as a JSON list of objects.
Each object should have: company, role, batch, stipend, location, referral_url.
If a field is missing, use null. If batch is not explicitly mentioned, set batch to "{config.TARGET_BATCH}".

Message:
\"\"\"{safe_text}\"\"\"

Respond ONLY with the JSON list.
"""

    result = call_llm_json(prompt, temperature=0.2)
    jobs = []
    if isinstance(result, list):
        jobs = result
    elif isinstance(result, dict):
        if "jobs" in result and isinstance(result["jobs"], list):
            jobs = result["jobs"]
        elif "company" in result and "role" in result:
            jobs = [result]

    if not jobs:
        return _regex_fallback_parse(text)

    filtered_jobs = []
    for job in jobs:
        if isinstance(job, dict) and _is_relevant_job(job):
            if not job.get("batch"):
                job["batch"] = config.TARGET_BATCH
            filtered_jobs.append(job)

    return filtered_jobs


if __name__ == "__main__":
    test_text = (
        "1. Google is hiring SDE Intern for 2026 batch. Stipend: 1L. Link: https://google.com/careers\n"
        "2. Microsoft is hiring for 2025 batch. https://microsoft.com"
    )
    print(f"Parsing test text: {test_text}")
    print(parse_message(test_text))
