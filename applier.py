"""
applier.py
----------
Automated application engine for Lever, Greenhouse, Ashby, Workday, and generic
job application forms using Playwright.
"""

import time
import config
from playwright.sync_api import sync_playwright


def detect_platform(page) -> str:
    url = (page.url or "").lower()
    if "myworkdayjobs.com" in url or "workday.com" in url:
        return "workday"
    if "greenhouse.io" in url:
        return "greenhouse"
    if "lever.co" in url:
        return "lever"
    if "ashbyhq.com" in url:
        return "ashby"
    return "custom"


def apply_to_job(url: str, pdf_path: str, personal_info: dict) -> tuple[bool, str]:
    if not url:
        return False, "No URL provided"

    full_name = personal_info.get("full_name") or config.FULL_NAME or ""
    email     = personal_info.get("email") or config.EMAIL or ""
    phone     = personal_info.get("phone") or config.PHONE or ""
    linkedin  = personal_info.get("linkedin") or config.LINKEDIN or ""
    github    = personal_info.get("github") or config.GITHUB or ""

    name_parts = full_name.split()
    first_name = name_parts[0] if name_parts else ""
    last_name  = " ".join(name_parts[1:]) if len(name_parts) > 1 else ""

    with sync_playwright() as p:
        browser = None
        try:
            try:
                browser = p.chromium.launch(headless=True)
            except Exception:
                browser = p.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0.0.0 Safari/537.36"
                )
            )
            page = context.new_page()
        except Exception as e:
            print(f"Error launching browser: {e}")
            return False, str(e)

        result = (False, "Form found but could not auto-submit — manual review needed")

        try:
            print(f"  Applying at {url}")
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(2000)

            platform = detect_platform(page)
            print(f"  Detected platform: {platform}")

            if platform == "lever":
                apply_btn = page.query_selector('a.postings-btn:has-text("Apply for this job")')
                if apply_btn:
                    apply_btn.click()
                    page.wait_for_timeout(2000)

                file_input = page.query_selector('input[type="file"]')
                if file_input and pdf_path:
                    file_input.set_input_files(pdf_path)
                for sel, val in [
                    ('input[name="name"]', full_name),
                    ('input[name="email"]', email),
                    ('input[name="phone"]', phone),
                    ('input[name="urls[LinkedIn]"]', linkedin),
                    ('input[name="urls[GitHub]"]', github),
                ]:
                    el = page.query_selector(sel)
                    if el and val:
                        el.fill(val)

            elif platform == "greenhouse":
                file_input = page.query_selector('input[type="file"]')
                if file_input and pdf_path:
                    file_input.set_input_files(pdf_path)
                for sel, val in [
                    ("#first_name", first_name),
                    ("#last_name", last_name),
                    ("#email", email),
                    ("#phone", phone),
                ]:
                    el = page.query_selector(sel)
                    if el and val:
                        el.fill(val)

            elif platform == "workday":
                print("  Workday detected. Manual intervention required for multi-page flow.")
                return (False, "Workday requires manual multi-step navigation.")

            else:
                # Generic / Ashby / Custom ATS form filling
                for field in page.query_selector_all('input[name*="name" i], input[placeholder*="Name" i]'):
                    if field.is_visible() and full_name:
                        field.fill(full_name)
                        break

                for field in page.query_selector_all('input[type="email"], input[name*="email" i]'):
                    if field.is_visible() and email:
                        field.fill(email)
                        break

                for field in page.query_selector_all('input[type="tel"], input[name*="phone" i]'):
                    if field.is_visible() and phone:
                        field.fill(phone)
                        break

                for field in page.query_selector_all('input[type="file"]'):
                    if pdf_path:
                        field.set_input_files(pdf_path)
                        break

            submit_selectors = [
                'button[type="submit"]',
                'input[type="submit"]',
                'button:has-text("Submit Application")',
                'button:has-text("Submit")',
                'button:has-text("Apply")',
                '[data-automation-id="submit-button"]',
            ]

            for selector in submit_selectors:
                try:
                    btn = page.query_selector(selector)
                    if btn and btn.is_visible() and btn.is_enabled():
                        print(f"  Submit button found ({selector}), clicking...")
                        btn.click()
                        time.sleep(3)
                        result = (True, f"Applied attempt on {platform}")
                        break
                except Exception:
                    continue

        except Exception as e:
            print(f"  Error applying: {e}")
            result = (False, str(e))
        finally:
            if browser:
                browser.close()

        return result


if __name__ == "__main__":
    pass
