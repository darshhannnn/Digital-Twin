"""
analyzer.py
-----------
AI analysis suite powered by local Ollama with deterministic fallbacks.

Functions
---------
get_skill_gap(jd_text, resume_text)     -> dict  {missing_skills, learning_resources, ...}
get_interview_prep(jd_text, resume)     -> dict  {questions: [{q, model_answer}]}
estimate_salary(jd_text, role, company) -> dict  {monthly_range, annual_range, currency, reasoning}
"""

from llm import call_llm_json

_KNOWN_SKILLS = [
    "Python", "JavaScript", "TypeScript", "Java", "C++", "Go", "Rust", "SQL",
    "React", "Node.js", "Express", "FastAPI", "Flask", "Django", "Spring Boot",
    "NestJS", "Next.js", "Angular", "Vue", "Docker", "Kubernetes", "AWS", "GCP",
    "Azure", "Linux", "Git", "PostgreSQL", "MongoDB", "MySQL", "Redis", "Kafka",
    "GraphQL", "REST API", "PyTorch", "TensorFlow", "Scikit-learn", "LLM", "NLP",
    "Playwright", "Selenium", "CI/CD", "Microservices", "System Design",
]


def _fallback_skill_gap(jd_text: str, resume_text: str) -> dict:
    jd_lower = (jd_text or "").lower()
    res_lower = (resume_text or "").lower()
    jd_skills = [s for s in _KNOWN_SKILLS if s.lower() in jd_lower]
    if not jd_skills:
        jd_skills = ["Python", "SQL", "REST API", "Git"]

    matched = [s for s in jd_skills if s.lower() in res_lower]
    missing = [s for s in jd_skills if s.lower() not in res_lower]
    pct = int(round((len(matched) / max(len(jd_skills), 1)) * 100))

    return {
        "match_score_pct": pct,
        "matched_skills": matched,
        "missing_skills": missing,
        "learning_resources": [
            {"skill": s, "resource": f"Official {s} documentation & roadmap.sh"}
            for s in missing[:4]
        ],
        "summary": f"Matched {len(matched)} of {len(jd_skills)} key technical skills identified in the JD.",
    }


def get_skill_gap(jd_text: str, resume_text: str) -> dict:
    prompt = f"""
Analyze how well the candidate's resume matches the Job Description.

JD:
\"\"\"{jd_text[:2500]}\"\"\"

Resume:
\"\"\"{resume_text[:2000]}\"\"\"

Respond ONLY with JSON:
{{
  "match_score_pct": <0-100>,
  "matched_skills": ["skill1", "skill2"],
  "missing_skills": ["skill3", "skill4"],
  "learning_resources": [
    {{"skill": "skill3", "resource": "free course or doc link"}}
  ],
  "summary": "One sentence verdict"
}}
"""
    res = call_llm_json(prompt, temperature=0.3)
    if isinstance(res, dict) and "matched_skills" in res and "missing_skills" in res:
        return res
    return _fallback_skill_gap(jd_text, resume_text)


def get_interview_prep(jd_text: str, resume_text: str) -> dict:
    prompt = f"""
You are a senior hiring manager. Generate the top 5 interview questions for this role,
along with concise model answers tailored to the candidate's background.

JD:
\"\"\"{jd_text[:2500]}\"\"\"

Candidate Resume:
\"\"\"{resume_text[:2000]}\"\"\"

Respond ONLY with JSON:
{{
  "questions": [
    {{
      "q": "Question text",
      "model_answer": "Model answer referencing candidate's experience"
    }}
  ]
}}
"""
    res = call_llm_json(prompt, temperature=0.5)
    if isinstance(res, dict) and isinstance(res.get("questions"), list) and res["questions"]:
        return res
    return {
        "questions": [
            {
                "q": "Walk me through a challenging full-stack or AI/ML system you built end-to-end.",
                "model_answer": "Highlight your architecture decisions, data flow, tech stack trade-offs, and measurable outcomes from a key project on your resume.",
            },
            {
                "q": "How do you design and optimize RESTful APIs for concurrency and low latency?",
                "model_answer": "Discuss caching strategies (e.g., Redis), database indexing, asynchronous request handling, and clean modular service boundaries.",
            },
            {
                "q": "How do you validate and ensure reliability when integrating LLMs into production workflows?",
                "model_answer": "Reference structured JSON parsing with retries, hybrid retrieval/grounding, deterministic fallback rules, and evaluation tests.",
            },
        ]
    }


def estimate_salary(jd_text: str, role: str, company: str) -> dict:
    prompt = f"""
Estimate the salary/stipend range for the following role based on the JD context,
company tier, and Indian job market norms for 2026 batch interns/freshers.

Company: {company}
Role: {role}

JD excerpt:
\"\"\"{jd_text[:1500]}\"\"\"

Respond ONLY with JSON:
{{
  "currency": "INR",
  "monthly_range": "X - Y",
  "annual_range": "X LPA - Y LPA",
  "reasoning": "Brief explanation"
}}
"""
    res = call_llm_json(prompt, temperature=0.3)
    if isinstance(res, dict) and res.get("monthly_range"):
        return res
    is_intern = "intern" in (role or "").lower()
    return {
        "currency": "INR",
        "monthly_range": "₹25,000 - ₹60,000" if is_intern else "₹60,000 - ₹1,20,000",
        "annual_range": "3 LPA - 7.2 LPA" if is_intern else "8 LPA - 15 LPA",
        "reasoning": "Estimated based on standard market norms for software/AI engineering roles.",
    }
