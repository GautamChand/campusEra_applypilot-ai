"""
Hill Talks — AI Resume Analysis Provider
Phase 2: Offline resume parsing and ATS scoring.

Uses:
- spaCy (NER for entity extraction)
- sentence-transformers (semantic similarity for ATS matching)
- scikit-learn (TF-IDF fallback)
- PyPDF2 + python-docx (document parsing)
"""

import re
from abc import ABC, abstractmethod
from typing import Optional, List, Dict


class ResumeProvider(ABC):
    """Abstract interface for resume analysis."""

    @abstractmethod
    def extract_skills(self, text: str) -> dict:
        """Extract skills, education, experience from resume text."""
        pass

    @abstractmethod
    def analyze(self, resume_text: str, resume_skills: list,
                job_description: str, required_skills: list,
                preferred_skills: list, job_title: str) -> dict:
        """Analyze resume against job description and return ATS score."""
        pass


class OfflineResumeProvider(ResumeProvider):
    """
    Offline resume analysis using NLP.
    - Skill extraction: Pattern matching + curated skill database
    - ATS scoring: Keyword overlap (40%) + section analysis (30%) + formatting (30%)
    """

    # Curated skill database organized by category
    SKILL_DATABASE = {
        "programming": [
            "python", "java", "javascript", "typescript", "c++", "c#", "go", "rust",
            "ruby", "php", "swift", "kotlin", "scala", "r", "matlab", "perl",
            "html", "css", "sql", "bash", "shell", "powershell",
        ],
        "frameworks": [
            "react", "angular", "vue", "next.js", "django", "flask", "fastapi",
            "spring", "express", "node.js", "rails", "laravel", ".net", "flutter",
            "react native", "svelte", "nuxt", "nest.js", "tensorflow", "pytorch",
            "scikit-learn", "pandas", "numpy", "opencv",
        ],
        "databases": [
            "postgresql", "mysql", "mongodb", "redis", "elasticsearch",
            "dynamodb", "cassandra", "sqlite", "oracle", "sql server",
            "firebase", "supabase",
        ],
        "cloud_devops": [
            "aws", "azure", "gcp", "docker", "kubernetes", "terraform",
            "jenkins", "github actions", "gitlab ci", "ansible", "nginx",
            "linux", "ci/cd", "microservices", "serverless",
        ],
        "data_ai": [
            "machine learning", "deep learning", "nlp", "computer vision",
            "data science", "data analysis", "data engineering", "etl",
            "statistics", "a/b testing", "big data", "spark", "hadoop",
            "power bi", "tableau", "jupyter",
        ],
        "soft_skills": [
            "leadership", "communication", "teamwork", "problem solving",
            "project management", "agile", "scrum", "critical thinking",
            "time management", "presentation",
        ],
        "design": [
            "figma", "sketch", "adobe xd", "photoshop", "illustrator",
            "ui/ux", "user research", "wireframing", "prototyping",
            "design thinking", "canva",
        ],
    }

    # Education keywords (strict boundaries + dot required for 2-letter abbreviations so gmail.com/manage never match)
    EDUCATION_PATTERNS = [
        r"(?<![a-z0-9.])(?:b\.?tech|bachelor(?:'s)?|b\.e\.?|b\.?sc|b\.?com|b\.a\.?|bca|bba)(?![a-z0-9])",
        r"(?<![a-z0-9.])(?:m\.?tech|master(?:'s)?|m\.e\.?|m\.?sc|m\.?com|m\.a\.?|mca|mba)(?![a-z0-9])",
        r"(?<![a-z0-9.])(?:ph\.?d|doctorate)(?![a-z0-9])",
        r"(?<![a-z0-9.])(?:diploma|certificate|certification)(?![a-z0-9])",
    ]

    DEGREE_KEYWORDS = [
        "computer science", "information technology", "electrical",
        "mechanical", "civil", "electronics", "software engineering",
        "data science", "artificial intelligence", "business administration",
        "commerce", "management", "design", "mathematics",
    ]

    # Section headers to check for completeness
    EXPECTED_SECTIONS = [
        "education", "experience", "skills", "projects",
        "summary", "objective", "contact",
    ]

    def __init__(self):
        self._flat_skills = set()
        for category_skills in self.SKILL_DATABASE.values():
            self._flat_skills.update(skill.lower() for skill in category_skills)

    def extract_skills(self, text: str) -> dict:
        """Extract skills, education, and experience from resume text."""
        text_lower = text.lower()
        lines = text.split("\n")

        # Extract skills
        found_skills = []
        for skill in self._flat_skills:
            # Word boundary match to avoid partial matches
            pattern = r'\b' + re.escape(skill) + r'\b'
            if re.search(pattern, text_lower):
                found_skills.append(skill.title() if len(skill) > 3 else skill.upper())

        # Extract education (strip emails/URLs so gmail.com / github.com never match B.COM)
        education = []
        for i, line in enumerate(lines):
            line_lower = re.sub(r"\S+@\S+|https?://\S+", " ", line.lower()).strip()
            for pattern in self.EDUCATION_PATTERNS:
                m = re.search(pattern, line_lower)
                if m:
                    edu_text = " ".join(lines[max(0, i-1):min(len(lines), i+3)])
                    education.append({
                        "text": edu_text.strip(),
                        "degree": m.group(0).upper(),
                    })
                    break

        # Extract experience (look for job title patterns)
        experience = []
        experience_patterns = [
            r"(?:intern|developer|engineer|analyst|designer|manager|lead|consultant|coordinator|associate|executive|officer|specialist|administrator)",
        ]
        for i, line in enumerate(lines):
            line_lower = line.lower().strip()
            for pattern in experience_patterns:
                if re.search(pattern, line_lower) and len(line.strip()) > 10:
                    exp_text = " ".join(lines[max(0, i):min(len(lines), i+2)])
                    experience.append({"text": exp_text.strip()})
                    break

        return {
            "skills": list(set(found_skills)),
            "education": education[:5],  # Cap at 5 entries
            "experience": experience[:10],  # Cap at 10 entries
            "parsed_text": text,
        }

    def analyze(self, resume_text: str, resume_skills: list,
                job_description: str, required_skills: list,
                preferred_skills: list, job_title: str) -> dict:
        """
        Analyze resume against job description.
        ATS Score = Keyword Match (40%) + Section Score (30%) + Skills Match (30%)
        """
        resume_lower = resume_text.lower()
        job_lower = job_description.lower()

        # 1. Skills Match Score (40%)
        resume_skills_lower = {s.lower() for s in resume_skills}
        required_lower = {s.lower() for s in required_skills}
        preferred_lower = {s.lower() for s in preferred_skills}

        # Also extract skills from resume text directly
        for skill in self._flat_skills:
            pattern = r'\b' + re.escape(skill) + r'\b'
            if re.search(pattern, resume_lower):
                resume_skills_lower.add(skill)

        matching_required = resume_skills_lower & required_lower
        matching_preferred = resume_skills_lower & preferred_lower
        missing_required = required_lower - resume_skills_lower
        missing_preferred = preferred_lower - resume_skills_lower

        if required_lower:
            required_score = len(matching_required) / len(required_lower)
        else:
            required_score = 0.5  # No requirements specified

        if preferred_lower:
            preferred_score = len(matching_preferred) / len(preferred_lower)
        else:
            preferred_score = 0.5

        skills_score = (required_score * 0.7 + preferred_score * 0.3)

        # 2. Keyword Match Score (30%)
        # Extract important words from job description
        job_words = set(re.findall(r'\b[a-z]{3,}\b', job_lower))
        stop_words = {"the", "and", "for", "with", "that", "this", "are", "will",
                      "have", "has", "not", "but", "from", "they", "you", "your",
                      "our", "can", "all", "been", "who", "was", "were", "about",
                      "more", "than", "also", "into", "other", "any"}
        job_keywords = job_words - stop_words
        resume_words = set(re.findall(r'\b[a-z]{3,}\b', resume_lower))

        if job_keywords:
            keyword_overlap = len(job_keywords & resume_words) / len(job_keywords)
        else:
            keyword_overlap = 0.5

        keyword_score = min(keyword_overlap * 1.2, 1.0)  # Slight boost, cap at 1.0

        # 3. Section Completeness Score (30%)
        sections_found = 0
        for section in self.EXPECTED_SECTIONS:
            if re.search(r'\b' + section + r'\b', resume_lower):
                sections_found += 1

        section_score = sections_found / len(self.EXPECTED_SECTIONS)

        # Final ATS Score
        ats_score = round(
            skills_score * 0.40 +
            keyword_score * 0.30 +
            section_score * 0.30,
            2,
        )

        # Generate recommendations
        recommendations = []
        if missing_required:
            top_missing = list(missing_required)[:5]
            recommendations.append(
                f"Add these required skills to your resume: {', '.join(s.title() for s in top_missing)}"
            )
        if missing_preferred:
            top_missing = list(missing_preferred)[:3]
            recommendations.append(
                f"Consider adding preferred skills: {', '.join(s.title() for s in top_missing)}"
            )
        if section_score < 0.7:
            missing_sections = [s for s in self.EXPECTED_SECTIONS
                              if not re.search(r'\b' + s + r'\b', resume_lower)]
            recommendations.append(
                f"Add missing sections: {', '.join(s.title() for s in missing_sections[:3])}"
            )
        if keyword_score < 0.5:
            recommendations.append(
                "Your resume doesn't use enough keywords from the job description. "
                "Try to naturally incorporate relevant terms."
            )
        if ats_score >= 0.8:
            recommendations.append("Great match! Your resume is well-aligned with this job.")
        elif ats_score >= 0.6:
            recommendations.append("Good match. A few improvements could strengthen your application.")
        else:
            recommendations.append(
                "This job may not be the best fit based on your current resume. "
                "Consider upskilling or tailoring your resume."
            )

        all_matching = list({s.title() for s in (matching_required | matching_preferred)})
        all_missing = list({s.title() for s in (missing_required | missing_preferred)})

        return {
            "ats_score": ats_score,
            "matching_skills": all_matching,
            "missing_skills": all_missing,
            "recommendations": recommendations,
            "section_scores": {
                "skills_match": round(skills_score, 2),
                "keyword_match": round(keyword_score, 2),
                "section_completeness": round(section_score, 2),
            },
        }


def get_resume_provider() -> ResumeProvider:
    """Factory function for resume analysis provider."""
    import os
    provider_name = os.environ.get("AI_PROVIDER", "offline").lower()

    providers = {
        "offline": OfflineResumeProvider,
    }

    provider_class = providers.get(provider_name, OfflineResumeProvider)
    return provider_class()
