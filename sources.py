"""
sources.py
----------
Multi-source job discovery beyond WhatsApp.
All sources return a list of job dicts in the same schema as parser.py:
  {company, role, batch, stipend, location, referral_url, jd_text, source}
"""

import json
import re
import time
import urllib.parse
import urllib.request
from bs4 import BeautifulSoup
import config


# ---------------------------------------------------------------------------
# HN "Who is hiring?" (monthly thread via Firebase API)
# ---------------------------------------------------------------------------

_HN_SEARCH_URL = "https://hn.algolia.com/api/v1/search_by_date"
_HN_ITEM_URL = "https://hacker-news.firebaseio.com/v0/item/{}.json"

_ROLE_KEYWORDS = [
    "software engineer", "sde", "backend", "frontend", "full stack",
    "fullstack", "full-stack", "devops", "ml engineer", "ai engineer",
    "machine learning", "data engineer", "data scientist",
    "platform engineer", "infrastructure", "site reliability", "sre",
    "python developer", "golang", "rust engineer", "security engineer",
]

_NON_ROLE_PARTS = frozenset({
    "full-time", "full time", "part-time", "part time", "remote", "onsite",
    "on-site", "hybrid", "contract", "intern", "internship", "us", "eu", "uk",
    "india", "global", "worldwide", "anywhere",
})


def _fetch_hn_hiring() -> list[dict]:
    """Fetch the latest 'Ask HN: Who is hiring?' thread and parse job posts."""
    jobs = []

    try:
        params = urllib.parse.urlencode({
            "query": '"Ask HN: Who is hiring?"',
            "tags": "ask_hn",
            "hitsPerPage": 1,
        })
        req = urllib.request.Request(
            f"{_HN_SEARCH_URL}?{params}",
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode())

        hits = data.get("hits", [])
        if not hits:
            print("  No 'Who is hiring?' thread found.")
            return jobs

        thread_id = hits[0]["objectID"]
        thread_title = hits[0].get("title", "")
        print(f"  Thread: {thread_title}")

        req2 = urllib.request.Request(
            _HN_ITEM_URL.format(thread_id),
            headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req2, timeout=15) as resp:
            thread = json.loads(resp.read().decode())

        post_ids = thread.get("kids", [])
        print(f"  Total posts: {len(post_ids)}")

        # Fetch posts in batches of 20 (up to 60 posts for fast turnaround)
        for i in range(0, min(len(post_ids), 60), 20):
            batch = post_ids[i:i + 20]
            for pid in batch:
                try:
                    req3 = urllib.request.Request(
                        _HN_ITEM_URL.format(pid),
                        headers={"User-Agent": "Mozilla/5.0"}
                    )
                    with urllib.request.urlopen(req3, timeout=10) as resp:
                        comment = json.loads(resp.read().decode())

                    raw_html = comment.get("text", "")
                    if not raw_html:
                        continue
                    soup = BeautifulSoup(raw_html, "html.parser")
                    for br in soup.find_all(["br", "p"]):
                        br.append("\n")
                    text = soup.get_text()
                    links = [a.get("href", "") for a in soup.find_all("a", href=True)]
                    parsed = _parse_hn_post(text, comment.get("by", ""), pid, links)
                    if parsed:
                        jobs.append(parsed)
                except Exception:
                    continue
            time.sleep(0.3)

    except Exception as e:
        print(f"  HN Who's Hiring fetch failed: {e}")

    return jobs


def _extract_apply_link(links: list[str], text: str) -> str | None:
    """Prefer direct ATS / careers URLs embedded in the post over the HN comment link."""
    all_urls = list(links) + re.findall(r"https?://[^\s<>\"'\)]+", text)
    ats_keywords = (
        "greenhouse.io", "lever.co", "ashbyhq.com", "workable.com",
        "myworkdayjobs.com", "workday.com", "breezy.hr", "recruitee.com",
        "smartrecruiters.com", "jobvite.com", "wellfound.com", "ycombinator.com/companies",
        "/careers", "/jobs", "apply",
    )
    for u in all_urls:
        u_clean = u.rstrip(".,;)")
        if any(k in u_clean.lower() for k in ats_keywords):
            return u_clean
    return None


def _parse_hn_post(text: str, author: str, post_id: int = 0, links: list[str] | None = None) -> dict | None:
    """
    Parse a single HN job post. Format is typically:
      Company | Role | Location | Remote/Onsite | Full-time
    """
    text = text.strip()
    if not text:
        return None

    lines = [l.strip() for l in text.split("\n") if l.strip()]
    if not lines:
        return None
    header = lines[0]

    parts = [p.strip() for p in header.split("|") if p.strip()]
    if len(parts) < 2:
        return None

    company = re.sub(r"\s*\(https?://[^\)]+\)", "", parts[0]).strip()
    if len(company) > 60:
        company = company[:60].strip()

    # Find which pipe segment is the actual role vs location/type
    role = ""
    location = ""
    for part in parts[1:]:
        p_low = part.lower()
        if not role and (any(kw in p_low for kw in _ROLE_KEYWORDS) or ("engineer" in p_low or "developer" in p_low or "scientist" in p_low)):
            role = part
        elif not role and p_low not in _NON_ROLE_PARTS and not re.match(r"^(remote|onsite|hybrid)\b", p_low):
            role = part
        elif not location:
            location = part

    if not role:
        role = parts[1]

    header_lower = header.lower()
    body_lower = text[:600].lower()
    if not any(kw in header_lower or kw in body_lower for kw in _ROLE_KEYWORDS):
        return None

    hn_url = f"https://news.ycombinator.com/item?id={post_id}" if post_id else ""
    apply_url = _extract_apply_link(links or [], text) or hn_url

    return {
        "company":      company,
        "role":         role[:80],
        "batch":        config.TARGET_BATCH,
        "stipend":      None,
        "location":     location[:80] if location else None,
        "referral_url": apply_url,
        "jd_text":      text,
        "source":       "hn_hiring",
    }


# ---------------------------------------------------------------------------
# Internshala  (scrape search results)
# ---------------------------------------------------------------------------

def _fetch_internshala(role_keyword: str) -> list[dict]:
    jobs = []
    keyword = role_keyword.lower().strip().replace(" ", "-")
    if not keyword.endswith("-internship"):
        url = f"https://internshala.com/internships/{keyword}-internship/"
    else:
        url = f"https://internshala.com/internships/{keyword}/"
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                          "AppleWebKit/537.36 (KHTML, like Gecko) "
                          "Chrome/124.0.0.0 Safari/537.36"
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="replace")

        soup = BeautifulSoup(html, "html.parser")
        cards = soup.select(".individual_internship")[:15]
        for card in cards:
            title_el   = card.select_one("a.job-title-href") or card.select_one(".job-internship-name a") or card.select_one("h3 a")
            company_el = card.select_one(".company_name") or card.select_one(".company-name")
            loc_el     = card.select_one(".locations") or card.select_one("#location_names")
            stipend_el = card.select_one(".stipend")
            if not title_el:
                continue
            role    = title_el.get_text(strip=True)
            company = company_el.get_text(strip=True) if company_el else "Unknown"
            loc     = loc_el.get_text(strip=True) if loc_el else None
            stipend = stipend_el.get_text(strip=True) if stipend_el else None
            href    = card.get("data-href", "") or title_el.get("href", "")
            full_url = f"https://internshala.com{href}" if href.startswith("/") else href
            jobs.append({
                "company":      company,
                "role":         role,
                "batch":        config.TARGET_BATCH,
                "stipend":      stipend,
                "location":     loc,
                "referral_url": full_url,
                "source":       "internshala",
            })
    except Exception as e:
        print(f"  Internshala fetch failed for '{role_keyword}': {e}")
    return jobs


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def discover_jobs() -> list[dict]:
    all_jobs: list[dict] = []

    print("[Sources] Fetching HN Who's Hiring...")
    hn_jobs = _fetch_hn_hiring()
    print(f"  -> {len(hn_jobs)} matching jobs")
    all_jobs.extend(hn_jobs)

    print("[Sources] Fetching Internshala...")
    for query in config.LINKEDIN_SEARCH_QUERIES:
        role_keyword = query.replace(config.TARGET_BATCH, "").strip()
        results = _fetch_internshala(role_keyword)
        print(f"  -> {len(results)} listings for '{role_keyword}'")
        all_jobs.extend(results)
        time.sleep(1)

    seen_urls: set[str] = set()
    deduped: list[dict] = []
    for job in all_jobs:
        url = (job.get("referral_url") or "").strip()
        if url and url not in seen_urls:
            seen_urls.add(url)
            deduped.append(job)

    print(f"[Sources] Total unique jobs discovered: {len(deduped)}")
    return deduped
