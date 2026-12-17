"""
Hill Talks — Jobs API
Phase 2: Job listings, search, applications.
"""

from uuid import UUID
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, and_, desc

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.job import Job, JobApplication, JobType, JobCategory, ApplicationStatus
from app.schemas.job import (
    JobCreate, JobUpdate, JobResponse, JobListResponse,
    ApplicationCreate, ApplicationResponse, ApplicationStatusUpdate,
)

router = APIRouter(prefix="/jobs", tags=["Jobs"])


# ---- Helpers ----

def job_to_response(job: Job, ats_score=None, matching_skills=None) -> JobResponse:
    """Convert Job model to response schema."""
    employer_username = None
    employer_display_name = None

    # Safely access relationship — may not be loaded in async context
    try:
        if job.employer:
            employer_username = job.employer.username
            if hasattr(job.employer, "profile") and job.employer.profile:
                employer_display_name = job.employer.profile.display_name
    except Exception:
        pass  # Relationship not eagerly loaded

    return JobResponse(
        id=job.id,
        employer_id=job.employer_id,
        employer_username=employer_username,
        employer_display_name=employer_display_name,
        title=job.title,
        company=job.company,
        description=job.description,
        location=job.location,
        job_type=job.job_type.value if hasattr(job.job_type, "value") else str(job.job_type),
        category=job.category.value if hasattr(job.category, "value") else str(job.category),
        salary_min=job.salary_min,
        salary_max=job.salary_max,
        required_skills=job.required_skills or [],
        preferred_skills=job.preferred_skills or [],
        experience_min_years=job.experience_min_years or 0,
        campus=job.campus,
        application_url=job.application_url,
        deadline=job.deadline,
        is_active=job.is_active,
        is_remote=job.is_remote,
        views_count=job.views_count or 0,
        applications_count=job.applications_count or 0,
        created_at=job.created_at,
        ats_score=ats_score,
        matching_skills=matching_skills,
    )


# ---- CRUD ----

@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    data: JobCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a new job listing. Any authenticated user can post jobs."""
    job = Job(
        employer_id=current_user.id,
        title=data.title,
        company=data.company,
        description=data.description,
        location=data.location,
        job_type=data.job_type,
        category=data.category,
        salary_min=data.salary_min,
        salary_max=data.salary_max,
        required_skills=data.required_skills,
        preferred_skills=data.preferred_skills,
        experience_min_years=data.experience_min_years,
        campus=data.campus,
        application_url=data.application_url,
        deadline=data.deadline,
        is_remote=data.is_remote,
    )
    db.add(job)
    await db.flush()
    await db.refresh(job)
    return job_to_response(job)


@router.get("", response_model=JobListResponse)
async def list_jobs(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=50),
    search: Optional[str] = None,
    job_type: Optional[str] = None,
    category: Optional[str] = None,
    campus: Optional[str] = None,
    is_remote: Optional[bool] = None,
    min_salary: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
):
    """List jobs with search and filters."""
    query = select(Job).where(Job.is_active == True)

    # Search
    if search:
        search_term = f"%{search}%"
        query = query.where(
            or_(
                Job.title.ilike(search_term),
                Job.company.ilike(search_term),
                Job.description.ilike(search_term),
                Job.location.ilike(search_term),
            )
        )

    # Filters
    if job_type:
        query = query.where(Job.job_type == job_type)
    if category:
        query = query.where(Job.category == category)
    if campus:
        query = query.where(or_(Job.campus == campus, Job.campus == None))
    if is_remote is not None:
        query = query.where(Job.is_remote == is_remote)
    if min_salary:
        query = query.where(Job.salary_max >= min_salary)

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Paginate and order
    offset = (page - 1) * limit
    query = query.order_by(desc(Job.created_at)).offset(offset).limit(limit)
    result = await db.execute(query)
    jobs = result.scalars().all()

    return JobListResponse(
        jobs=[job_to_response(j) for j in jobs],
        total=total,
        page=page,
        has_more=(offset + limit) < total,
    )


@router.get("/my-listings", response_model=JobListResponse)
async def my_listings(
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get jobs posted by the current user."""
    offset = (page - 1) * 20
    query = select(Job).where(Job.employer_id == current_user.id).order_by(desc(Job.created_at)).offset(offset).limit(20)
    result = await db.execute(query)
    jobs = result.scalars().all()

    count_result = await db.execute(select(func.count()).where(Job.employer_id == current_user.id))
    total = count_result.scalar() or 0

    return JobListResponse(jobs=[job_to_response(j) for j in jobs], total=total, page=page, has_more=(offset + 20) < total)


@router.get("/my-applications")
async def my_applications(
    page: int = Query(1, ge=1),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get current user's job applications."""
    offset = (page - 1) * 20
    query = (
        select(JobApplication)
        .where(JobApplication.user_id == current_user.id)
        .order_by(desc(JobApplication.applied_at))
        .offset(offset).limit(20)
    )
    result = await db.execute(query)
    applications = result.scalars().all()

    app_responses = []
    for app in applications:
        # Load associated job info
        job_result = await db.execute(select(Job).where(Job.id == app.job_id))
        job = job_result.scalar_one_or_none()
        app_responses.append(ApplicationResponse(
            id=app.id,
            job_id=app.job_id,
            job_title=job.title if job else None,
            company=job.company if job else None,
            user_id=app.user_id,
            resume_id=app.resume_id,
            cover_letter=app.cover_letter,
            status=app.status.value if hasattr(app.status, "value") else app.status,
            ats_score=app.ats_score,
            applied_at=app.applied_at,
        ))

    count_result = await db.execute(select(func.count()).where(JobApplication.user_id == current_user.id))
    total = count_result.scalar() or 0

    return {"applications": app_responses, "total": total, "page": page}


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a single job by ID."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    # Increment views
    job.views_count = (job.views_count or 0) + 1
    await db.flush()

    return job_to_response(job)


@router.put("/{job_id}", response_model=JobResponse)
async def update_job(
    job_id: UUID,
    data: JobUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update a job listing. Owner or admin only."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    user_role = current_user.role.value if hasattr(current_user.role, "value") else current_user.role
    if job.employer_id != current_user.id and user_role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(job, key, value)

    await db.flush()
    await db.refresh(job)
    return job_to_response(job)


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_job(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a job listing. Owner or admin only."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    user_role = current_user.role.value if hasattr(current_user.role, "value") else current_user.role
    if job.employer_id != current_user.id and user_role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    await db.delete(job)


# ---- Applications ----

@router.post("/{job_id}/apply", response_model=ApplicationResponse)
async def apply_to_job(
    job_id: UUID,
    data: ApplicationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Apply to a job listing."""
    # Check job exists and is active
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job or not job.is_active:
        raise HTTPException(status_code=404, detail="Job not found or inactive")

    # Check for duplicate application
    existing = await db.execute(
        select(JobApplication).where(
            and_(JobApplication.job_id == job_id, JobApplication.user_id == current_user.id)
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Already applied to this job")

    application = JobApplication(
        job_id=job_id,
        user_id=current_user.id,
        resume_id=data.resume_id,
        cover_letter=data.cover_letter,
    )
    db.add(application)

    # Increment application count
    job.applications_count = (job.applications_count or 0) + 1

    await db.flush()
    await db.refresh(application)

    return ApplicationResponse(
        id=application.id,
        job_id=application.job_id,
        job_title=job.title,
        company=job.company,
        user_id=application.user_id,
        resume_id=application.resume_id,
        cover_letter=application.cover_letter,
        status="applied",
        ats_score=application.ats_score,
        applied_at=application.applied_at,
    )


@router.get("/{job_id}/applications")
async def list_job_applications(
    job_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List applications for a job. Owner or admin only."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    user_role = current_user.role.value if hasattr(current_user.role, "value") else current_user.role
    if job.employer_id != current_user.id and user_role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    apps_result = await db.execute(
        select(JobApplication).where(JobApplication.job_id == job_id).order_by(desc(JobApplication.applied_at))
    )
    applications = apps_result.scalars().all()

    app_responses = []
    for app in applications:
        user_result = await db.execute(select(User).where(User.id == app.user_id))
        user = user_result.scalar_one_or_none()
        app_responses.append(ApplicationResponse(
            id=app.id,
            job_id=app.job_id,
            job_title=job.title,
            company=job.company,
            user_id=app.user_id,
            username=user.username if user else None,
            resume_id=app.resume_id,
            cover_letter=app.cover_letter,
            status=app.status.value if hasattr(app.status, "value") else app.status,
            ats_score=app.ats_score,
            applied_at=app.applied_at,
        ))

    return {"applications": app_responses, "total": len(app_responses)}


@router.patch("/{job_id}/applications/{app_id}")
async def update_application_status(
    job_id: UUID,
    app_id: UUID,
    data: ApplicationStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Update application status. Job owner or admin only."""
    result = await db.execute(select(Job).where(Job.id == job_id))
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    user_role = current_user.role.value if hasattr(current_user.role, "value") else current_user.role
    if job.employer_id != current_user.id and user_role != "admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    app_result = await db.execute(select(JobApplication).where(JobApplication.id == app_id))
    application = app_result.scalar_one_or_none()
    if not application:
        raise HTTPException(status_code=404, detail="Application not found")

    application.status = data.status
    if data.notes:
        application.notes = data.notes

    await db.flush()
    return {"status": "updated", "new_status": data.status}
