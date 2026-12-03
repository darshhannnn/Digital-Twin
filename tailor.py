"""
tailor.py
---------
Resume tailoring powered by local Ollama, with a structured fallback parser
for master_resume.txt so PDF generation always succeeds.
"""

import re
import config
from llm import call_llm_json


def _fallback_parse_resume(jd_text: str, master_resume_text: str) -> dict:
    """
    Parse master_resume.txt directly into the expected resume dictionary
    so a clean PDF can still be generated even if Ollama fails.
    """
    lines = [line.strip() for line in master_resume_text.splitlines() if line.strip()]
    name = config.FULL_NAME or (lines[0] if lines else "Your Name")
    contact_parts = []
    for line in lines[1:6]:
        if any(k in line.lower() for k in ("email", "phone", "github", "linkedin", "@")):
            contact_parts.append(line)
    contact = " | ".join(contact_parts) if contact_parts else (config.EMAIL or "")

    # Extract skills
    skills = []
    in_skills = False
    for line in lines:
        if line.upper().startswith("TECHNICAL SKILLS") or line.upper() == "SKILLS":
            in_skills = True
            continue
        if in_skills:
            if line.isupper() and len(line) > 3:
                break
            if ":" in line:
                _, vals = line.split(":", 1)
                skills.extend([s.strip() for s in vals.split(",") if s.strip()])
            else:
                skills.extend([s.strip() for s in line.split(",") if s.strip()])

    if not skills:
        skills = ["Python", "JavaScript", "TypeScript", "React.js", "Node.js", "FastAPI", "Flask", "SQL", "PyTorch", "TensorFlow", "Docker", "Git"]

    # Extract experience
    experience = []
    if "WORK EXPERIENCE" in master_resume_text:
        exp_section = master_resume_text.split("WORK EXPERIENCE", 1)[1]
        for stop_hdr in ("PUBLICATIONS", "PROJECTS", "TECHNICAL SKILLS", "EDUCATION", "ACHIEVEMENTS"):
            if stop_hdr in exp_section:
                exp_section = exp_section.split(stop_hdr, 1)[0]
        exp_lines = [l.strip() for l in exp_section.splitlines() if l.strip()]
        if exp_lines:
            header = exp_lines[0]
            role_part, comp_part = (header.split("—", 1) + [""])[:2] if "—" in header else (header, "")
            duration = exp_lines[1] if len(exp_lines) > 1 and not exp_lines[1].startswith("-") else ""
            bullets = [l.lstrip("-• ").strip() for l in exp_lines if l.startswith("-") or l.startswith("•")]
            experience.append({
                "company": comp_part.strip() or "Software Engineering",
                "role": role_part.strip() or "Software Development Intern",
                "duration": duration,
                "bullets": bullets or ["Designed and implemented backend services and REST APIs."],
            })

    # Extract top projects
    projects = []
    if "PROJECTS" in master_resume_text:
        proj_section = master_resume_text.split("PROJECTS", 1)[1]
        for stop_hdr in ("TECHNICAL SKILLS", "ACHIEVEMENTS", "EDUCATION"):
            if stop_hdr in proj_section:
                proj_section = proj_section.split(stop_hdr, 1)[0]
        blocks = [b.strip() for b in re.split(r"\n\s*\n", proj_section) if b.strip()]
        for block in blocks[:4]:
            b_lines = [l.strip() for l in block.splitlines() if l.strip()]
            if not b_lines:
                continue
            proj_name = b_lines[0]
            bullets = [
                l.lstrip("-• ").strip()
                for l in b_lines[1:]
                if not l.lower().startswith("github.com")
            ]
            if bullets:
                projects.append({"name": proj_name, "bullets": bullets})

    # Extract education
    education = "B.Tech in Computer Science and Engineering (2022 - 2026)"
    if "EDUCATION" in master_resume_text:
        edu_section = master_resume_text.split("EDUCATION", 1)[1]
        for stop_hdr in ("WORK EXPERIENCE", "PUBLICATIONS", "PROJECTS", "TECHNICAL SKILLS"):
            if stop_hdr in edu_section:
                edu_section = edu_section.split(stop_hdr, 1)[0]
        edu_lines = [l.strip() for l in edu_section.splitlines() if l.strip()]
        if edu_lines:
            education = " | ".join(edu_lines[:2])

    summary = (
        "AI/ML Engineer and Full-Stack Developer with hands-on experience building "
        "scalable web applications, LLM-powered pipelines, and deep learning systems."
    )

    return {
        "name": name,
        "contact": contact,
        "summary": summary,
        "skills": skills[:25],
        "experience": experience,
        "projects": projects,
        "education": education,
    }


def tailor_resume(jd_text: str, master_resume_text: str) -> dict:
    prompt = f"""
You are an expert career coach. Tailor the following Master Resume to match the Job Description (JD).
Focus on keywords and impact. Rewrite experience bullets to highlight relevant skills.

JD:
\"\"\"{jd_text[:3000]}\"\"\"

Master Resume:
\"\"\"{master_resume_text[:2500]}\"\"\"

Respond ONLY with a JSON object containing the following structure:
{{
    "name": "Your Name",
    "contact": "Email, Phone, LinkedIn",
    "summary": "Tailored professional summary",
    "skills": ["Skill1", "Skill2"],
    "experience": [
        {{
            "company": "Company Name",
            "role": "Role Name",
            "duration": "Dates",
            "bullets": ["Bullet 1", "Bullet 2"]
        }}
    ],
    "projects": [
        {{
            "name": "Project Name",
            "bullets": ["Bullet 1", "Bullet 2"]
        }}
    ],
    "education": "Education details"
}}
"""
    result = call_llm_json(prompt, temperature=0.2)
    if isinstance(result, dict) and result.get("name") and (result.get("skills") or result.get("projects") or result.get("experience")):
        return result
    return _fallback_parse_resume(jd_text, master_resume_text)
