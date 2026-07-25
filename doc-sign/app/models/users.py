import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, Column, DateTime, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from app.database.base import Base


class User(Base):
    __tablename__ = "users"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, index=True)
    # Sprint 6: organization membership
    organization_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    # Sprint 6: split name into first + last; keep name for backward compat
    name = Column(String(255), nullable=True)
    first_name = Column(String(128), nullable=True)
    last_name = Column(String(128), nullable=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    # Sprint 6: auth
    password_hash = Column(String(128), nullable=True)
    avatar_url = Column(String(512), nullable=True)
    status = Column(String(20), nullable=False, default="ACTIVE", server_default="ACTIVE")
    email_verified = Column(Boolean, nullable=False, default=False, server_default="false")
    last_login_at = Column(DateTime(timezone=True), nullable=True)
    failed_login_attempts = Column(Integer, nullable=False, default=0, server_default="0")
    # Audit
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
