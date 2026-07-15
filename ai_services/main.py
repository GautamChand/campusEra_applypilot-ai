"""
Hill Talks — AI Service (Decoupled Microservice)
Provider abstraction pattern for moderation, resume analysis, and navigation.

Architecture:
- This service runs as its own container, separate from the FastAPI backend.
- The backend communicates with this service via internal REST API.
- All AI features use offline open-source models by default.
- Provider abstraction allows swapping in cloud LLMs (Gemini/OpenAI)
  later without changing the rest of the application.
"""

import os
from fastapi import FastAPI
from pydantic import BaseModel
from typing import Optional, List, Dict

from providers import get_moderation_provider

app = FastAPI(
    title="Hill Talks AI Service",
    description="Decoupled AI microservice for content moderation, resume analysis, and navigation.",
    version="1.0.0",
)


# ==============================
# Health Check
# ==============================

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "ai-service",
        "provider": os.environ.get("AI_PROVIDER", "offline"),
    }


# ==============================
# Content Moderation API
# ==============================

class ModerationRequest(BaseModel):
    text: Optional[str] = None
    image_url: Optional[str] = None


class ModerationResponse(BaseModel):
    is_safe: bool
    text_score: float = 0.0  # 0.0 (safe) to 1.0 (toxic)
    image_score: float = 0.0  # 0.0 (safe) to 1.0 (nsfw)
    flagged_categories: List[str] = []
    action: str = "approved"  # approved, rejected, flagged_for_review
    details: Dict = {}


@app.post("/api/moderate", response_model=ModerationResponse)
async def moderate_content(request: ModerationRequest):
    """
    Moderate text and/or image content.
    Returns safety scores and recommended action.
    """
    provider = get_moderation_provider()
    result = provider.moderate(text=request.text, image_url=request.image_url)
    return result


# ==============================
# Resume Analysis API (Phase 2 placeholder)
# ==============================

class ResumeAnalysisRequest(BaseModel):
    resume_text: str
    job_description: str


class ResumeAnalysisResponse(BaseModel):
    ats_score: float = 0.0
    matching_skills: List[str] = []
    missing_skills: List[str] = []
    recommendations: List[str] = []
    optimized_resume: Optional[str] = None
    cover_letter: Optional[str] = None


@app.post("/api/analyze-resume", response_model=ResumeAnalysisResponse)
async def analyze_resume(request: ResumeAnalysisRequest):
    """Analyze resume against job description (Phase 2)."""
    return ResumeAnalysisResponse(
        ats_score=0.0,
        matching_skills=[],
        missing_skills=[],
        recommendations=["Phase 2: Resume analysis coming soon"],
    )


# ==============================
# Navigation API (Phase 3 placeholder)
# ==============================

class NavigationRequest(BaseModel):
    start_node: str
    end_node: str
    accessible_only: bool = False


class NavigationResponse(BaseModel):
    path: List[str] = []
    distance: float = 0.0
    estimated_time_minutes: float = 0.0
    instructions: List[str] = []


@app.post("/api/navigate", response_model=NavigationResponse)
async def navigate(request: NavigationRequest):
    """Calculate navigation route (Phase 3)."""
    return NavigationResponse(
        path=[],
        instructions=["Phase 3: Navigation engine coming soon"],
    )
