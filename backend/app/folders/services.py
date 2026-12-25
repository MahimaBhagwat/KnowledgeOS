from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.folders import schemas
from app.folders.models import Folder
from app.folders.repositories import ROLE_LEVELS, FolderRepository
from app.users.models import Profile


class FolderService:
    """Orchestrates folder business logic, lifecycle rules, and RBAC sharing."""

    SYSTEM_FOLDERS = [
        ("uploaded", "Uploaded"),
    ]

    @staticmethod
    async def require_folder_role(
        session: AsyncSession,
        folder_id: UUID,
        profile_id: UUID,
        min_role: schemas.FolderRole = "viewer",
    ) -> Tuple[Folder, str]:
        """Verify the user has at least `min_role` on `folder_id`.

        Raises 404 if the folder does not exist or the user has no access,
        and 403 if the user is a member with insufficient permissions.
        """
        folder = await FolderRepository.get_by_id(session, folder_id, profile_id)
        if folder is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Folder not found",
            )

        user_role = folder.current_user_role or "viewer"
        if ROLE_LEVELS.get(user_role, 0) < ROLE_LEVELS.get(min_role, 1):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires '{min_role}' permission on this folder.",
            )
        return folder, user_role

    @staticmethod
    async def create_default_system_folders(
        session: AsyncSession,
        profile_id: UUID,
        commit: bool = True,
    ) -> List[Folder]:
        created: List[Folder] = []
        try:
            for folder_type, display_name in FolderService.SYSTEM_FOLDERS:
                folder_data = schemas.FolderCreate(name=display_name)
                folder = await FolderRepository.create(
                    session,
                    folder_data=folder_data,
                    profile_id=profile_id,
                    folder_type=folder_type,
                    is_system_folder=True,
                    commit=False,
                )
                created.append(folder)

            if commit:
                await session.commit()
                for folder in created:
                    await session.refresh(folder)

            return created
        except Exception:
            await session.rollback()
            raise

    @staticmethod
    async def create_custom_folder(
        session: AsyncSession, folder_data: schemas.FolderCreate, profile_id: UUID
    ) -> Folder:
        return await FolderRepository.create(
            session,
            folder_data=folder_data,
            profile_id=profile_id,
            folder_type="custom",
            is_system_folder=False,
            commit=True,
        )

    @staticmethod
    async def update_folder(
        session: AsyncSession, folder_entity: Folder, update_data: schemas.FolderUpdate
    ) -> Folder:
        if folder_entity.is_system_folder:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="System folders cannot be modified",
            )
        return await FolderRepository.update(
            session, folder_entity, update_data=update_data, commit=True
        )

    @staticmethod
    async def delete_folder(session: AsyncSession, folder_entity: Folder) -> None:
        if folder_entity.is_system_folder:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="System folders cannot be deleted",
            )
        await FolderRepository.delete(session, folder_entity, commit=True)

    @staticmethod
    async def list_members(
        session: AsyncSession, folder_id: UUID, profile_id: UUID
    ) -> List[schemas.FolderMemberOut]:
        folder, _ = await FolderService.require_folder_role(
            session, folder_id, profile_id, min_role="viewer"
        )
        return await FolderRepository.list_members(session, folder)

    @staticmethod
    async def update_member_role(
        session: AsyncSession,
        folder_id: UUID,
        actor_profile_id: UUID,
        target_profile_id: UUID,
        role: schemas.FolderRole,
    ) -> schemas.FolderMemberOut:
        folder, _ = await FolderService.require_folder_role(
            session, folder_id, actor_profile_id, min_role="admin"
        )
        if target_profile_id == folder.profile_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot change the folder owner's role.",
            )

        await FolderRepository.add_or_update_member(
            session, folder_id, target_profile_id, role
        )
        members = await FolderRepository.list_members(session, folder)
        for m in members:
            if m.profile_id == target_profile_id:
                return m
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    @staticmethod
    async def remove_member(
        session: AsyncSession,
        folder_id: UUID,
        actor_profile_id: UUID,
        target_profile_id: UUID,
    ) -> None:
        folder, _ = await FolderService.require_folder_role(
            session, folder_id, actor_profile_id, min_role="viewer"
        )
        if target_profile_id == folder.profile_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot remove the folder owner.",
            )
        if actor_profile_id != target_profile_id:
            await FolderService.require_folder_role(
                session, folder_id, actor_profile_id, min_role="admin"
            )

        removed = await FolderRepository.remove_member(
            session, folder_id, target_profile_id
        )
        if not removed:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found")

    @staticmethod
    async def create_invite(
        session: AsyncSession,
        folder_id: UUID,
        actor_profile_id: UUID,
        payload: schemas.FolderInviteCreate,
    ) -> schemas.FolderInviteResult:
        folder, _ = await FolderService.require_folder_role(
            session, folder_id, actor_profile_id, min_role="admin"
        )
        if folder.is_system_folder:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="System folders cannot be shared.",
            )

        if payload.invited_email:
            profile_res = await session.execute(
                select(Profile).where(func.lower(Profile.email) == payload.invited_email.lower())
            )
            existing_profile = profile_res.scalar_one_or_none()
            if existing_profile is not None:
                if existing_profile.id == folder.profile_id:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="User is already the folder owner.",
                    )
                await FolderRepository.add_or_update_member(
                    session, folder_id, existing_profile.id, payload.role
                )
                members = await FolderRepository.list_members(session, folder)
                member_out = next(
                    (m for m in members if m.profile_id == existing_profile.id), None
                )
                return schemas.FolderInviteResult(
                    status="member_added",
                    member=member_out,
                )

        invite = await FolderRepository.create_invite(
            session=session,
            folder_id=folder_id,
            created_by=actor_profile_id,
            role=payload.role,
            invited_email=payload.invited_email,
            expires_in_days=payload.expires_in_days,
        )
        return schemas.FolderInviteResult(
            status="invite_created",
            invite=schemas.FolderInviteOut.model_validate(invite),
        )

    @staticmethod
    async def list_invites(
        session: AsyncSession, folder_id: UUID, actor_profile_id: UUID
    ) -> List[schemas.FolderInviteOut]:
        await FolderService.require_folder_role(
            session, folder_id, actor_profile_id, min_role="admin"
        )
        invites = await FolderRepository.list_invites(session, folder_id)
        return [schemas.FolderInviteOut.model_validate(i) for i in invites]

    @staticmethod
    async def delete_invite(
        session: AsyncSession, folder_id: UUID, invite_id: UUID, actor_profile_id: UUID
    ) -> None:
        await FolderService.require_folder_role(
            session, folder_id, actor_profile_id, min_role="admin"
        )
        deleted = await FolderRepository.delete_invite(session, folder_id, invite_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Invite not found")

    @staticmethod
    async def join_via_invite(
        session: AsyncSession,
        invite_code: str,
        profile_id: UUID,
        user_email: str,
    ) -> Folder:
        invite = await FolderRepository.get_invite_by_code(session, invite_code.strip())
        if invite is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invite code not found or invalid.",
            )

        if invite.expires_at is not None:
            expires_at = invite.expires_at
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)
            if expires_at < datetime.now(timezone.utc):
                raise HTTPException(
                    status_code=status.HTTP_410_GONE,
                    detail="This invite link has expired.",
                )

        if invite.invited_email and invite.invited_email.lower() != user_email.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invite was issued for a different email address.",
            )

        existing_role = await FolderRepository.get_user_role(
            session, invite.folder_id, profile_id
        )
        if existing_role is None:
            await FolderRepository.add_or_update_member(
                session, invite.folder_id, profile_id, invite.role
            )
        elif ROLE_LEVELS.get(invite.role, 0) > ROLE_LEVELS.get(existing_role, 0):
            await FolderRepository.add_or_update_member(
                session, invite.folder_id, profile_id, invite.role
            )

        folder = await FolderRepository.get_by_id(session, invite.folder_id, profile_id)
        if folder is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Folder no longer exists.",
            )
        return folder


__all__ = ["FolderService"]
