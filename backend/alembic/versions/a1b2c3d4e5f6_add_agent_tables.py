"""add_agent_tables

Revision ID: a1b2c3d4e5f6
Revises: 78eafde0910b
Create Date: 2026-08-10 16:12:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB


# revision identifiers
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '78eafde0910b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Agent Configs
    op.create_table(
        'agent_configs',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('user_id', UUID(as_uuid=True), sa.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True, index=True),
        sa.Column('email_address', sa.String(255), nullable=False),
        sa.Column('encrypted_password', sa.String(512), nullable=False),
        sa.Column('provider', sa.String(50), server_default='gmail'),
        sa.Column('mode', sa.String(20), server_default='smart', nullable=False),
        sa.Column('daily_limit', sa.Integer(), server_default='10'),
        sa.Column('is_active', sa.Boolean(), server_default='true'),
        sa.Column('auto_apply_delay_minutes', sa.Integer(), server_default='10'),
        sa.Column('filter_keywords', JSONB(), server_default='[]'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # Scanned Jobs
    op.create_table(
        'scanned_jobs',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('agent_config_id', UUID(as_uuid=True), sa.ForeignKey('agent_configs.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('email_subject', sa.Text(), nullable=False),
        sa.Column('sender_email', sa.String(255)),
        sa.Column('job_title', sa.String(255)),
        sa.Column('company', sa.String(255)),
        sa.Column('requirements', JSONB(), server_default='[]'),
        sa.Column('skills', JSONB(), server_default='[]'),
        sa.Column('deadline', sa.String(100)),
        sa.Column('days_until_deadline', sa.Integer()),
        sa.Column('apply_email', sa.String(255)),
        sa.Column('apply_link', sa.Text()),
        sa.Column('job_type', sa.String(50)),
        sa.Column('location', sa.String(255)),
        sa.Column('stipend', sa.String(100)),
        sa.Column('match_score', sa.Float(), server_default='0.0'),
        sa.Column('skill_score', sa.Float(), server_default='0.0'),
        sa.Column('deadline_score', sa.Float(), server_default='0.0'),
        sa.Column('matching_skills', JSONB(), server_default='[]'),
        sa.Column('status', sa.String(20), server_default='pending', nullable=False),
        sa.Column('ask_expires_at', sa.DateTime(timezone=True)),
        sa.Column('scanned_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # Agent Applications
    op.create_table(
        'agent_applications',
        sa.Column('id', UUID(as_uuid=True), primary_key=True),
        sa.Column('agent_config_id', UUID(as_uuid=True), sa.ForeignKey('agent_configs.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('scanned_job_id', UUID(as_uuid=True), sa.ForeignKey('scanned_jobs.id', ondelete='SET NULL')),
        sa.Column('job_title', sa.String(255), nullable=False),
        sa.Column('company', sa.String(255), nullable=False),
        sa.Column('applied_to_email', sa.String(255), nullable=False),
        sa.Column('cover_letter', sa.Text()),
        sa.Column('match_score', sa.Float(), server_default='0.0'),
        sa.Column('status', sa.String(20), server_default='sent'),
        sa.Column('error_message', sa.Text()),
        sa.Column('applied_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table('agent_applications')
    op.drop_table('scanned_jobs')
    op.drop_table('agent_configs')
