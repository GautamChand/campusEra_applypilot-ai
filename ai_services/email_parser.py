"""
Hill Talks — Email Job Parser
Extracts structured job information from email content using NLP pattern matching.
Filters out newsletters, marketing emails, and security notifications.
Extracts ATS application links (Workday, Greenhouse, Lever, etc.)
"""

import re
from datetime import datetime, timedelta
from typing import Optional
from urllib.parse import urlparse


class EmailJobParser:
    """Parses email content to extract structured job/internship details."""

    # Addresses that cannot receive applications (filtering for apply_email)
    NOREPLY_PATTERNS = [
        "noreply", "no-reply", "no_reply", "donotreply", "do-not-reply",
        "notifications@", "digest@", "newsletter@", "mailer@", "mailer-daemon",
        "bounce@", "postmaster@", "info@", "updates@", "news@",
    ]

    # Maps sender email domains to their job portal domains.
    # When an email comes from these senders, we look for links matching the portal domain.
    SENDER_PORTAL_MAP = {
        "unstop.news": ["unstop.com"],
        "unstop.com": ["unstop.com"],
        "recruiting.cisco.com": ["cisco.com", "jobs.cisco.com", "careers.cisco.com"],
        "cisco.com": ["cisco.com", "jobs.cisco.com"],
        "amazon.com": ["amazon.jobs"],
        "microsoft.com": ["careers.microsoft.com", "apply.careers.microsoft.com"],
        "google.com": ["careers.google.com"],
        "linkedin.com": ["linkedin.com/jobs"],
        "naukri.com": ["naukri.com"],
        "internshala.com": ["internshala.com"],
        "indeed.com": ["indeed.com"],
        "glassdoor.com": ["glassdoor.com"],
        "wellfound.com": ["wellfound.com"],
        "angel.co": ["wellfound.com", "angel.co"],
        "hirect.in": ["hirect.in"],
        "hirist.com": ["hirist.com"],
        "cutshort.io": ["cutshort.io"],
        "ycombinator.com": ["workatastartup.com"],
    }

    # Senders to explicitly ignore (newsletters, educational spam, notifications)
    IGNORE_SENDERS = [
        "coursera.org",
        "udemy.com",
        "edx.org",
        "mails.microsoft.com",
        "notifications@github.com",
        "noreply@medium.com",
        "substack.com",
        "duolingo.com",
        "spotify.com",
        "quora.com",
        "reddit.com",
        "twitter.com",
        "x.com",
        "facebookmail.com",
        "accountprotection.microsoft.com",
        "no-reply@accounts.google.com",
        "noreply-accounts@google.com",
        "googleone-noreply@google.com",
        "digest.groww.in",
        "groww.in",
        "proton.me",
        "supercell.com",
        "email.openai.com",
        "amazon.in",
        "store-news@amazon",
        "flipkart.com",
        "myntra.com",
        "zomato.com",
        "swiggy.com",
        "asus.com",
        "rog.asus.com",
        "steampowered.com",
        "epicgames.com",
        "promomail.microsoft.com",
        "invitations@linkedin.com",
        "messages-noreply@linkedin.com",
        "newsletters-noreply@linkedin.com",
        "groups-noreply@linkedin.com",
        "updates-noreply@linkedin.com",
        "editors-noreply@linkedin.com",
        "notifications-noreply@linkedin.com",
        "no-reply@kaggle.com",
        "ship@info.vercel.com",
        "courses.codingninjas.com",
        "careercamp.codingninjas.com",
        "info@foundjobs.in",
        "semanticscholar.org",
    ]

    # Subject patterns that are definitely NOT job openings
    IGNORE_SUBJECT_PATTERNS = [
        r"congrats! you['’]re in",
        r"sign in to your .* account",
        r"verify your email",
        r"password reset",
        r"security alert",
        r"weekly digest",
        r"newsletter",
        r"your subscription",
        r"payment received",
        r"order confirmation",
        r"course recommendation",
        r"new course",
        r"welcome to",
        r"gaming upgrade",
        r"grocery delivery",
        r"azure for students",
        r"get started with azure",
        r"access free software",
        r"token pass",
        r"webinar registration",
        r"quiz waiting",
        r"vouchers",
        r"airpods",
        r"accepted your invitation",
        r"wants to connect",
        r"viewed your profile",
        r"we found something you might like",
        r"get featured on",
        r"big billion|flash sale|mega sale|cashback|voucher",
    ]

    # Keywords that indicate a job-related email
    JOB_KEYWORDS = [
        "hiring", "internship", "job opening", "position", "vacancy", "apply",
        "application", "recruitment", "career", "opportunity", "role",
        "we are looking for", "join our team", "deadline", "stipend", "salary",
        "fresher", "campus placement", "walk-in", "work from home", "remote",
        "full-time", "part-time", "contract", "developer", "engineer", "analyst",
        "designer", "manager", "intern", "trainee", "associate",
    ]

    # Patterns to extract deadlines
    DEADLINE_PATTERNS = [
        r"deadline[:\s]*(\d{1,2}[\s/\-\.]\w+[\s/\-\.]\d{2,4})",
        r"last date[:\s]*(\d{1,2}[\s/\-\.]\w+[\s/\-\.]\d{2,4})",
        r"apply (?:by|before)[:\s]*(\d{1,2}[\s/\-\.]\w+[\s/\-\.]\d{2,4})",
        r"closes? on[:\s]*(\d{1,2}[\s/\-\.]\w+[\s/\-\.]\d{2,4})",
        r"due date[:\s]*(\d{1,2}[\s/\-\.]\w+[\s/\-\.]\d{2,4})",
        r"(\d{1,2}[\s/\-]\w{3,9}[\s/\-]\d{2,4})\s*(?:is the|deadline)",
        r"deadline[:\s]*(\d{4}-\d{2}-\d{2})",
        r"last date[:\s]*(\d{4}-\d{2}-\d{2})",
    ]

    # Patterns to extract apply-to email
    APPLY_EMAIL_PATTERNS = [
        r"(?:send|mail|email|apply|forward|submit)\s+(?:your\s+)?(?:resume|cv|application)\s+(?:to|at)[:\s]*([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
        r"(?:apply|applications?)\s+(?:to|at)[:\s]*([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
        r"(?:contact|reach)\s+(?:us\s+)?(?:at|on)[:\s]*([a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,})",
    ]

    # Common skill keywords to look for
    SKILL_KEYWORDS = [
        "python", "java", "javascript", "react", "node.js", "django", "flask",
        "sql", "postgresql", "mongodb", "docker", "kubernetes", "aws", "azure",
        "gcp", "git", "html", "css", "typescript", "rust", "go", "c++", "c#",
        "machine learning", "deep learning", "nlp", "computer vision",
        "data science", "data analysis", "power bi", "tableau", "excel",
        "communication", "leadership", "teamwork", "problem solving",
        "tensorflow", "pytorch", "pandas", "numpy", "scikit-learn",
        "rest api", "graphql", "microservices", "agile", "scrum",
        "figma", "adobe", "photoshop", "illustrator", "ui/ux",
        "marketing", "seo", "content writing", "copywriting",
    ]

    def is_job_email(self, subject: str, body: str, sender_email: str = "") -> bool:
        """Check if an email is a legitimate job/internship posting."""
        subject_lower = subject.lower().strip()
        sender_lower = sender_email.lower().strip()

        # 1. Check sender blocklist
        for blocked_sender in self.IGNORE_SENDERS:
            if blocked_sender in sender_lower:
                return False

        # 2. Check subject blocklist
        for pattern in self.IGNORE_SUBJECT_PATTERNS:
            if re.search(pattern, subject_lower):
                return False

        # 3. Check for job keywords (require strong job signal)
        text = f"{subject_lower} {body.lower()}"
        strong_signals = ["hiring", "internship", "job opening", "vacancy", "recruitment", "placement", "apply now", "lpa", "stipend", "careers@", "jobs@"]
        has_strong = any(s in text for s in strong_signals)
        match_count = sum(1 for kw in self.JOB_KEYWORDS if kw in text)
        return has_strong and match_count >= 2

    def parse_job_email(self, subject: str, body: str, sender_email: str) -> dict:
        """Parse an email and extract structured job information."""
        text = f"{subject}\n{body}"
        text_lower = text.lower()

        return {
            "subject": subject,
            "sender_email": sender_email,
            "job_title": self._extract_job_title(subject, body),
            "company": self._extract_company(subject, body, sender_email),
            "requirements": self._extract_requirements(body),
            "skills": self._extract_skills(body),
            "deadline": self._extract_deadline(body),
            "apply_email": self._extract_apply_email(body, sender_email),
            "apply_link": self._extract_apply_link(body, sender_email),
            "job_type": self._extract_job_type(text_lower),
            "location": self._extract_location(body),
            "stipend": self._extract_stipend(body),
        }

    def _extract_job_title(self, subject: str, body: str) -> str:
        """Extract the job title from subject or body."""
        title_patterns = [
            r"(?:hiring|opening|vacancy|position|role)\s*(?:for|:)\s*(.+?)(?:\s*[-–|]|\s*$)",
            r"(?:looking for|seeking)\s+(?:a\s+)?(.+?)(?:\s*[-–|]|\s*$)",
            r"^(.+?)\s*(?:intern|developer|engineer|analyst|designer|manager)",
        ]

        for pattern in title_patterns:
            match = re.search(pattern, subject, re.IGNORECASE)
            if match:
                title = match.group(1).strip()
                if 5 < len(title) < 100:
                    return title

        cleaned = re.sub(r"^(?:re:|fwd?:|fw:)\s*", "", subject, flags=re.IGNORECASE).strip()
        cleaned = re.sub(r"^(?:urgent|important|reminder)[:\s]*", "", cleaned, flags=re.IGNORECASE).strip()
        return cleaned[:100] if cleaned else "Software Engineering Role"

    def _extract_company(self, subject: str, body: str, sender_email: str) -> str:
        """Extract company name cleanly from subject, body, or sender domain."""
        # 1. Try regex patterns in subject or body
        company_patterns = [
            r"(?:at|with|for|join)\s+([A-Z][A-Za-z0-9\s&]{2,30}?)(?:\s+team|\s+careers|\s+is hiring|\s*[-–|]|\s*$)",
            r"(?:About|Company)\s*:?\s*([A-Z][A-Za-z0-9\s&]{2,30}?)(?:\s*is|\s*,|\n)",
        ]

        for pattern in company_patterns:
            match = re.search(pattern, f"{subject} {body}")
            if match:
                company = match.group(1).strip()
                if 2 < len(company) < 40 and company.lower() not in ["email", "mails", "newsletter", "team", "the"]:
                    return company

        # 2. Extract from email domain (strip subdomains like mails., careers., email.)
        domain = sender_email.split("@")[-1].lower() if "@" in sender_email else ""
        if domain:
            parts = domain.split(".")
            # Filter out generic subdomains
            parts = [p for p in parts if p not in [
                "mail", "mails", "email", "emails", "m", "learn", "news",
                "notifications", "careers", "jobs", "wd1", "wd3", "wd5",
                "com", "org", "net", "io", "co", "in", "edu"
            ]]
            if parts:
                return parts[-1].title()

        return "Hiring Company"

    def _extract_requirements(self, body: str) -> list[str]:
        """Extract job requirements/qualifications."""
        requirements = []
        req_section = re.search(
            r"(?:requirements?|qualifications?|what we.+?looking|must have|skills? required)[:\s]*\n((?:[\s\S]*?))\n\n",
            body,
            re.IGNORECASE,
        )

        if req_section:
            lines = req_section.group(1).split("\n")
            for line in lines:
                line = re.sub(r"^[\s•\-\*\d\.]+", "", line).strip()
                if line and len(line) > 5:
                    requirements.append(line)

        return requirements[:10]

    def _extract_skills(self, body: str) -> list[str]:
        """Extract required skills from email body."""
        body_lower = body.lower()
        found = []
        for skill in self.SKILL_KEYWORDS:
            if skill in body_lower:
                found.append(skill.title())
        return found

    def _extract_deadline(self, body: str) -> Optional[str]:
        """Extract application deadline."""
        for pattern in self.DEADLINE_PATTERNS:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                date_str = match.group(1).strip()
                parsed = self._parse_date(date_str)
                if parsed:
                    return parsed.isoformat()
                return date_str
        return None

    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Try parsing various date formats."""
        formats = [
            "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y",
            "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y",
            "%d %B, %Y", "%d %b, %Y",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(date_str.strip(), fmt)
            except ValueError:
                continue
        return None

    def _is_noreply(self, email: str) -> bool:
        """Check if an email address is a noreply/automated address."""
        email_lower = email.lower()
        return any(p in email_lower for p in self.NOREPLY_PATTERNS)

    def _extract_apply_email(self, body: str, sender_email: str) -> str:
        """Extract the email to send applications to. Filters out noreply addresses."""
        # First try explicit apply-to patterns in body
        for pattern in self.APPLY_EMAIL_PATTERNS:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                candidate = match.group(1).strip()
                if not self._is_noreply(candidate):
                    return candidate

        # Fall back to sender, but only if it's not a noreply
        if not self._is_noreply(sender_email):
            return sender_email

        # If sender is noreply, try to find ANY real email in body
        all_emails = re.findall(
            r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', body
        )
        for email in all_emails:
            if not self._is_noreply(email) and email != sender_email:
                return email

        # Last resort: return empty (no valid apply email)
        return ""

    def _extract_apply_link(self, body: str, sender_email: str = "") -> Optional[str]:
        """
        Extract the best application portal URL from email body.

        Strategy (in priority order):
        1. Known ATS domain URLs (Workday, Greenhouse, Lever, etc.)
        2. Sender-portal mapped URLs (Unstop emails → unstop.com links)
        3. HTML href links containing job/apply keywords
        4. Plain-text URLs with apply/career keywords
        """
        all_candidates = []
        skip_url_re = re.compile(
            r"(comm/open|communicationopen|action=download|module=appinert|unsubscribe|email-tracking|click\.track|pixel|tracking|\.(?:png|jpe?g|gif|svg|ico)(?:\?|$)|play\.google\.com|apps\.apple\.com)",
            re.IGNORECASE,
        )

        # ---- 1. Known ATS domain URLs (highest priority) ----
        ats_domains = [
            "myworkdayjobs.com", "greenhouse.io", "jobs.lever.co",
            "ashbyhq.com", "smartrecruiters.com", "jobvite.com",
            "taleo.net", "icims.com", "successfactors.com",
            "breezy.hr", "bamboohr.com", "recruiterbox.com",
            "linkedin.com/jobs", "naukri.com", "internshala.com",
            "indeed.com", "unstop.com", "wellfound.com",
            "careers.cisco.com", "jobs.cisco.com",
            "amazon.jobs", "careers.microsoft.com",
            "apply.careers.microsoft.com", "careers.google.com",
            "forms.gle", "docs.google.com/forms", "typeform.com",
            "angel.co/jobs", "cutshort.io", "hirect.in", "hirist.com",
            "workatastartup.com", "glassdoor.com",
        ]
        ats_pattern_str = "|".join(re.escape(d) for d in ats_domains)
        ats_re = re.compile(
            r"https?://(?:[a-zA-Z0-9_\-\.]+\.)?(?:" + ats_pattern_str + r")[^\s\)\"'>]*",
            re.IGNORECASE
        )
        for m in ats_re.finditer(body):
            url = m.group(0).split("{{")[0].rstrip(".,;)>[")
            if url and not skip_url_re.search(url):
                all_candidates.append((url, 100))

        # ---- 2. Sender-portal mapped URLs ----
        sender_domain = sender_email.split("@")[-1].lower() if "@" in sender_email else ""
        portal_domains = []
        for key, domains in self.SENDER_PORTAL_MAP.items():
            if key in sender_domain:
                portal_domains = domains
                break

        if portal_domains:
            for portal in portal_domains:
                portal_re = re.compile(
                    r"https?://(?:[a-zA-Z0-9_\-\.]+\.)?" + re.escape(portal) + r"[^\s\)\"'>]*",
                    re.IGNORECASE
                )
                for m in portal_re.finditer(body):
                    url = m.group(0).rstrip(".,;)>")
                    if url and not skip_url_re.search(url):
                        all_candidates.append((url, 90))

        # ---- 3. HTML href links with job/apply keywords ----
        href_re = re.compile(
            r'href=["\']\s*(https?://[^"\'\s>]+)["\']',
            re.IGNORECASE
        )
        job_keywords = [
            "apply", "career", "job", "position", "vacancy", "opportunity",
            "hiring", "register", "view-job", "view_job", "viewjob",
            "openings", "intern", "recruit", "/o/", "/p/",
        ]
        for m in href_re.finditer(body):
            url = m.group(1).rstrip(".,;)>")
            url_lower = url.lower()
            if skip_url_re.search(url_lower):
                continue
            score = 0
            for kw in job_keywords:
                if kw in url_lower:
                    score += 15
            if score > 0:
                all_candidates.append((url, min(score, 80)))

        # ---- 4. Plain-text URLs with apply/career keywords ----
        plaintext_re = re.compile(
            r"https?://[^\s\)\"'<>]+",
            re.IGNORECASE
        )
        for m in plaintext_re.finditer(body):
            url = m.group(0).rstrip(".,;)>")
            url_lower = url.lower()
            skip_patterns = [
                "unsubscribe", "email-tracking", "click.track", "pixel",
                ".png", ".jpg", ".gif", ".svg", "mailto:", "tel:",
                "facebook.com", "twitter.com", "instagram.com", "youtube.com",
                "play.google.com", "apps.apple.com", "privacy", "terms",
            ]
            if any(sp in url_lower for sp in skip_patterns):
                continue
            score = 0
            for kw in job_keywords:
                if kw in url_lower:
                    score += 10
            for portal in portal_domains:
                if portal in url_lower:
                    score += 30
            if score > 0 and (url, score) not in all_candidates:
                all_candidates.append((url, min(score, 70)))

        # ---- Pick the best candidate ----
        if not all_candidates:
            return None
        all_candidates.sort(key=lambda x: x[1], reverse=True)
        return all_candidates[0][0]

    def _extract_job_type(self, text: str) -> str:
        """Determine if internship, full-time, part-time, etc."""
        if any(kw in text for kw in ["internship", "intern", "trainee", "stipend"]):
            return "internship"
        if any(kw in text for kw in ["part-time", "part time"]):
            return "part_time"
        if any(kw in text for kw in ["contract", "freelance"]):
            return "contract"
        if any(kw in text for kw in ["remote", "work from home", "wfh"]):
            return "remote"
        return "full_time"

    def _extract_location(self, body: str) -> Optional[str]:
        """Extract job location."""
        loc_patterns = [
            r"(?:location|based (?:in|at)|office)[:\s]+([A-Z][a-zA-Z\s,]+?)(?:\n|\.|\|)",
            r"(?:Dehradun|Bhimtal|Haldwani|Delhi|Bangalore|Mumbai|Pune|Hyderabad|Chennai|Kolkata|Noida|Gurgaon|Remote)",
        ]
        for pattern in loc_patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                return match.group(0).strip() if match.lastindex is None else match.group(1).strip()
        return None

    def _extract_stipend(self, body: str) -> Optional[str]:
        """Extract salary/stipend information."""
        patterns = [
            r"(?:stipend|salary|ctc|compensation|package)[:\s]*(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\s*[-–]\s*[\d,]+)?(?:\s*(?:per month|p\.?m\.?|lpa|per annum|k|K))?)",
            r"(?:₹|Rs\.?|INR)\s*([\d,]+(?:\s*[-–]\s*[\d,]+)?(?:\s*(?:per month|p\.?m\.?|lpa|per annum|k|K))?)",
        ]
        for pattern in patterns:
            match = re.search(pattern, body, re.IGNORECASE)
            if match:
                return match.group(1).strip()
        return None


# Singleton
email_parser = EmailJobParser()
