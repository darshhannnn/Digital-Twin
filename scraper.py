"""
scraper.py
----------
Extracts Job Descriptions from URLs with SQLite caching, fast HTTP/API paths
for HackerNews & static pages, Playwright rendering for dynamic SPAs, and a
DuckDuckGo HTML search fallback.
"""

import json
import re
import urllib.parse
import urllib.request
import config
import db
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}


def _fetch_hn_item_text(url: str) -> str | None:
    """Fetch Hacker News item text directly via official Firebase API."""
    m = re.search(r"item\?id=(\d+)", url)
    if not m:
        return None
    item_id = m.group(1)
    api_url = f"https://hacker-news.firebaseio.com/v0/item/{item_id}.json"
    try:
        req = urllib.request.Request(api_url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
        raw_html = data.get("text") or ""
        if not raw_html:
            return None
        soup = BeautifulSoup(raw_html, "html.parser")
        for br in soup.find_all(["br", "p"]):
            br.append("\n")
        return soup.get_text().strip()
    except Exception as e:
        print(f"  [HN API] Error fetching item {item_id}: {e}")
        return None


def _fast_http_scrape(url: str) -> str | None:
    """Attempt lightweight HTTP scrape before spinning up headless Chromium."""
    try:
        req = urllib.request.Request(url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=12) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
            tag.decompose()

        if "internshala.com" in url:
            container = soup.select_one(".internship_details") or soup.select_one("#details_container")
            if container:
                text = container.get_text(separator="\n", strip=True)
                if len(text) > 120:
                    return text

        text = soup.get_text(separator="\n", strip=True)
        if len(text) > 250 and "enable javascript" not in text.lower()[:400]:
            return text
    except Exception:
        pass
    return None


def scrape_jd(url: str, company: str, role: str, use_cache: bool = True) -> str:
    if not url:
        return search_web_for_jd(company, role)

    if use_cache:
        cached = db.get_cached_jd(url)
        if cached and not cached.startswith("Could not find JD for"):
            print(f"  [Cache HIT] Using cached JD for {url[:60]}...")
            return cached

    # Fast path 1: Hacker News comment item
    if "news.ycombinator.com/item" in url:
        hn_text = _fetch_hn_item_text(url)
        if hn_text and len(hn_text) > 40:
            if use_cache:
                db.cache_jd(url, hn_text)
            return hn_text

    # Fast path 2: Direct HTTP fetch for static pages / Internshala / Greenhouse / Lever
    if "linkedin.com" not in url and "myworkdayjobs.com" not in url:
        http_text = _fast_http_scrape(url)
        if http_text and len(http_text) > 150:
            if use_cache:
                db.cache_jd(url, http_text)
            return http_text

    body_text = None

    with sync_playwright() as p:
        browser = None
        try:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(user_agent=_HEADERS["User-Agent"])
            page = context.new_page()

            print(f"  Navigating to {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(2000)

            body_text = page.inner_text("body")

            if "linkedin.com" in url:
                if "/jobs/view/" in url:
                    jd_container = (
                        page.query_selector(".jobs-description") or
                        page.query_selector(".show-more-less-html__markup") or
                        page.query_selector("article")
                    )
                else:
                    jd_container = (
                        page.query_selector(".feed-shared-update-v2__description-wrapper") or
                        page.query_selector(".attributed-text-segment-list__content") or
                        page.query_selector(".main-content")
                    )
                if jd_container:
                    body_text = jd_container.inner_text()
                else:
                    print("  LinkedIn auth wall detected — falling back to web search.")
                    body_text = None

            elif "internshala.com" in url:
                container = (
                    page.query_selector(".internship_details") or
                    page.query_selector(".internship-details") or
                    page.query_selector("#details_container") or
                    page.query_selector("#internship_meta")
                )
                if container:
                    body_text = container.inner_text()

            if body_text and len(body_text) < 120:
                print("  Extracted text quite short — may have hit an auth wall.")

        except Exception as e:
            print(f"  Error scraping {url}: {e}")
            body_text = None
        finally:
            if browser:
                browser.close()

    if body_text and len(body_text.strip()) > 80:
        if use_cache:
            db.cache_jd(url, body_text)
        return body_text

    return search_web_for_jd(company, role)


def search_web_for_jd(company: str, role: str) -> str:
    """Fallback search via DuckDuckGo HTML when direct URL scraping fails."""
    query = urllib.parse.quote_plus(f"{company} {role} job description responsibilities skills")
    ddg_url = f"https://html.duckduckgo.com/html/?q={query}"
    print(f"  Fallback: Web search -> {company} - {role}")

    try:
        req = urllib.request.Request(ddg_url, headers=_HEADERS)
        with urllib.request.urlopen(req, timeout=10) as resp:
            html = resp.read().decode("utf-8", errors="replace")
        soup = BeautifulSoup(html, "html.parser")
        snippets = [s.get_text(" ", strip=True) for s in soup.select(".result__snippet")[:6]]
        if snippets:
            combined = f"Company: {company}\nRole: {role}\n\n" + "\n".join(snippets)
            return combined
    except Exception as e:
        print(f"  Web search fallback failed: {e}")

    return f"Company: {company}\nRole: {role}\nSoftware / Technology position at {company} for {role}."


# Keep backwards-compatible alias
search_google_for_jd = search_web_for_jd


if __name__ == "__main__":
    url = "https://www.linkedin.com/jobs/view/placeholder"
    print(scrape_jd(url, "TestCo", "Software Engineer"))
