"""
cover_letter.py
---------------
Generates a tailored, professional cover letter for a given job using local Ollama.
Returns structured data that pdf.py can render to PDF, with a deterministic
fallback when Ollama is unavailable.
"""

import config
from llm import call_llm_json


def _fallback_cover_letter(master_resume_text: str, company: str, role: str) -> dict:
    lines = [l.strip() for l in master_resume_text.splitlines() if l.strip()]
    name = config.FULL_NAME or (lines[0] if lines else "Applicant")
    contact = config.EMAIL or ""
    for line in lines[1:5]:
        if "@" in line or "linkedin" in line.lower():
            contact = line
            break

    return {
        "applicant_name": name,
        "applicant_contact": contact,
        "company": company,
        "role": role,
        "body_paragraphs": [
            f"I am writing to express my strong interest in the {role} position at {company}. With a background in Computer Science and hands-on experience across full-stack software development and applied AI/ML, I am excited about the opportunity to contribute to your engineering team.",
            "Throughout my academic and project work, I have built end-to-end production systems using Python, FastAPI, React.js, Node.js, and modern machine learning frameworks such as PyTorch and TensorFlow. My experience spans designing RESTful backend architectures, building LLM-powered document processing pipelines, and deploying real-time web applications.",
            "During my software development internship and research projects—including an IEEE-published deep learning paper—I consistently delivered clean, maintainable code in agile environments while collaborating closely across teams to solve complex technical problems.",
            f"I would welcome the opportunity to discuss how my skills and project experience align with {company}'s goals. Thank you for your time and consideration.",
        ],
    }


def generate_cover_letter(jd_text: str, master_resume_text: str,
                           company: str, role: str) -> dict:
    safe_company = company.replace('"', '\\"')
    safe_role = role.replace('"', '\\"')

    prompt = f"""
You are an expert career coach writing a professional cover letter.
Using the Job Description and the candidate's Resume below, write a compelling,
concise cover letter (3-4 paragraphs, ~250 words).

Company: {safe_company}
Role: {safe_role}

Job Description:
\"\"\"{jd_text[:3000]}\"\"\"

Candidate Resume:
\"\"\"{master_resume_text[:2000]}\"\"\"

Respond ONLY with a JSON object:
{{
  "applicant_name": "Full Name from resume",
  "applicant_contact": "Email | Phone | LinkedIn",
  "company": "{safe_company}",
  "role": "{safe_role}",
  "body_paragraphs": [
    "Opening paragraph - hook and enthusiasm",
    "Skills match paragraph - 2-3 specific skills from JD",
    "Achievement paragraph - one concrete accomplishment",
    "Closing paragraph - call to action"
  ]
}}
"""
    result = call_llm_json(prompt, temperature=0.4)
    if isinstance(result, dict) and result.get("body_paragraphs"):
        return result
    return _fallback_cover_letter(master_resume_text, company, role)
