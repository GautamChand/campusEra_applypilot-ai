"""
Hill Talks / CampusEra — AI HTML/CSS Form Syntax Extractor (4th Form Strategy)
When a job link does not match a known ATS template (Greenhouse, Lever, Workday, etc.),
this engine extracts the live page's HTML/CSS form syntax, detects login walls honestly,
maps CSS selectors semantically to the user's Job Profile (via LLM if configured or
multi-signal HTML/CSS heuristics), and fills/submits multi-step forms.
"""

import logging
import os
import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from .dom_helpers import (
    _enrich_user_data,
    click_consent_checkboxes,
    fill_all_visible_fields,
    find_best_form_frame,
    run_multistep_application,
    upload_resume_anywhere,
    wait_for_app_settle,
)

logger = logging.getLogger("ats.ai_html_extractor")

EXTENDED_CSS_RULES: List[tuple[str, re.Pattern]] = [
    ("email", re.compile(r"e[\s_-]?mail", re.I)),
    ("phone", re.compile(r"phone|mobile|whatsapp|contact[\s_-]?no|tel", re.I)),
    ("first_name", re.compile(r"first[\s_-]?name|fname|given[\s_-]?name", re.I)),
    ("last_name", re.compile(r"last[\s_-]?name|lname|surname|family[\s_-]?name", re.I)),
    ("full_name", re.compile(r"full[\s_-]?name|candidate[\s_-]?name|applicant[\s_-]?name|^name$", re.I)),
    ("linkedin", re.compile(r"linkedin", re.I)),
    ("github", re.compile(r"github", re.I)),
    ("website", re.compile(r"portfolio|website|personal[\s_-]?url|blog", re.I)),
    ("tenth_percentage", re.compile(r"10th|tenth|ssc|matric|high[\s_-]?school.*(?:%|percent|marks|score)", re.I)),
    ("twelfth_percentage", re.compile(r"12th|twelfth|hsc|intermediate|senior[\s_-]?secondary.*(?:%|percent|marks|score)", re.I)),
    ("cgpa", re.compile(r"cgpa|gpa|grade|percentage|aggregate", re.I)),
    ("graduation_year", re.compile(r"graduat|pass[\s_-]?out|passing[\s_-]?year|batch", re.I)),
    ("university", re.compile(r"university|college|institute|institution|school", re.I)),
    ("degree", re.compile(r"degree|qualification|course|program", re.I)),
    ("major", re.compile(r"major|branch|department|specialization|stream|discipline", re.I)),
    ("dob", re.compile(r"date[\s_-]?of[\s_-]?birth|\bdob\b|birth[\s_-]?date", re.I)),
    ("govt_id_number", re.compile(r"aadhaar|aadhar|pan[\s_-]?(?:no|num|card)|passport[\s_-]?(?:no|num)|govt[\s_-]?id|national[\s_-]?id|roll[\s_-]?no|student[\s_-]?id", re.I)),
    ("postal_code", re.compile(r"pin[\s_-]?code|zip|postal", re.I)),
    ("city", re.compile(r"\bcity\b|town|current[\s_-]?city", re.I)),
    ("state", re.compile(r"\bstate\b|province|region", re.I)),
    ("country", re.compile(r"\bcountry\b|nationality", re.I)),
    ("address", re.compile(r"address|street|locality", re.I)),
    ("location", re.compile(r"location|where[\s_-]?are[\s_-]?you", re.I)),
    ("skills", re.compile(r"skills|technologies|tech[\s_-]?stack", re.I)),
    ("experience_years", re.compile(r"years?[\s_-]?(?:of[\s_-]?)?exp|total[\s_-]?exp", re.I)),
    ("current_company", re.compile(r"current[\s_-]?company|employer|organization", re.I)),
    ("current_title", re.compile(r"current[\s_-]?(?:title|role|designation)", re.I)),
    ("salary_expectation", re.compile(r"ctc|salary|compensation|expected[\s_-]?pay", re.I)),
    ("notice_period", re.compile(r"notice[\s_-]?period|joining[\s_-]?time", re.I)),
    ("start_date", re.compile(r"start[\s_-]?date|available|join", re.I)),
    ("cover_letter", re.compile(r"cover[\s_-]?letter|summary|about[\s_-]?yourself|why[\s_-]?(?:you|this|join)|bio", re.I)),
]


async def extract_form_html_css_schema(scope) -> List[Dict[str, Any]]:
    """Inspect live DOM and extract compact HTML/CSS syntax descriptors for all visible form fields."""
    try:
        items = await scope.evaluate(
            """() => {
                const nodes = Array.from(document.querySelectorAll('input, textarea, select'));
                const results = [];
                const esc = (s) => (s || '').replace(/([ #;?%&,.+*~\\':"!^$[\\]()=>|/@])/g, '\\\\$1');
                for (const el of nodes) {
                    const st = window.getComputedStyle(el);
                    if (st.display === 'none' || st.visibility === 'hidden' || el.type === 'hidden') continue;
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 && rect.height === 0 && el.type !== 'file') continue;

                    let labelText = '';
                    if (el.id) {
                        const lbl = document.querySelector(`label[for="${esc(el.id)}"]`);
                        if (lbl) labelText = (lbl.innerText || '').trim();
                    }
                    if (!labelText) {
                        const parentLbl = el.closest('label');
                        if (parentLbl) labelText = (parentLbl.innerText || '').trim();
                    }
                    if (!labelText) {
                        const container = el.closest('.field, .form-group, .application-question, li, tr, div');
                        if (container) {
                            const h = container.querySelector('label, .label, legend, span');
                            if (h) labelText = (h.innerText || '').trim();
                        }
                    }

                    let cssSelector = el.tagName.toLowerCase();
                    if (el.id) cssSelector = `#${esc(el.id)}`;
                    else if (el.name) cssSelector = `${el.tagName.toLowerCase()}[name="${el.name.replace(/"/g, '\\\\"')}"]`;
                    else if (el.getAttribute('aria-label')) cssSelector = `${el.tagName.toLowerCase()}[aria-label="${el.getAttribute('aria-label').replace(/"/g, '\\\\"')}"]`;
                    else if (el.className && typeof el.className === 'string') {
                        const cls = el.className.trim().split(/\\s+/).slice(0, 2).filter(Boolean);
                        if (cls.length) cssSelector += '.' + cls.map(esc).join('.');
                    }

                    const opts = el.tagName === 'SELECT'
                        ? Array.from(el.options).slice(0, 15).map(o => (o.text || '').trim()).filter(Boolean)
                        : [];

                    results.push({
                        tag: el.tagName.toLowerCase(),
                        type: (el.type || '').toLowerCase(),
                        id: el.id || '',
                        name: el.name || '',
                        class_name: typeof el.className === 'string' ? el.className.slice(0, 80) : '',
                        css_selector: cssSelector,
                        label: labelText.slice(0, 120),
                        placeholder: (el.placeholder || '').slice(0, 80),
                        aria_label: (el.getAttribute('aria-label') || '').slice(0, 80),
                        required: !!(el.required || el.getAttribute('aria-required') === 'true'),
                        has_value: !!(el.value && el.value.trim()),
                        options: opts,
                    });
                    if (results.length >= 45) break;
                }
                return results;
            }"""
        )
        return items or []
    except Exception as e:
        logger.debug(f"Schema extract error: {e}")
        return []


def _semantic_map_field(descriptor: Dict[str, Any]) -> Optional[str]:
    """Map an extracted HTML/CSS field descriptor to a Job Profile key."""
    haystack = " ".join([
        descriptor.get("label", ""),
        descriptor.get("aria_label", ""),
        descriptor.get("placeholder", ""),
        descriptor.get("name", ""),
        descriptor.get("id", ""),
        descriptor.get("class_name", ""),
    ])
    if re.search(r"search|filter|keyword|coupon|captcha|otp", haystack, re.I):
        return None
    for key, pat in EXTENDED_CSS_RULES:
        if pat.search(haystack):
            return key
    return None


class AIHtmlCssFormEngine:
    """
    4th Form Strategy: AI HTML/CSS Form Syntax Extractor & Filler.
    Detects login walls cleanly, parses DOM HTML/CSS selectors, maps them to the user's
    Job Profile (including 10th/12th marks, Govt ID, documents, and resume), and submits.
    """

    URL_PATTERNS = []

    async def apply(
        self,
        page,
        user_data: dict,
        resume_path: str,
        cover_letter: str = "",
        captcha_handler=None,
        dry_run: bool = False,
    ) -> dict:
        try:
            logger.info(f"AIHtmlCssFormEngine: Extracting HTML/CSS syntax on {page.url}")
            await wait_for_app_settle(page)

            enriched = _enrich_user_data(user_data, cover_letter=cover_letter)
            # Include extended Job Profile fields (10th/12th marks, DOB, Govt ID)
            for extra_key in ("tenth_percentage", "twelfth_percentage", "dob", "govt_id_type", "govt_id_number", "summary"):
                if user_data.get(extra_key):
                    enriched[extra_key] = str(user_data[extra_key]).strip()

            scope, _ = await find_best_form_frame(page)
            schema = await extract_form_html_css_schema(scope)

            # Check login wall honestly: password field + no normal application fields
            pw_fields = [f for f in schema if f.get("type") == "password"]
            non_auth_fields = [f for f in schema if f.get("type") not in ("password", "submit", "button", "checkbox")]
            if pw_fields and len(non_auth_fields) <= 2:
                domain = urlparse(page.url).netloc or "this portal"
                return {
                    "status": "login_required",
                    "engine": "ai_html_css",
                    "portal_domain": domain,
                    "extracted_form_schema": schema[:20],
                    "page_url": page.url,
                    "error": f"{domain} requires a one-time login session before applying. Save cookies once under Portal Sessions.",
                }

            # Annotate schema with semantic profile mappings
            mapped_schema = []
            direct_filled = 0
            direct_keys: List[str] = []

            for f in schema:
                mapped_key = _semantic_map_field(f)
                f_copy = dict(f)
                f_copy["mapped_profile_key"] = mapped_key or ("resume" if f.get("type") == "file" else "unmapped")
                mapped_schema.append(f_copy)

                if mapped_key and f.get("tag") in ("input", "textarea") and f.get("type") not in ("file", "radio", "checkbox", "hidden", "password"):
                    val = str(enriched.get(mapped_key) or "").strip()
                    if val and not f.get("has_value"):
                        try:
                            loc = scope.locator(f["css_selector"]).first
                            if await loc.count() > 0 and await loc.is_visible():
                                await loc.fill(val)
                                direct_filled += 1
                                direct_keys.append(mapped_key)
                        except Exception:
                            pass

            # Run full universal multi-step + iframe + dropdown + checkbox + resume filler
            multi_res = await run_multistep_application(
                page=page,
                context=page.context,
                user_data=enriched,
                resume_path=resume_path,
                cover_letter=enriched.get("cover_letter", cover_letter),
                captcha_handler=captcha_handler,
                engine_name="ai_html_css",
                dry_run=dry_run,
            )
            multi_res["extracted_form_schema"] = mapped_schema[:35]
            if direct_filled > 0:
                multi_res["fields_filled"] = max(multi_res.get("fields_filled", 0), direct_filled)
                existing_filled = list(multi_res.get("filled_fields") or [])
                for dk in direct_keys:
                    if dk not in existing_filled:
                        existing_filled.append(dk)
                multi_res["filled_fields"] = existing_filled
            return multi_res
        except Exception as e:
            logger.error(f"AIHtmlCssFormEngine error: {e}")
            return {"status": "error", "engine": "ai_html_css", "error": str(e)}
