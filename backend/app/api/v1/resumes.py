"""
Hill Talks — Resumes API
Phase 2: Resume upload, parsing, AI analysis.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Header, Query, status, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc

from app.core.database import get_db
from app.core.security import decode_token, get_current_user
from app.core.storage import storage
from app.models.user import User, Profile
from app.models.agent import AgentConfig
from app.models.job import Resume, Job
from app.schemas.job import (
    ResumeResponse, ResumeListResponse, ATSAnalysisRequest, ATSAnalysisResponse,
)
from pydantic import BaseModel
from typing import Optional

import base64
import httpx
import os
from fastapi.responses import Response

router = APIRouter(prefix="/resumes", tags=["Resumes"])

AI_SERVICE_URL = os.environ.get("AI_SERVICE_URL", "http://ai-service:8001")


# ---- Upload & Parse ----

@router.post("", response_model=ResumeResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    title: str = Form("My Resume"),
    is_primary: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a resume (PDF or DOCX). AI service extracts skills and metadata."""
    # Validate file type
    allowed_types = {"application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=400, detail="Only PDF and DOCX files are supported")

    file_ext = "pdf" if "pdf" in file.content_type else "docx"
    file_bytes = await file.read()

    if len(file_bytes) > 10 * 1024 * 1024:  # 10MB limit
        raise HTTPException(status_code=400, detail="File size must be under 10MB")

    # Upload to S3
    file_key = storage.upload_file(
        file_data=file_bytes,
        filename=file.filename or f"resume.{file_ext}",
        folder=f"resumes/{current_user.id}",
        content_type=file.content_type,
    )
    file_url = storage.get_file_url(file_key)

    # Call AI service for text extraction and skill parsing
    extracted_skills = []
    extracted_education = []
    extracted_experience = []
    parsed_text = ""

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/extract-skills",
                json={
                    "file_url": file_url,
                    "file_base64": base64.b64encode(file_bytes).decode("utf-8"),
                    "file_type": file_ext,
                },
            )
            if resp.status_code == 200:
                ai_data = resp.json()
                extracted_skills = ai_data.get("skills", [])
                extracted_education = ai_data.get("education", [])
                extracted_experience = ai_data.get("experience", [])
                parsed_text = ai_data.get("parsed_text", "")
    except Exception:
        pass  # AI extraction is best-effort; resume is still stored

    # If setting as primary, unset other primary resumes
    if is_primary:
        existing = await db.execute(
            select(Resume).where(Resume.user_id == current_user.id, Resume.is_primary == True)
        )
        for r in existing.scalars().all():
            r.is_primary = False

    resume = Resume(
        user_id=current_user.id,
        title=title,
        file_url=file_url,
        file_type=file_ext,
        parsed_text=parsed_text,
        extracted_skills=extracted_skills,
        extracted_education=extracted_education,
        extracted_experience=extracted_experience,
        is_primary=is_primary,
    )
    db.add(resume)
    await db.flush()
    await db.refresh(resume)

    return ResumeResponse(
        id=resume.id,
        user_id=resume.user_id,
        title=resume.title,
        file_url=resume.file_url,
        file_type=resume.file_type,
        extracted_skills=resume.extracted_skills or [],
        extracted_education=resume.extracted_education or [],
        extracted_experience=resume.extracted_experience or [],
        is_primary=resume.is_primary,
        created_at=resume.created_at,
    )


@router.get("", response_model=ResumeListResponse)
async def list_resumes(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List current user's resumes."""
    result = await db.execute(
        select(Resume)
        .where(Resume.user_id == current_user.id)
        .order_by(desc(Resume.created_at))
    )
    resumes = result.scalars().all()

    return ResumeListResponse(
        resumes=[
            ResumeResponse(
                id=r.id, user_id=r.user_id, title=r.title,
                file_url=r.file_url, file_type=r.file_type,
                extracted_skills=r.extracted_skills or [],
                extracted_education=r.extracted_education or [],
                extracted_experience=r.extracted_experience or [],
                is_primary=r.is_primary, created_at=r.created_at,
            )
            for r in resumes
        ],
        total=len(resumes),
    )


@router.get("/blob/{blob_path:path}")
async def get_local_resume_blob(
    blob_path: str,
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
):
    """
    Serve stored blobs from local disk fallback when external S3 is unavailable.
    Avatars/public files are readable publicly; private user resumes require owner JWT.
    """
    clean_path = blob_path.lstrip("/")
    if ".." in clean_path:
        raise HTTPException(status_code=400, detail="Invalid file path")

    is_public_asset = clean_path.startswith("avatars/") or clean_path.startswith("public/")
    if not is_public_asset:
        raw_token = None
        if authorization and authorization.lower().startswith("bearer "):
            raw_token = authorization.split(" ", 1)[1].strip()
        elif token:
            raw_token = token.strip()
        if not raw_token:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

        payload = decode_token(raw_token)
        if payload.get("type") != "access" or not payload.get("sub"):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token")

        requester = (await db.execute(select(User).where(User.id == payload["sub"]))).scalar_one_or_none()
        if not requester or not requester.is_active:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

        req_role = requester.role.value if hasattr(requester.role, "value") else requester.role
        if req_role != "admin" and not clean_path.startswith(f"resumes/{requester.id}/"):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this file")

    data = storage.read_file(f"local:{clean_path}")
    if data is None:
        raise HTTPException(status_code=404, detail="File not found")
    media_type = "application/pdf" if clean_path.lower().endswith(".pdf") else "application/octet-stream"
    return Response(content=data, media_type=media_type)


@router.get("/{resume_id}", response_model=ResumeResponse)
async def get_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a specific resume."""
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    resume = result.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    return ResumeResponse(
        id=resume.id, user_id=resume.user_id, title=resume.title,
        file_url=resume.file_url, file_type=resume.file_type,
        extracted_skills=resume.extracted_skills or [],
        extracted_education=resume.extracted_education or [],
        extracted_experience=resume.extracted_experience or [],
        is_primary=resume.is_primary, created_at=resume.created_at,
    )


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a resume."""
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    resume = result.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    await db.delete(resume)


# ---- ATS Analysis ----

@router.post("/{resume_id}/analyze", response_model=ATSAnalysisResponse)
async def analyze_resume(
    resume_id: UUID,
    data: ATSAnalysisRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Run ATS analysis of a resume against a specific job description."""
    # Get resume
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    resume = result.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    # Get job
    job_result = await db.execute(select(Job).where(Job.id == data.job_id))
    job = job_result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Call AI service for analysis
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/analyze-resume",
                json={
                    "resume_text": resume.parsed_text or "",
                    "resume_skills": resume.extracted_skills or [],
                    "job_description": job.description,
                    "required_skills": job.required_skills or [],
                    "preferred_skills": job.preferred_skills or [],
                    "job_title": job.title,
                },
            )
            if resp.status_code == 200:
                ai_result = resp.json()

                # Cache the score
                ats_scores = resume.ats_scores or {}
                ats_scores[str(data.job_id)] = {
                    "score": ai_result.get("ats_score", 0),
                    "matching_skills": ai_result.get("matching_skills", []),
                    "missing_skills": ai_result.get("missing_skills", []),
                }
                resume.ats_scores = ats_scores
                await db.flush()

                return ATSAnalysisResponse(
                    ats_score=ai_result.get("ats_score", 0),
                    matching_skills=ai_result.get("matching_skills", []),
                    missing_skills=ai_result.get("missing_skills", []),
                    recommendations=ai_result.get("recommendations", []),
                    section_scores=ai_result.get("section_scores", {}),
                )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI service unavailable: {str(e)}")

    raise HTTPException(status_code=502, detail="AI service returned an error")


@router.get("/{resume_id}/ats-scores")
async def get_ats_scores(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get all cached ATS scores for a resume."""
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == current_user.id)
    )
    resume = result.scalar_one_or_none()
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    return {"resume_id": resume.id, "scores": resume.ats_scores or {}}


@router.patch("/{resume_id}/primary", response_model=ResumeResponse)
async def set_primary_resume(
    resume_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Set a resume as the Primary Resume used by the AI Job Form Agent."""
    all_resumes = (await db.execute(
        select(Resume).where(Resume.user_id == current_user.id)
    )).scalars().all()
    target = None
    for r in all_resumes:
        if r.id == resume_id:
            r.is_primary = True
            target = r
        else:
            r.is_primary = False
    if not target:
        raise HTTPException(status_code=404, detail="Resume not found")
    await db.flush()
    return ResumeResponse(
        id=target.id, user_id=target.user_id, title=target.title,
        file_url=target.file_url, file_type=target.file_type,
        extracted_skills=target.extracted_skills or [],
        extracted_education=target.extracted_education or [],
        extracted_experience=target.extracted_experience or [],
        is_primary=target.is_primary, created_at=target.created_at,
    )


class ResumeAuditBuildRequest(BaseModel):
    resume_id: Optional[UUID] = None
    target_role: str = ""
    job_description: str = ""
    title: str = "CampusEra ATS Resume"
    save_as_pdf: bool = False
    set_primary: bool = True


@router.post("/build-improve")
async def build_or_improve_resume(
    request: ResumeAuditBuildRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Audit resume + Job Profile against target role/JD and optionally build & save a clean ATS PDF resume."""
    from app.api.v1.agent import _build_hydrated_autofill_profile, _get_or_create_agent_config

    config = await _get_or_create_agent_config(current_user, db)
    profile = (await db.execute(select(Profile).where(Profile.user_id == current_user.id))).scalar_one_or_none()

    if request.resume_id:
        resume = (await db.execute(
            select(Resume).where(Resume.id == request.resume_id, Resume.user_id == current_user.id)
        )).scalar_one_or_none()
    else:
        resume = (await db.execute(
            select(Resume).where(Resume.user_id == current_user.id).order_by(desc(Resume.is_primary), desc(Resume.created_at))
        )).scalar_one_or_none()

    hydrated = _build_hydrated_autofill_profile(current_user, profile, resume, config)
    hydrated["email"] = config.email_address or current_user.email

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{AI_SERVICE_URL}/api/build-improve-resume",
                json={
                    "profile": hydrated,
                    "resume_text": (resume.parsed_text if resume else "") or "",
                    "current_skills": (resume.extracted_skills if resume else []) or [],
                    "target_role": request.target_role,
                    "job_description": request.job_description,
                    "render_pdf": request.save_as_pdf,
                },
            )
            ai_data = resp.json()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"AI Resume service error: {e}")

    saved_resume = None
    if request.save_as_pdf and ai_data.get("pdf_base64"):
        pdf_bytes = base64.b64decode(ai_data["pdf_base64"])
        file_key = storage.upload_file(
            file_data=pdf_bytes,
            filename=f"{(request.title or 'ats_resume').replace(' ', '_')}.pdf",
            folder=f"resumes/{current_user.id}",
            content_type="application/pdf",
        )
        file_url = storage.get_file_url(file_key)

        if request.set_primary:
            existing = (await db.execute(
                select(Resume).where(Resume.user_id == current_user.id, Resume.is_primary == True)
            )).scalars().all()
            for r in existing:
                r.is_primary = False

        parsed_text_summary = (
            f"{hydrated.get('first_name', '')} {hydrated.get('last_name', '')}\n"
            f"{request.target_role or hydrated.get('current_title', '')}\n"
            f"Summary: {ai_data.get('improved_summary', '')}\n"
            f"Skills: {', '.join(ai_data.get('skills', []))}\n"
            f"Education: {hydrated.get('university', '')} {hydrated.get('degree', '')} {hydrated.get('major', '')} CGPA {hydrated.get('cgpa', '')}"
        )
        new_res = Resume(
            user_id=current_user.id,
            title=request.title or "CampusEra ATS Resume",
            file_url=file_url,
            file_type="pdf",
            parsed_text=parsed_text_summary,
            extracted_skills=ai_data.get("skills", []),
            extracted_education=[{"degree": hydrated.get("degree", "B.Tech"), "text": f"{hydrated.get('university', '')} ({hydrated.get('graduation_year', '')})"}],
            extracted_experience=[{"text": f"{hydrated.get('current_title', '')} {hydrated.get('current_company', '')}".strip()}] if hydrated.get("current_title") else [],
            is_primary=request.set_primary,
        )
        db.add(new_res)
        await db.flush()
        await db.refresh(new_res)
        saved_resume = ResumeResponse(
            id=new_res.id, user_id=new_res.user_id, title=new_res.title,
            file_url=new_res.file_url, file_type=new_res.file_type,
            extracted_skills=new_res.extracted_skills or [],
            extracted_education=new_res.extracted_education or [],
            extracted_experience=new_res.extracted_experience or [],
            is_primary=new_res.is_primary, created_at=new_res.created_at,
        )

    # Don't bloat response if saved
    ai_data.pop("pdf_base64", None)
    return {
        **ai_data,
        "saved_resume": saved_resume,
    }
