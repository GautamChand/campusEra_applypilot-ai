"""
Hill Talks — Shared DOM & Playwright Form-Filling Helpers
Universal form discovery, semantic field matching, React-safe input filling,
dropdown/radio/checkbox/file-chooser automation, iframe detection, and
honest validation/confirmation checking across all ATS engines.
"""

import asyncio
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("ats.dom_helpers")

# Buttons that navigate forward in multi-step forms
NEXT_BUTTON_SELECTORS = [
    'button[data-automation-id="bottomNavigation_next"]',
    'button:has-text("Save and Continue")',
    'button:has-text("Save & Continue")',
    'button:has-text("Review")',
    'button:has-text("Next")',
    'button:has-text("Continue")',
    'button:has-text("Proceed")',
    'div[role="button"]:has-text("Next")',
]

# Buttons that submit a completed application
SUBMIT_BUTTON_SELECTORS = [
    '#submit_app',
    'button[data-automation-id="submit"]',
    'button:has-text("Submit application")',
    'button:has-text("Submit Application")',
    'button:has-text("Submit my application")',
    'button:has-text("Send Application")',
    'button:has-text("Complete Application")',
    'div[role="button"]:has-text("Submit")',
    'button[type="submit"]:has-text("Submit")',
    'input[type="submit"][value*="Submit" i]',
    'input[type="submit"][value*="Apply" i]',
    'button:has-text("Submit")',
]

# CTA buttons on job description / overview pages that open an application form
APPLY_ENTRY_SELECTORS = [
    '[data-automation-id="jobPostingApplyButton"]',
    'a:has-text("Apply for this job")',
    'button:has-text("Apply for this job")',
    'a:has-text("Apply for this Job")',
    'button:has-text("Apply for this Job")',
    'a:has-text("Apply now")',
    'button:has-text("Apply now")',
    'a:has-text("Apply Now")',
    'button:has-text("Apply Now")',
    'button:has-text("Easy Apply")',
    'button:has-text("Quick Apply")',
    'button:has-text("Register Now")',
    'a:has-text("Register Now")',
    '#un-register-btn',
    'div.register_btn:has-text("Register")',
    'button:has-text("Register")',
    'a:has-text("Register")',
    '[role="button"]:has-text("Register")',
    '[role="button"]:has-text("Apply")',
    'button:has-text("Start Application")',
    'a:has-text("Start Application")',
    'a.apply-button',
    'button.apply-button',
    'a:text-is("Apply")',
    'button:text-is("Apply")',
]

SEARCH_INPUT_RE = re.compile(
    r"search|filter|keyword|find[\s_-]?job|subscribe|newsletter|coupon|promo|otp|captcha|password",
    re.IGNORECASE,
)

# Ordered from most specific to least specific so "mother's name" or "company name" won't hijack "first_name"/"full_name"
FIELD_MATCH_RULES: List[Tuple[str, re.Pattern]] = [
    ("email", re.compile(r"\be[\s_-]?mail\b|email[\s_-]?address|work[\s_-]?email", re.IGNORECASE)),
    ("phone", re.compile(r"\bphone\b|\bmobile\b|contact[\s_-]?number|\btel(?:ephone)?\b|cell[\s_-]?number|whatsapp", re.IGNORECASE)),
    ("first_name", re.compile(r"first[\s_-]?name|given[\s_-]?name|\bfname\b|forename", re.IGNORECASE)),
    ("last_name", re.compile(r"last[\s_-]?name|\bsurname\b|family[\s_-]?name|\blname\b", re.IGNORECASE)),
    ("linkedin", re.compile(r"linkedin|linked[\s_-]?in", re.IGNORECASE)),
    ("github", re.compile(r"\bgithub\b|git[\s_-]?hub", re.IGNORECASE)),
    ("website", re.compile(r"portfolio|personal[\s_-]?(?:url|site|website)|\bwebsite\b|blog[\s_-]?url|other[\s_-]?url", re.IGNORECASE)),
    ("postal_code", re.compile(r"postal[\s_-]?code|\bzip\b|zip[\s_-]?code|\bpin[\s_-]?code\b", re.IGNORECASE)),
    ("address", re.compile(r"street[\s_-]?address|address[\s_-]?line|current[\s_-]?address|\baddress\b", re.IGNORECASE)),
    ("city", re.compile(r"\bcity\b|current[\s_-]?city|town", re.IGNORECASE)),
    ("state", re.compile(r"\bstate\b|province|region", re.IGNORECASE)),
    ("country", re.compile(r"\bcountry\b|nation|country[\s_/-]*region", re.IGNORECASE)),
    ("location", re.compile(r"current[\s_-]?location|preferred[\s_-]?location|\blocation\b|where[\s_-]?are[\s_-]?you[\s_-]?based", re.IGNORECASE)),
    ("cgpa", re.compile(r"\bcgpa\b|\bgpa\b|percentage|grades?", re.IGNORECASE)),
    ("graduation_year", re.compile(r"graduat(?:ion|ing)[\s_-]?year|pass[\s_-]?out|passing[\s_-]?year|batch|year[\s_-]?of[\s_-]?(?:study|passing|completion)", re.IGNORECASE)),
    ("degree", re.compile(r"\bdegree\b|qualification|program|course[\s_-]?name", re.IGNORECASE)),
    ("major", re.compile(r"\bmajor\b|branch|specialization|field[\s_-]?of[\s_-]?study|discipline|department|stream", re.IGNORECASE)),
    ("university", re.compile(r"university|college|institute|school[\s_-]?name|institution", re.IGNORECASE)),
    ("education", re.compile(r"\beducation\b|academic", re.IGNORECASE)),
    ("current_company", re.compile(r"current[\s_-]?company|current[\s_-]?employer|most[\s_-]?recent[\s_-]?company|organization[\s_-]?name", re.IGNORECASE)),
    ("current_title", re.compile(r"current[\s_-]?title|current[\s_-]?role|current[\s_-]?designation|headline", re.IGNORECASE)),
    ("experience_years", re.compile(r"years?[\s_-]?(?:of[\s_-]?)?(?:work[\s_-]?)?exp|total[\s_-]?exp|experience[\s_-]?in[\s_-]?years", re.IGNORECASE)),
    ("skills", re.compile(r"\bskills\b|key[\s_-]?skills|technical[\s_-]?skills|technologies", re.IGNORECASE)),
    ("salary_expectation", re.compile(r"salary|compensation|expected[\s_-]?(?:ctc|pay|salary)|current[\s_-]?ctc|\bctc\b", re.IGNORECASE)),
    ("notice_period", re.compile(r"notice[\s_-]?period|joining[\s_-]?time", re.IGNORECASE)),
    ("start_date", re.compile(r"start[\s_-]?date|available[\s_-]?(?:to[\s_-]?start|from)|earliest[\s_-]?date|when[\s_-]?can[\s_-]?you[\s_-]?(?:start|join)", re.IGNORECASE)),
    ("cover_letter", re.compile(r"cover[\s_-]?letter|motivation|why[\s_-]?(?:do[\s_-]?you|are[\s_-]?you|should[\s_-]?we|this[\s_-]?role|company)|tell[\s_-]?us[\s_-]?about[\s_-]?yourself|additional[\s_-]?information|summary", re.IGNORECASE)),
    ("full_name", re.compile(r"^(?:full[\s_-]?name|your[\s_-]?name|applicant[\s_-]?name|candidate[\s_-]?name|\bname\b)$|full[\s_-]?name|legal[\s_-]?name|candidate[\s_-]?name", re.IGNORECASE)),
]


async def wait_for_app_settle(page, timeout_ms: int = 4000):
    """Wait briefly for DOM + JS hydration without hanging on long-polling sockets."""
    try:
        await page.wait_for_load_state("domcontentloaded", timeout=timeout_ms)
    except Exception:
        pass
    try:
        await page.wait_for_load_state("networkidle", timeout=min(1500, timeout_ms))
    except Exception:
        pass
    await asyncio.sleep(0.3)


def _enrich_user_data(user_data: dict, cover_letter: str = "") -> Dict[str, Any]:
    """Derive clean complete values from raw user_data without hardcoding another user's info."""
    d = dict(user_data or {})
    first = (d.get("first_name") or "").strip()
    last = (d.get("last_name") or "").strip()
    full_name = (d.get("full_name") or f"{first} {last}").strip()
    if not first and full_name:
        parts = full_name.split(" ", 1)
        first = parts[0]
        last = parts[1] if len(parts) > 1 else ""

    location = (d.get("location") or "").strip()
    city = (d.get("city") or (location.split(",")[0].strip() if location else "")).strip()
    state = (d.get("state") or (location.split(",")[1].strip() if "," in location else "")).strip()
    country = (d.get("country") or "India").strip()

    skills_val = d.get("skills") or []
    if isinstance(skills_val, list):
        skills_str = ", ".join(str(s) for s in skills_val[:12] if s)
    else:
        skills_str = str(skills_val or "")

    cl = (cover_letter or d.get("cover_letter") or "").strip()
    if not cl:
        role = d.get("job_title") or "this role"
        comp = d.get("company") or "your team"
        cl = (
            f"I am excited to apply for {role} at {comp}. "
            + (f"My core skills include {skills_str}. " if skills_str else "")
            + "I would welcome the opportunity to contribute to your engineering and product goals."
        )

    enriched = {
        **d,
        "first_name": first,
        "last_name": last or first,  # Fallback when portal requires a non-empty surname
        "full_name": full_name,
        "email": (d.get("email") or "").strip(),
        "phone": (d.get("phone") or "").strip(),
        "linkedin": (d.get("linkedin") or "").strip(),
        "github": (d.get("github") or "").strip(),
        "website": (d.get("website") or d.get("portfolio") or d.get("linkedin") or d.get("github") or "").strip(),
        "address": (d.get("address") or location or city).strip(),
        "city": city,
        "state": state,
        "postal_code": (d.get("postal_code") or "").strip(),
        "country": country,
        "location": location or ", ".join(p for p in [city, state, country] if p),
        "university": (d.get("university") or d.get("college") or "").strip(),
        "degree": (d.get("degree") or d.get("education") or "B.Tech").strip(),
        "major": (d.get("major") or d.get("department") or "Computer Science").strip(),
        "education": (d.get("education") or d.get("degree") or "B.Tech").strip(),
        "graduation_year": str(d.get("graduation_year") or "").strip(),
        "cgpa": str(d.get("cgpa") or "").strip(),
        "current_company": (d.get("current_company") or "").strip(),
        "current_title": (d.get("current_title") or "").strip(),
        "experience_years": str(d.get("experience_years") or "0").strip(),
        "skills": skills_str,
        "salary_expectation": (d.get("salary_expectation") or "Negotiable").strip(),
        "notice_period": (d.get("notice_period") or "Immediate").strip(),
        "start_date": (d.get("start_date") or "Immediately").strip(),
        "work_authorization": (d.get("work_authorization") or "Yes").strip(),
        "require_sponsorship": (d.get("require_sponsorship") or "No").strip(),
        "willing_to_relocate": (d.get("willing_to_relocate") or "Yes").strip(),
        "gender": (d.get("gender") or "Prefer not to say").strip(),
        "cover_letter": cl,
    }
    return enriched


async def count_application_controls(scope) -> Dict[str, int]:
    """Count real form controls inside a Page or Frame (excluding search/login bars)."""
    try:
        return await asyncio.wait_for(
            scope.evaluate("""() => {
            const vis = (el) => {
                if (!el) return false;
                const s = window.getComputedStyle(el);
                if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0) return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };
            const isSearch = (el) => {
                const t = (el.type || '').toLowerCase();
                const hint = ((el.name || '') + ' ' + (el.id || '') + ' ' + (el.placeholder || '') + ' ' + (el.getAttribute('aria-label') || '')).toLowerCase();
                if (t === 'search' || el.closest('[role="search"]')) return true;
                return /search|filter|keyword|subscribe|newsletter/.test(hint);
            };
            let inputs = 0, textareas = 0, selects = 0, radios = 0, files = 0, passwords = 0;
            document.querySelectorAll('input').forEach(el => {
                const t = (el.type || 'text').toLowerCase();
                if (t === 'hidden') return;
                if (t === 'file') { files++; return; }
                if (t === 'password') { if (vis(el)) passwords++; return; }
                if (!vis(el) || isSearch(el)) return;
                if (t === 'radio') radios++;
                else if (t !== 'submit' && t !== 'button' && t !== 'reset') inputs++;
            });
            document.querySelectorAll('textarea').forEach(el => { if (vis(el)) textareas++; });
            document.querySelectorAll('select').forEach(el => { if (vis(el)) selects++; });
            document.querySelectorAll('[role="radiogroup"]').forEach(el => { if (vis(el)) radios++; });
            document.querySelectorAll('[role="listitem"] [role="radio"]').forEach(el => { if (vis(el)) radios++; });
            return { inputs, textareas, selects, radios, files, passwords };
        }"""),
            timeout=4.0,
        )
    except Exception:
        return {"inputs": 0, "textareas": 0, "selects": 0, "radios": 0, "files": 0, "passwords": 0}


async def find_best_form_frame(page) -> Tuple[Any, bool]:
    """Inspect main frame + embedded iframes and return whichever holds the application form."""
    best_scope = page
    is_iframe = False
    best_score = -1

    try:
        main_counts = await count_application_controls(page)
        main_score = (
            main_counts["inputs"] * 2
            + main_counts["textareas"] * 2
            + main_counts["selects"] * 2
            + main_counts["radios"] * 2
            + main_counts["files"] * 5
        )
        best_score = main_score

        for frame in page.frames:
            if frame == page.main_frame:
                continue
            f_url = (frame.url or "").lower()
            if any(skip in f_url for skip in ["recaptcha", "hcaptcha", "turnstile", "doubleclick", "googletagmanager", "about:blank"]):
                continue
            counts = await count_application_controls(frame)
            score = (
                counts["inputs"] * 2
                + counts["textareas"] * 2
                + counts["selects"] * 2
                + counts["radios"] * 2
                + counts["files"] * 5
            )
            if score > best_score and score >= 4:
                best_score = score
                best_scope = frame
                is_iframe = True
    except Exception as e:
        logger.debug(f"Frame scan note: {e}")

    return best_scope, is_iframe


async def detect_closed_posting(page) -> Tuple[bool, str]:
    """Detect whether a job/competition posting has already closed or expired."""
    try:
        body_lower = (await page.inner_text("body", timeout=3500) or "").lower()
        closed_phrases = [
            "registration closed",
            "registrations closed",
            "applications are closed",
            "application closed",
            "no longer accepting applications",
            "this job is no longer available",
            "job has expired",
            "position has been filled",
            "opportunity has ended",
            "competition has ended",
        ]
        for phrase in closed_phrases:
            if phrase in body_lower:
                return True, f"Portal indicates posting is closed ('{phrase}')"
    except Exception:
        pass
    return False, ""


async def detect_login_wall(page, url: str = "") -> Tuple[bool, str]:
    """Detect if page is gated by a login wall or authwall without an open application form."""
    try:
        cur_url = (page.url or url or "").lower()
        if any(p in cur_url for p in [
            "linkedin.com/authwall", "linkedin.com/uas/login", "linkedin.com/checkpoint",
            "accounts.google.com/signin", "login.microsoftonline.com",
            "idprism-auth.", "idp.federate.", "passportv2", "/idprism/", "passport.amazon.jobs",
        ]):
            return True, "Portal redirected to a sign-in wall. Save a one-time session in Portal Sessions first."

        counts = await count_application_controls(page)
        total_app_fields = counts["inputs"] + counts["textareas"] + counts["selects"] + counts["files"] * 2
        if total_app_fields >= 4 or counts["files"] >= 1:
            return False, ""

        body_lower = (await page.inner_text("body", timeout=3500) or "").lower()
        if "linkedin.com" in cur_url and any(p in body_lower for p in ["sign in", "join now", "join linkedin", "authwall"]):
            return True, "LinkedIn requires a saved one-time session cookie in Portal Sessions (or open a direct company Greenhouse/Lever/Workday link)."

        has_password = counts["passwords"] > 0
        login_phrases = [
            "sign in to apply",
            "log in to apply",
            "login to apply",
            "sign in to continue",
            "log in to continue",
            "sign in using google",
            "create an account to apply",
            "sign in with linkedin",
        ]
        matched = next((p for p in login_phrases if p in body_lower), None)
        if has_password and total_app_fields <= 2:
            return True, "Portal shows a sign-in form (password required). Save a one-time session in Portal Sessions."
        if matched and total_app_fields <= 2:
            return True, f"Portal requires login ({matched}). Save a one-time session in Portal Sessions."
    except Exception:
        pass
    return False, ""


async def resolve_search_or_detail_page(page, context, user_data: dict) -> Tuple[Any, bool, List[str]]:
    """
    If landed on a search results page or job description page rather than the form:
    1) On search results, open the best matching job listing card.
    2) On a job description page, click Apply / Register (following popups/new tabs).
    Returns (active_page, transitioned, notes).
    """
    active_page = page
    transitioned = False
    notes: List[str] = []

    scope, _ = await find_best_form_frame(active_page)
    counts = await count_application_controls(scope)
    if (counts["inputs"] + counts["textareas"] + counts["files"] * 2) >= 3:
        return active_page, False, notes

    # Step A: If URL looks like a search results page, click best matching card
    url_lower = (active_page.url or "").lower()
    is_search_page = any(k in url_lower for k in ["searchterm=", "searchjobs", "/search?", "keywords=", "?q=", "base_query="])
    if is_search_page:
        job_title = (user_data.get("job_title") or "").lower()
        company = (user_data.get("company") or "").lower()
        keywords = [w for w in re.split(r"\W+", f"{job_title} {company}") if len(w) > 2 and w not in {"the", "for", "and", "with", "new", "job"}]
        try:
            best_href = await active_page.evaluate("""(keywords) => {
                const links = Array.from(document.querySelectorAll('a[href]'));
                let best = null;
                let bestScore = 0;
                for (const a of links) {
                    const href = a.href || '';
                    const text = (a.innerText || a.getAttribute('aria-label') || '').toLowerCase();
                    if (!href || href.startsWith('javascript:') || href.includes('/login') || href.includes('/signup')) continue;
                    const rect = a.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) continue;
                    let score = 0;
                    for (const kw of keywords) {
                        if (text.includes(kw)) score += 3;
                        if (href.toLowerCase().includes(kw)) score += 2;
                    }
                    if (/job|career|competition|opportunity|intern|role|opening|o\\/|p\\//.test(href.toLowerCase())) score += 2;
                    if (text.length > 10 && text.length < 180 && score > bestScore) {
                        bestScore = score;
                        best = href;
                    }
                }
                return bestScore >= 4 ? best : null;
            }""", keywords)
            if best_href:
                notes.append(f"Selected job listing from search results: {best_href[:80]}")
                await active_page.goto(best_href, wait_until="domcontentloaded", timeout=20000)
                await wait_for_app_settle(active_page)
                transitioned = True
        except Exception as e:
            notes.append(f"Search result selection skipped: {e}")

    # Re-check whether form already exists now
    scope, _ = await find_best_form_frame(active_page)
    counts = await count_application_controls(scope)
    if (counts["inputs"] + counts["textareas"] + counts["files"] * 2) >= 3:
        return active_page, transitioned, notes

    # Step B: Look for Apply / Register CTA button (handle same-tab OR new-tab popup)
    for sel in APPLY_ENTRY_SELECTORS:
        try:
            loc = active_page.locator(sel)
            cnt = await loc.count()
            for i in range(min(cnt, 4)):
                btn = loc.nth(i)
                if not await btn.is_visible():
                    continue
                txt = (await btn.inner_text() or "").strip().lower()
                if len(txt) > 50 or any(bad in txt for bad in ["sign in", "log in", "cancel", "filter", "alert", "save job"]):
                    continue
                notes.append(f"Clicked entry CTA: '{txt[:30]}'")
                pages_before = len(context.pages) if context else 1
                await btn.scroll_into_view_if_needed()
                await btn.click()
                await asyncio.sleep(2.5)
                await wait_for_app_settle(active_page)
                # Wait briefly if SPA portal (e.g. Unstop /register) is still showing a transition loader
                for _ in range(4):
                    c_now = await count_application_controls(active_page)
                    if (c_now["inputs"] + c_now["selects"] + c_now["textareas"] + c_now["files"]) >= 2:
                        break
                    try:
                        btxt = (await active_page.inner_text("body", timeout=3500) or "").lower()
                        if "please wait" not in btxt and "/register" not in (active_page.url or "").lower():
                            break
                    except Exception:
                        pass
                    await asyncio.sleep(1.5)

                # Switch to newly opened tab if button launched one
                if context and len(context.pages) > pages_before:
                    new_page = context.pages[-1]
                    await wait_for_app_settle(new_page)
                    active_page = new_page
                    notes.append(f"Switched to opened application tab: {active_page.url[:80]}")

                return active_page, True, notes
        except Exception:
            continue

    return active_page, transitioned, notes


async def extract_all_form_controls(scope) -> List[Dict[str, Any]]:
    """Extract metadata and bounding selectors for visible inputs, textareas, selects, and file fields."""
    try:
        return await scope.evaluate("""() => {
            const vis = (el) => {
                if (!el) return false;
                const s = window.getComputedStyle(el);
                if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0) return false;
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0;
            };

            const getLabelText = (el) => {
                const parts = [];
                for (const attr of ['placeholder', 'name', 'id', 'aria-label', 'title', 'data-automation-id', 'autocomplete']) {
                    const v = el.getAttribute(attr);
                    if (v) parts.push(v);
                }
                if (el.id) {
                    try {
                        const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
                        if (lbl && lbl.innerText) parts.push(lbl.innerText);
                    } catch (_) {}
                }
                const ariaLblBy = el.getAttribute('aria-labelledby');
                if (ariaLblBy) {
                    ariaLblBy.split(/\\s+/).forEach(id => {
                        const target = document.getElementById(id);
                        if (target && target.innerText) parts.push(target.innerText);
                    });
                }
                const parentLbl = el.closest('label');
                if (parentLbl && parentLbl.innerText) parts.push(parentLbl.innerText);

                // Look at nearest field/question wrapper for heading/label text
                const wrapper = el.closest('[role="listitem"], .field, .form-group, .application-question, [class*="field" i], [class*="question" i], tr, li, div');
                if (wrapper && wrapper.innerText && wrapper.innerText.length < 300) {
                    // Prefer explicit heading/label children inside wrapper
                    const subLabels = wrapper.querySelectorAll('label, legend, [role="heading"], h3, h4, .label, [class*="label" i]');
                    if (subLabels.length > 0) {
                        subLabels.forEach(sl => { if (sl.innerText) parts.push(sl.innerText); });
                    } else {
                        parts.push(wrapper.innerText.split('\\n')[0]);
                    }
                }
                return parts.join(' ').replace(/\\s+/g, ' ').trim();
            };

            const controls = [];
            let idx = 0;
            const elems = document.querySelectorAll('input, textarea, select');
            for (const el of elems) {
                const tag = el.tagName.toLowerCase();
                const type = (el.type || (tag === 'select' ? 'select' : tag)).toLowerCase();
                if (['hidden', 'submit', 'button', 'reset', 'image', 'radio', 'checkbox'].includes(type)) continue;
                if (el.disabled || el.readOnly) continue;

                // Keep file inputs even if visually hidden behind a styled Upload button
                const isVisible = vis(el);
                if (type !== 'file' && !isVisible) continue;

                // Stamp temporary index attribute so Playwright can target exact node without ambiguity
                const marker = `ht_ctrl_${idx++}`;
                el.setAttribute('data-ht-ctrl', marker);

                const required = el.required || el.getAttribute('aria-required') === 'true' || getLabelText(el).includes('*');
                let options = [];
                if (tag === 'select') {
                    options = Array.from(el.options || []).map(o => ({
                        value: o.value || '',
                        text: (o.text || '').trim(),
                    }));
                }

                controls.push({
                    marker,
                    tag,
                    type,
                    visible: isVisible,
                    labelContext: getLabelText(el),
                    required,
                    currentValue: tag === 'select' ? (el.value || '') : (el.value || ''),
                    options,
                    inSearch: !!(type === 'search' || el.closest('[role="search"], nav, header, footer')),
                });
            }
            return controls;
        }""")
    except Exception as e:
        logger.warning(f"extract_all_form_controls failed: {e}")
        return []


def match_semantic_field(control: Dict[str, Any], user_data: Dict[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    """Map an extracted control to (field_key, value_to_fill)."""
    ctx = (control.get("labelContext") or "").strip()
    if not ctx or control.get("inSearch") or SEARCH_INPUT_RE.search(ctx):
        return None, None

    ctype = (control.get("type") or "").lower()
    if ctype == "email":
        return "email", user_data.get("email") or None
    if ctype == "tel":
        return "phone", user_data.get("phone") or None

    for key, pattern in FIELD_MATCH_RULES:
        if pattern.search(ctx):
            val = user_data.get(key)
            if val is not None and str(val).strip():
                if ctype == "date" and key in ("start_date", "graduation_year"):
                    # Normalize non-ISO strings for <input type="date">
                    from datetime import date, timedelta
                    if key == "start_date":
                        return key, (date.today() + timedelta(days=7)).isoformat()
                    if key == "graduation_year" and re.fullmatch(r"\d{4}", str(val).strip()):
                        return key, f"{str(val).strip()}-06-01"
                return key, str(val).strip()

    # For open-ended required textareas without an exact keyword match, provide cover letter summary
    if control.get("tag") == "textarea" and control.get("required") and user_data.get("cover_letter"):
        return "cover_letter", str(user_data["cover_letter"])

    return None, None


def _pick_best_select_option(options: List[Dict[str, str]], target_val: str, label_ctx: str) -> Optional[str]:
    """Pick the best matching option value from a <select> list."""
    valid = [
        o for o in options
        if (o.get("value") or "").strip()
        and not re.match(r"^(select|choose|--|please select|none)", (o.get("text") or "").strip(), re.I)
    ]
    if not valid:
        return None

    target_lower = (target_val or "").strip().lower()
    if target_lower:
        for o in valid:
            if o["text"].lower() == target_lower or o["value"].lower() == target_lower:
                return o["value"]
        for o in valid:
            if target_lower in o["text"].lower() or o["text"].lower() in target_lower:
                return o["value"]

    # Smart question-based matching when <select> is Yes/No or Gender or Source
    ctx_l = (label_ctx or "").lower()
    if any(k in ctx_l for k in ["sponsor", "visa", "convict", "worked before", "previous"]):
        for o in valid:
            if o["text"].lower().startswith("no"):
                return o["value"]
    if any(k in ctx_l for k in ["authorized", "eligible", "relocate", "willing", "legally"]):
        for o in valid:
            if o["text"].lower().startswith("yes"):
                return o["value"]
    if any(k in ctx_l for k in ["gender", "veteran", "disability", "race", "ethnicity"]):
        for o in valid:
            if any(p in o["text"].lower() for p in ["prefer not", "decline", "don't wish", "not to say"]):
                return o["value"]

    # Fallback: first non-placeholder valid option
    return valid[0]["value"]


async def _fill_custom_dropdowns(scope, user_data: Dict[str, Any], filled_fields: List[str]) -> int:
    """Handle non-native ARIA / React-Select dropdowns inside forms."""
    added = 0
    try:
        triggers = await scope.locator(
            'form [role="combobox"]:visible, '
            'form [aria-haspopup="listbox"]:visible, '
            '[role="listitem"] [role="listbox"]:visible, '
            '[class*="select__control"]:visible'
        ).all()
    except Exception:
        return 0

    for trig in triggers[:12]:
        try:
            txt = ((await trig.inner_text()) or "").strip()
            low = txt.lower()
            # Skip already chosen dropdowns unless showing a placeholder
            if txt and not any(p in low for p in ["select", "choose", "option", "--"]):
                continue

            q_ctx = await trig.evaluate("""(el) => {
                const w = el.closest('[role="listitem"], .field, .form-group, [class*="question" i], [class*="field" i], div');
                return w ? (w.innerText || '').slice(0, 200) : '';
            }""")
            await trig.scroll_into_view_if_needed()
            await trig.click()
            await asyncio.sleep(0.5)

            # Determine preferred option text
            q_low = (q_ctx or "").lower()
            desired = None
            if "country" in q_low:
                desired = user_data.get("country", "India")
            elif "city" in q_low or "location" in q_low:
                desired = user_data.get("city") or user_data.get("location")
            elif "degree" in q_low:
                desired = user_data.get("degree")
            elif any(k in q_low for k in ["sponsor", "visa", "convict"]):
                desired = "No"
            elif any(k in q_low for k in ["authorized", "relocate", "eligible"]):
                desired = "Yes"
            elif any(k in q_low for k in ["gender", "veteran", "disability", "race"]):
                desired = "Prefer not to say"

            opts = scope.locator('[role="listbox"] [role="option"]:visible, [role="option"]:visible, [class*="select__option"]:visible')
            cnt = await opts.count()
            chosen = False
            if cnt > 0:
                if desired:
                    for i in range(min(cnt, 25)):
                        o = opts.nth(i)
                        ot = ((await o.inner_text()) or "").strip()
                        if desired.lower() in ot.lower():
                            await o.click()
                            chosen = True
                            break
                if not chosen:
                    for i in range(min(cnt, 5)):
                        o = opts.nth(i)
                        ot = ((await o.inner_text()) or "").strip().lower()
                        if ot and ot not in {"choose", "select", "-- select --"}:
                            await o.click()
                            chosen = True
                            break
            if chosen:
                added += 1
                filled_fields.append(f"dropdown:{(q_ctx or 'option')[:35].strip()}")
                await asyncio.sleep(0.3)
        except Exception:
            continue
    return added


async def _fill_radios_and_checkboxes(scope, user_data: Dict[str, Any], filled_fields: List[str]) -> int:
    """Answer radio groups (native + ARIA/Google Forms) and consent checkboxes."""
    added = 0
    try:
        groups = await scope.locator(
            'fieldset:visible, [role="radiogroup"]:visible, [role="listitem"]:has([role="radio"]), '
            'div:has(> label > input[type="radio"])'
        ).all()
    except Exception:
        groups = []

    for g in groups[:20]:
        try:
            already = await g.locator('input[type="radio"]:checked, [role="radio"][aria-checked="true"]').count()
            if already > 0:
                continue

            q_text = ((await g.inner_text()) or "").lower()
            if any(k in q_text for k in ["sponsor", "visa required", "need visa", "convict", "felony", "worked for", "former employee", "conflict"]):
                pref = "no"
            elif any(k in q_text for k in ["gender", "veteran", "disability", "ethnicity", "race"]):
                pref = "prefer not"
            elif any(k in q_text for k in ["authorized", "eligible", "relocate", "willing", "agree", "18 years", "available"]):
                pref = "yes"
            else:
                pref = (user_data.get("work_authorization") or "yes").lower()

            clicked = False
            radios = await g.locator('label:has(input[type="radio"]), [role="radio"], input[type="radio"]').all()
            for r in radios:
                rt = ((await r.inner_text()) or (await r.get_attribute("aria-label")) or (await r.get_attribute("value")) or "").lower()
                if pref in rt:
                    await r.click()
                    clicked = True
                    break
            if not clicked and radios:
                await radios[0].click()
                clicked = True

            if clicked:
                added += 1
                filled_fields.append(f"radio:{q_text[:35].strip()}")
                await asyncio.sleep(0.2)
        except Exception:
            continue

    # Consent / terms / declaration / required checkboxes (native + ARIA)
    try:
        cbs = await scope.locator('input[type="checkbox"], [role="checkbox"]').all()
        for cb in cbs[:15]:
            try:
                tag_name = await cb.evaluate("el => el.tagName.toLowerCase()")
                if tag_name == "input":
                    if await cb.is_checked():
                        continue
                else:
                    if (await cb.get_attribute("aria-checked")) == "true":
                        continue

                ctx = await cb.evaluate("""(el) => {
                    const l = el.closest('label') || el.closest('[role="listitem"]') || el.parentElement;
                    return ((el.name || '') + ' ' + (el.id || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (l ? l.innerText : '')).toLowerCase();
                }""")
                is_req = await cb.evaluate("el => el.required || el.getAttribute('aria-required') === 'true'")
                if is_req or any(k in ctx for k in ["consent", "agree", "terms", "privacy", "policy", "acknowledge", "confirm", "declare", "certify"]):
                    if tag_name == "input":
                        await cb.check(force=True)
                    else:
                        await cb.click()
                    added += 1
                    filled_fields.append(f"checkbox:{ctx[:30].strip()}")
                    await asyncio.sleep(0.2)
            except Exception:
                continue
    except Exception:
        pass

    return added


async def _upload_resume(scope, page, resume_path: str, filled_fields: List[str]) -> bool:
    """Upload resume file using file inputs or file-chooser buttons."""
    if not resume_path or not os.path.exists(resume_path):
        return False

    try:
        file_inputs = await scope.locator('input[type="file"]').all()
        # Sort so resume-labeled file inputs come first, image-only inputs skipped
        scored = []
        for fi in file_inputs:
            info = await fi.evaluate("""(el) => ({
                accept: (el.accept || '').toLowerCase(),
                ctx: ((el.name || '') + ' ' + (el.id || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + ((el.closest('label,div,section')?.innerText) || '')).toLowerCase()
            })""")
            if "image/" in info["accept"] and "pdf" not in info["accept"]:
                continue
            score = 0
            if any(k in info["ctx"] for k in ["resume", "cv", "curriculum"]):
                score += 10
            elif "cover" in info["ctx"]:
                score -= 5
            scored.append((score, fi))

        scored.sort(key=lambda x: x[0], reverse=True)
        for _, fi in scored:
            try:
                await fi.set_input_files(resume_path)
                await asyncio.sleep(1.0)
                filled_fields.append("resume_file")
                return True
            except Exception:
                continue

        # Fallback: lazy-mounted file inputs triggered by clicking Upload/Attach button
        for btn_sel in [
            'button:has-text("Attach Resume")',
            'button:has-text("Upload Resume")',
            'button:has-text("Attach CV")',
            'button:has-text("Upload CV")',
            'button:has-text("Attach")',
            'label:has-text("Attach")',
        ]:
            btn = scope.locator(btn_sel).first
            if await btn.count() > 0 and await btn.is_visible():
                try:
                    async with page.expect_file_chooser(timeout=4000) as fc_info:
                        await btn.click()
                    fc = await fc_info.value
                    await fc.set_files(resume_path)
                    await asyncio.sleep(1.2)
                    filled_fields.append("resume_file_chooser")
                    return True
                except Exception:
                    continue
    except Exception as e:
        logger.debug(f"Resume upload note: {e}")

    return False


async def fill_all_visible_fields(
    scope,
    page,
    user_data: dict,
    resume_path: str = "",
    cover_letter: str = "",
) -> Dict[str, Any]:
    """Scan and fill all visible form inputs, textareas, selects, dropdowns, radios, checkboxes, and resume."""
    enriched = _enrich_user_data(user_data, cover_letter=cover_letter)
    filled_fields: List[str] = []
    controls = await extract_all_form_controls(scope)

    # 1. Resume first (some ATS portals auto-parse and populate other fields from resume!)
    resume_uploaded = await _upload_resume(scope, page, resume_path, filled_fields)
    if resume_uploaded:
        # Refresh control list in case upload unlocked or pre-filled fields
        controls = await extract_all_form_controls(scope)

    # 2. Text / email / tel / url / number / date / textarea / select
    for ctrl in controls:
        tag = ctrl["tag"]
        marker = ctrl["marker"]
        loc = scope.locator(f'[data-ht-ctrl="{marker}"]').first
        if await loc.count() == 0:
            continue

        if tag == "select":
            if (ctrl.get("currentValue") or "").strip():
                # Still allow replacing blank-like value, skip if valid value already chosen
                cur_low = ctrl["currentValue"].strip().lower()
                if cur_low not in {"", "select", "none", "0"}:
                    continue
            field_key, target_val = match_semantic_field(ctrl, enriched)
            opt_val = _pick_best_select_option(ctrl.get("options", []), target_val or "", ctrl.get("labelContext", ""))
            if opt_val:
                try:
                    await loc.scroll_into_view_if_needed()
                    await loc.select_option(value=opt_val)
                    filled_fields.append(f"select:{field_key or ctrl['labelContext'][:25]}")
                    await asyncio.sleep(0.2)
                except Exception:
                    pass
            continue

        if tag in ("input", "textarea"):
            if ctrl["type"] == "file":
                continue
            field_key, value = match_semantic_field(ctrl, enriched)
            if not field_key or not value:
                continue
            try:
                cur = await loc.input_value()
                if cur and cur.strip():
                    continue
                await loc.scroll_into_view_if_needed()
                await loc.click()
                await loc.fill(str(value))
                # Trigger React/Angular/Vue change detection cleanly
                await loc.evaluate("""(el) => {
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                    el.dispatchEvent(new Event('change', { bubbles: true }));
                    el.dispatchEvent(new Event('blur', { bubbles: true }));
                }""")
                filled_fields.append(field_key)
                await asyncio.sleep(0.15)
            except Exception:
                continue

    # 3. Custom ARIA dropdowns
    await _fill_custom_dropdowns(scope, enriched, filled_fields)

    # 4. Radio buttons & checkboxes
    await _fill_radios_and_checkboxes(scope, enriched, filled_fields)

    # Clean up temporary markers & audit missing required fields
    missing_required: List[str] = []
    try:
        missing_required = await scope.evaluate("""() => {
            const missing = [];
            document.querySelectorAll('[data-ht-ctrl]').forEach(el => {
                const req = el.required || el.getAttribute('aria-required') === 'true';
                const tag = el.tagName.toLowerCase();
                const t = (el.type || '').toLowerCase();
                if (req && t !== 'file' && !(el.value || '').trim()) {
                    const name = el.getAttribute('aria-label') || el.placeholder || el.name || el.id || tag;
                    missing.push(name);
                }
                el.removeAttribute('data-ht-ctrl');
            });
            return missing.slice(0, 10);
        }""")
    except Exception:
        pass

    return {
        "fields_filled": len(filled_fields),
        "filled_fields": filled_fields,
        "resume_uploaded": resume_uploaded,
        "missing_required": missing_required,
    }


async def find_button(scope, selectors: List[str], exclude_words: Optional[List[str]] = None):
    """Find first visible, enabled button matching ordered selectors."""
    bad_words = ["sign in", "log in", "search", "filter", "back", "cancel"]
    if exclude_words:
        bad_words.extend(exclude_words)
    for sel in selectors:
        try:
            loc = scope.locator(sel)
            cnt = await loc.count()
            for i in range(min(cnt, 4)):
                btn = loc.nth(i)
                if not await btn.is_visible():
                    continue
                if await btn.is_disabled():
                    continue
                txt = ((await btn.inner_text()) or (await btn.get_attribute("value")) or "").strip().lower()
                if len(txt) > 60 or any(bad in txt for bad in bad_words):
                    continue
                return btn
        except Exception:
            continue
    return None


async def check_submission_success(page, pre_url: str = "", scope=None) -> Tuple[bool, str]:
    """Check confirmation indicators across main page + iframe scope while guarding against validation/login walls."""
    parts = []
    for target in ([scope, page] if scope is not None and scope is not page else [page]):
        try:
            parts.append((await target.inner_text("body", timeout=3500) or "").lower())
        except Exception:
            pass
    body_text = "\n".join(parts)

    url_lower = (page.url or "").lower()

    # Negative check: HTML5 :invalid or ARIA invalid controls on visible form
    for target in ([scope, page] if scope is not None and scope is not page else [page]):
        try:
            invalid_fields = await target.evaluate("""() => {
                const bad = [];
                document.querySelectorAll('input:invalid, textarea:invalid, select:invalid, [aria-invalid="true"]').forEach(el => {
                    const s = window.getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    if (s.display !== 'none' && s.visibility !== 'hidden' && r.width > 0 && r.height > 0) {
                        bad.push(el.getAttribute('aria-label') || el.placeholder || el.name || el.id || el.tagName);
                    }
                });
                return bad;
            }""")
            if invalid_fields:
                return False, f"Validation required/invalid field(s): {', '.join(invalid_fields[:5])}"
        except Exception:
            pass

    # Negative check: validation errors visible on page
    validation_phrases = [
        "this field is required",
        "is a required question",
        "please fill out this field",
        "please enter a valid",
        "please complete all required",
        "error: select a value",
    ]
    if any(vp in body_text for vp in validation_phrases):
        return False, "Validation errors present on form"

    is_login, login_reason = await detect_login_wall(page, page.url)
    if is_login:
        return False, login_reason

    confirm_kws = [
        "thank you for applying",
        "thanks for applying",
        "application submitted",
        "application has been submitted",
        "application received",
        "we have received your application",
        "successfully submitted",
        "your response has been recorded",
        "thanks for submitting",
        "we'll be in touch",
        "you have applied",
    ]
    for kw in confirm_kws:
        if kw in body_text:
            return True, f"Confirmed: '{kw}'"

    if pre_url and url_lower != pre_url.lower() and any(
        slug in url_lower for slug in ["confirmation", "thank", "submitted", "success", "complete"]
    ):
        return True, f"Redirected to confirmation URL: {page.url}"

    return False, ""


async def run_multistep_application(
    page,
    context,
    user_data: dict,
    resume_path: str = "",
    cover_letter: str = "",
    captcha_handler=None,
    engine_name: str = "generic",
    dry_run: bool = False,
    max_steps: int = 8,
) -> dict:
    """
    Universal multi-step application runner:
    1) Resolves search pages / Apply CTA buttons -> opens form (handling tabs/iframes)
    2) Detects login walls & CAPTCHAs
    3) Fills fields across multi-step pages (Next/Continue -> Review -> Submit)
    4) Respects dry_run (stops cleanly before final Submit for testing/preview)
    5) Verifies honest submission confirmation vs validation failures
    """
    active_page, navigated, nav_notes = await resolve_search_or_detail_page(page, context, user_data)

    # Check CAPTCHA or Login wall right after entering
    if captcha_handler and await captcha_handler.detect(active_page):
        return {
            "status": "captcha",
            "page_url": active_page.url,
            "engine": engine_name,
            "notes": nav_notes,
        }

    is_login, login_msg = await detect_login_wall(active_page, active_page.url)
    if is_login:
        return {
            "status": "login_required",
            "engine": engine_name,
            "message": login_msg,
            "page_url": active_page.url,
            "notes": nav_notes,
        }

    total_filled = 0
    all_filled_fields: List[str] = []
    all_missing_required: List[str] = []
    resume_uploaded_ever = False
    last_page_sig = ""

    for step in range(max_steps):
        if captcha_handler and await captcha_handler.detect(active_page):
            return {
                "status": "captcha",
                "page_url": active_page.url,
                "engine": engine_name,
                "fields_filled": total_filled,
                "filled_fields": all_filled_fields,
                "notes": nav_notes,
            }

        scope, is_iframe = await find_best_form_frame(active_page)
        if is_iframe:
            nav_notes.append(f"Step {step + 1}: Targeting embedded iframe form")

        fill_res = await fill_all_visible_fields(
            scope=scope,
            page=active_page,
            user_data=user_data,
            resume_path=resume_path,
            cover_letter=cover_letter,
        )
        total_filled += fill_res["fields_filled"]
        all_filled_fields.extend(fill_res["filled_fields"])
        all_missing_required = fill_res["missing_required"]
        resume_uploaded_ever = resume_uploaded_ever or fill_res["resume_uploaded"]

        # Look for Submit vs Next (exclude "Review and Submit" from final Submit!)
        submit_btn = await find_button(scope, SUBMIT_BUTTON_SELECTORS, exclude_words=["review"])
        if not submit_btn and is_iframe:
            submit_btn = await find_button(active_page, SUBMIT_BUTTON_SELECTORS, exclude_words=["review"])

        next_btn = await find_button(scope, NEXT_BUTTON_SELECTORS)
        if not next_btn and is_iframe:
            next_btn = await find_button(active_page, NEXT_BUTTON_SELECTORS)

        # If both Next and Submit exist, prefer Next only if text is clearly Next/Continue/Review
        if next_btn and not submit_btn:
            cur_sig = f"{active_page.url}:{step}:{len(all_filled_fields)}:{all_missing_required}"
            if cur_sig == last_page_sig:
                break
            last_page_sig = cur_sig
            await next_btn.scroll_into_view_if_needed()
            await next_btn.click()
            await wait_for_app_settle(active_page)
            nav_notes.append(f"Step {step + 1}: Advanced to next step")
            continue

        if submit_btn:
            if dry_run:
                return {
                    "status": "dry_run_ready",
                    "engine": engine_name,
                    "fields_filled": total_filled,
                    "filled_fields": all_filled_fields,
                    "resume_uploaded": resume_uploaded_ever,
                    "missing_required": all_missing_required,
                    "page_url": active_page.url,
                    "notes": nav_notes,
                    "message": f"Dry run completed: filled {total_filled} field(s), ready to submit",
                }

            if total_filled == 0 and not resume_uploaded_ever:
                return {
                    "status": "no_form_fields",
                    "engine": engine_name,
                    "fields_filled": 0,
                    "message": "Found a submit button but zero recognizable application fields to fill (avoided blind submit).",
                    "page_url": active_page.url,
                    "notes": nav_notes,
                }

            pre_url = active_page.url
            await submit_btn.scroll_into_view_if_needed()
            await submit_btn.click()
            await wait_for_app_settle(active_page)
            await asyncio.sleep(1.5)

            if captcha_handler and await captcha_handler.detect(active_page):
                return {
                    "status": "captcha",
                    "page_url": active_page.url,
                    "engine": engine_name,
                    "fields_filled": total_filled,
                    "filled_fields": all_filled_fields,
                    "notes": nav_notes,
                }

            confirmed, reason = await check_submission_success(active_page, pre_url=pre_url, scope=scope)
            if confirmed:
                return {
                    "status": "submitted",
                    "engine": engine_name,
                    "fields_filled": total_filled,
                    "filled_fields": all_filled_fields,
                    "resume_uploaded": resume_uploaded_ever,
                    "page_url": active_page.url,
                    "message": reason,
                    "notes": nav_notes,
                }

            # Check if validation errors kept the submit button on screen
            if reason:
                return {
                    "status": "validation_error",
                    "engine": engine_name,
                    "fields_filled": total_filled,
                    "filled_fields": all_filled_fields,
                    "missing_required": all_missing_required,
                    "message": reason,
                    "page_url": active_page.url,
                    "notes": nav_notes,
                }

            # Check if submit button disappeared (SPA replaced form without keyword match)
            still_submit = await find_button(scope, SUBMIT_BUTTON_SELECTORS)
            if not still_submit:
                return {
                    "status": "submitted",
                    "engine": engine_name,
                    "fields_filled": total_filled,
                    "filled_fields": all_filled_fields,
                    "resume_uploaded": resume_uploaded_ever,
                    "page_url": active_page.url,
                    "message": "Form submitted (submit control cleared after submit)",
                    "notes": nav_notes,
                }

            return {
                "status": "submitted_unconfirmed",
                "engine": engine_name,
                "fields_filled": total_filled,
                "filled_fields": all_filled_fields,
                "resume_uploaded": resume_uploaded_ever,
                "page_url": active_page.url,
                "notes": nav_notes,
            }

        # Neither Next nor Submit found
        break

    if total_filled > 0:
        return {
            "status": "no_submit",
            "engine": engine_name,
            "fields_filled": total_filled,
            "filled_fields": all_filled_fields,
            "resume_uploaded": resume_uploaded_ever,
            "missing_required": all_missing_required,
            "message": f"Filled {total_filled} field(s), but could not locate final Submit button.",
            "page_url": active_page.url,
            "notes": nav_notes,
        }

    is_closed, closed_msg = await detect_closed_posting(active_page)
    if is_closed:
        return {
            "status": "expired",
            "engine": engine_name,
            "fields_filled": 0,
            "message": closed_msg,
            "page_url": active_page.url,
            "notes": nav_notes,
        }

    return {
        "status": "no_form_found",
        "engine": engine_name,
        "fields_filled": 0,
        "message": "No fillable application form or Apply CTA found on page (portal may require login or unsupported JS flow).",
        "page_url": active_page.url,
        "notes": nav_notes,
    }
