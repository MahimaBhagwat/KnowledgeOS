from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.documents.models import Document
from app.folders import schemas
from app.folders.models import Folder, FolderInvite, FolderMember
from app.users.models import Profile

ROLE_LEVELS: Dict[str, int] = {
    "viewer": 1,
    "editor": 2,
    "admin": 3,
}


class FolderRepository:
    """Repository for Folder, FolderMember, and FolderInvite persistence."""

    @staticmethod
    async def create(
        session: AsyncSession,
        *,
        folder_data: schemas.FolderCreate,
        profile_id: UUID,
        folder_type: Optional[schemas.FolderType] = None,
        is_system_folder: bool = False,
        commit: bool = True,
    ) -> Folder:
        data = folder_data.model_dump()
        orm_kwargs = {
            "profile_id": profile_id,
            "name": data.get("name"),
            "is_system_folder": is_system_folder,
        }
        if hasattr(Folder, "folder_type") and folder_type is not None:
            orm_kwargs["folder_type"] = folder_type

        folder = Folder(**orm_kwargs)
        session.add(folder)
        if commit:
            await session.commit()
            await session.refresh(folder)
        folder.current_user_role = "admin"
        folder.is_shared = False
        return folder

    @staticmethod
    async def get_user_role(
        session: AsyncSession, folder_id: UUID, profile_id: UUID
    ) -> Optional[str]:
        """Return effective role ('admin', 'editor', 'viewer') or None if no access."""
        folder_stmt = select(Folder.profile_id).where(Folder.id == folder_id)
        folder_res = await session.execute(folder_stmt)
        owner_id = folder_res.scalar_one_or_none()
        if owner_id is None:
            return None
        if owner_id == profile_id:
            return "admin"

        member_stmt = select(FolderMember.role).where(
            FolderMember.folder_id == folder_id,
            FolderMember.profile_id == profile_id,
        )
        member_res = await session.execute(member_stmt)
        return member_res.scalar_one_or_none()

    @staticmethod
    async def get_accessible_folder_ids(
        session: AsyncSession,
        profile_id: UUID,
        min_role: str = "viewer",
    ) -> List[UUID]:
        """Return all folder IDs where profile_id is owner or member with >= min_role."""
        min_level = ROLE_LEVELS.get(min_role, 1)
        allowed_roles = [r for r, lvl in ROLE_LEVELS.items() if lvl >= min_level]

        owned_stmt = select(Folder.id).where(Folder.profile_id == profile_id)
        shared_stmt = select(FolderMember.folder_id).where(
            FolderMember.profile_id == profile_id,
            FolderMember.role.in_(allowed_roles),
        )
        owned_res = await session.execute(owned_stmt)
        shared_res = await session.execute(shared_stmt)

        folder_ids = set(owned_res.scalars().all())
        folder_ids.update(shared_res.scalars().all())
        return list(folder_ids)

    @staticmethod
    async def get_by_id(
        session: AsyncSession, folder_id: UUID, profile_id: UUID
    ) -> Optional[Folder]:
        """Retrieve a folder by id if owned by or shared with profile_id."""
        role = await FolderRepository.get_user_role(session, folder_id, profile_id)
        if role is None:
            return None

        stmt = (
            select(
                Folder,
                func.count(func.distinct(Document.id)).label("document_count"),
                func.count(func.distinct(FolderMember.id)).label("member_count"),
            )
            .outerjoin(
                Document,
                (Document.folder_id == Folder.id) & (Document.is_deleted.is_(False)),
            )
            .outerjoin(FolderMember, FolderMember.folder_id == Folder.id)
            .where(Folder.id == folder_id)
            .group_by(Folder.id)
        )
        result = await session.execute(stmt)
        row = result.first()
        if row is None:
            return None

        folder, count, member_count = row
        folder.document_count = count
        folder.current_user_role = role
        folder.is_shared = member_count > 0 or folder.profile_id != profile_id
        return folder

    @staticmethod
    async def get_user_folders(session: AsyncSession, profile_id: UUID) -> List[Folder]:
        """Return all folders owned by or shared with profile_id."""
        member_sub = (
            select(FolderMember.folder_id, FolderMember.role)
            .where(FolderMember.profile_id == profile_id)
            .subquery()
        )
        shared_counts_sub = (
            select(
                FolderMember.folder_id,
                func.count(FolderMember.id).label("member_count"),
            )
            .group_by(FolderMember.folder_id)
            .subquery()
        )

        stmt = (
            select(
                Folder,
                func.count(func.distinct(Document.id)).label("document_count"),
                member_sub.c.role.label("member_role"),
                func.coalesce(shared_counts_sub.c.member_count, 0).label("member_count"),
            )
            .outerjoin(
                Document,
                (Document.folder_id == Folder.id) & (Document.is_deleted.is_(False)),
            )
            .outerjoin(member_sub, member_sub.c.folder_id == Folder.id)
            .outerjoin(shared_counts_sub, shared_counts_sub.c.folder_id == Folder.id)
            .where(
                or_(
                    Folder.profile_id == profile_id,
                    member_sub.c.role.is_not(None),
                )
            )
            .group_by(Folder.id, member_sub.c.role, shared_counts_sub.c.member_count)
            .order_by(Folder.name)
        )
        result = await session.execute(stmt)

        folders: List[Folder] = []
        for folder, count, member_role, member_count in result.tuples():
            folder.document_count = count
            if folder.profile_id == profile_id:
                folder.current_user_role = "admin"
            else:
                folder.current_user_role = member_role or "viewer"
            folder.is_shared = (member_count or 0) > 0 or folder.profile_id != profile_id
            folders.append(folder)

        return folders

    @staticmethod
    async def get_system_folder_by_type(
        session: AsyncSession, profile_id: UUID, folder_type: schemas.FolderType
    ) -> Optional[Folder]:
        if hasattr(Folder, "folder_type"):
            stmt = select(Folder).where(
                Folder.profile_id == profile_id,
                Folder.folder_type == folder_type,
                Folder.is_system_folder == True,
            )
        else:
            stmt = select(Folder).where(
                Folder.profile_id == profile_id,
                Folder.is_system_folder == True,
                Folder.name == folder_type,
            )
        result = await session.execute(stmt)
        return result.scalars().first()

    @staticmethod
    async def update(session, folder_entity, update_data, commit=True):
        for key, value in update_data.model_dump(exclude_unset=True).items():
            setattr(folder_entity, key, value)
        session.add(folder_entity)
        if commit:
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A folder with this name already exists.",
                )
            await session.refresh(folder_entity)
        return folder_entity

    @staticmethod
    async def delete(
        session: AsyncSession, folder_entity: Folder, *, commit: bool = True
    ) -> None:
        await session.delete(folder_entity)
        if commit:
            await session.commit()

    @staticmethod
    async def list_members(
        session: AsyncSession, folder: Folder
    ) -> List[schemas.FolderMemberOut]:
        """List the folder owner and all shared members with profile info."""
        members: List[schemas.FolderMemberOut] = []

        owner_res = await session.execute(
            select(Profile).where(Profile.id == folder.profile_id)
        )
        owner = owner_res.scalar_one_or_none()
        if owner is not None:
            members.append(
                schemas.FolderMemberOut(
                    id=owner.id,
                    folder_id=folder.id,
                    profile_id=owner.id,
                    email=owner.email,
                    name=owner.name,
                    role="admin",
                    is_owner=True,
                    created_at=folder.created_at,
                )
            )

        stmt = (
            select(FolderMember, Profile)
            .join(Profile, FolderMember.profile_id == Profile.id)
            .where(FolderMember.folder_id == folder.id)
            .order_by(FolderMember.created_at.asc())
        )
        res = await session.execute(stmt)
        for member, profile in res.tuples():
            if profile.id == folder.profile_id:
                continue
            members.append(
                schemas.FolderMemberOut(
                    id=member.id,
                    folder_id=member.folder_id,
                    profile_id=member.profile_id,
                    email=profile.email,
                    name=profile.name,
                    role=member.role,  # type: ignore[arg-type]
                    is_owner=False,
                    created_at=member.created_at,
                )
            )
        return members

    @staticmethod
    async def add_or_update_member(
        session: AsyncSession,
        folder_id: UUID,
        profile_id: UUID,
        role: str,
    ) -> FolderMember:
        stmt = select(FolderMember).where(
            FolderMember.folder_id == folder_id,
            FolderMember.profile_id == profile_id,
        )
        res = await session.execute(stmt)
        member = res.scalar_one_or_none()
        if member is None:
            member = FolderMember(folder_id=folder_id, profile_id=profile_id, role=role)
            session.add(member)
        else:
            member.role = role
        await session.commit()
        await session.refresh(member)
        return member

    @staticmethod
    async def remove_member(
        session: AsyncSession, folder_id: UUID, profile_id: UUID
    ) -> bool:
        stmt = delete(FolderMember).where(
            FolderMember.folder_id == folder_id,
            FolderMember.profile_id == profile_id,
        )
        res = await session.execute(stmt)
        await session.commit()
        return (res.rowcount or 0) > 0

    @staticmethod
    async def create_invite(
        session: AsyncSession,
        folder_id: UUID,
        created_by: UUID,
        role: str,
        invited_email: Optional[str] = None,
        expires_in_days: int = 7,
    ) -> FolderInvite:
        invite_code = secrets.token_urlsafe(8)
        expires_at = datetime.now(timezone.utc) + timedelta(days=expires_in_days)
        invite = FolderInvite(
            folder_id=folder_id,
            created_by=created_by,
            invite_code=invite_code,
            invited_email=invited_email,
            role=role,
            expires_at=expires_at,
        )
        session.add(invite)
        await session.commit()
        await session.refresh(invite)
        return invite

    @staticmethod
    async def list_invites(
        session: AsyncSession, folder_id: UUID
    ) -> List[FolderInvite]:
        stmt = (
            select(FolderInvite)
            .where(FolderInvite.folder_id == folder_id)
            .order_by(FolderInvite.created_at.desc())
        )
        res = await session.execute(stmt)
        return list(res.scalars().all())

    @staticmethod
    async def get_invite_by_code(
        session: AsyncSession, invite_code: str
    ) -> Optional[FolderInvite]:
        stmt = select(FolderInvite).where(FolderInvite.invite_code == invite_code)
        res = await session.execute(stmt)
        return res.scalar_one_or_none()

    @staticmethod
    async def delete_invite(
        session: AsyncSession, folder_id: UUID, invite_id: UUID
    ) -> bool:
        stmt = delete(FolderInvite).where(
            FolderInvite.id == invite_id,
            FolderInvite.folder_id == folder_id,
        )
        res = await session.execute(stmt)
        await session.commit()
        return (res.rowcount or 0) > 0


__all__ = ["FolderRepository", "ROLE_LEVELS"]
