from __future__ import annotations

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing_extensions import Literal


FolderType = Literal["uploaded", "quick_notes", "archive", "custom"]
FolderRole = Literal["admin", "editor", "viewer"]


class FolderBase(BaseModel):
    """Base schema for Folder with validation for the `name` field."""

    name: str = Field(..., max_length=100)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not isinstance(v, str):
            return v
        return v.strip()

    @field_validator("name")
    @classmethod
    def _validate_non_empty(cls, v: str) -> str:
        if not v:
            raise ValueError("Folder name must not be empty or whitespace")
        if len(v) > 100:
            raise ValueError("Folder name must be at most 100 characters")
        return v


class FolderCreate(FolderBase):
    """Schema used when creating a new folder."""


class FolderUpdate(BaseModel):
    """Schema for partial updates to a folder."""

    name: Optional[str] = Field(None, max_length=100)

    model_config = ConfigDict(from_attributes=True)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not isinstance(v, str):
            return v
        return v.strip()

    @field_validator("name")
    @classmethod
    def _validate_non_empty(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return v
        if not v:
            raise ValueError("Folder name must not be empty or whitespace")
        if len(v) > 100:
            raise ValueError("Folder name must be at most 100 characters")
        return v


class FolderInDB(BaseModel):
    id: UUID
    profile_id: UUID
    name: str
    folder_type: FolderType
    is_system_folder: bool = False
    document_count: int = 0
    current_user_role: FolderRole = "admin"
    is_shared: bool = False
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FolderOut(FolderInDB):
    """Response schema for folder resources."""


class FolderMemberOut(BaseModel):
    id: UUID
    folder_id: UUID
    profile_id: UUID
    email: str
    name: Optional[str] = None
    role: FolderRole
    is_owner: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FolderMemberRoleUpdate(BaseModel):
    role: FolderRole


class FolderInviteCreate(BaseModel):
    role: FolderRole = "viewer"
    invited_email: Optional[str] = Field(None, max_length=320)
    expires_in_days: int = Field(7, ge=1, le=90)

    @field_validator("invited_email", mode="before")
    @classmethod
    def _clean_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not isinstance(v, str):
            return v
        cleaned = v.strip().lower()
        return cleaned or None


class FolderInviteOut(BaseModel):
    id: UUID
    folder_id: UUID
    invite_code: str
    invited_email: Optional[str] = None
    role: FolderRole
    expires_at: Optional[datetime] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FolderInviteResult(BaseModel):
    """Returned when creating an invite: either added directly or created an invite link."""

    status: Literal["member_added", "invite_created"]
    invite: Optional[FolderInviteOut] = None
    member: Optional[FolderMemberOut] = None


__all__ = [
    "FolderBase",
    "FolderCreate",
    "FolderUpdate",
    "FolderInDB",
    "FolderOut",
    "FolderType",
    "FolderRole",
    "FolderMemberOut",
    "FolderMemberRoleUpdate",
    "FolderInviteCreate",
    "FolderInviteOut",
    "FolderInviteResult",
]
