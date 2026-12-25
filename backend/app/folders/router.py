from __future__ import annotations

from typing import Dict, List
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.logging import get_logger
from app.folders import schemas
from app.folders.repositories import FolderRepository
from app.folders.services import FolderService

logger = get_logger(__name__)

router: APIRouter = APIRouter(prefix="/folders", tags=["folders"])


@router.post("/", response_model=schemas.FolderOut, status_code=status.HTTP_201_CREATED)
async def create_folder(
    payload: schemas.FolderCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> schemas.FolderOut:
    profile_id = UUID(current_user["profile_id"])
    folder = await FolderService.create_custom_folder(db, payload, profile_id)
    return schemas.FolderOut.model_validate(folder)


@router.get("/", response_model=List[schemas.FolderOut])
async def list_folders(
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> List[schemas.FolderOut]:
    profile_id = UUID(current_user["profile_id"])
    folders = await FolderRepository.get_user_folders(db, profile_id)
    return [schemas.FolderOut.model_validate(f) for f in folders]


@router.post("/join/{invite_code}", response_model=schemas.FolderOut)
async def join_folder(
    invite_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> schemas.FolderOut:
    profile_id = UUID(current_user["profile_id"])
    user_email = current_user.get("email") or ""
    folder = await FolderService.join_via_invite(db, invite_code, profile_id, user_email)
    return schemas.FolderOut.model_validate(folder)


@router.patch("/{folder_id}", response_model=schemas.FolderOut)
async def patch_folder(
    folder_id: UUID,
    payload: schemas.FolderUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> schemas.FolderOut:
    profile_id = UUID(current_user["profile_id"])
    folder, _ = await FolderService.require_folder_role(
        db, folder_id, profile_id, min_role="admin"
    )
    updated = await FolderService.update_folder(db, folder, payload)
    return schemas.FolderOut.model_validate(updated)


@router.delete("/{folder_id}", response_class=Response, status_code=status.HTTP_204_NO_CONTENT)
async def delete_folder(
    folder_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> Response:
    profile_id = UUID(current_user["profile_id"])
    folder, _ = await FolderService.require_folder_role(
        db, folder_id, profile_id, min_role="admin"
    )
    await FolderService.delete_folder(db, folder)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{folder_id}/members", response_model=List[schemas.FolderMemberOut])
async def list_folder_members(
    folder_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> List[schemas.FolderMemberOut]:
    profile_id = UUID(current_user["profile_id"])
    return await FolderService.list_members(db, folder_id, profile_id)


@router.patch("/{folder_id}/members/{member_profile_id}", response_model=schemas.FolderMemberOut)
async def update_folder_member_role(
    folder_id: UUID,
    member_profile_id: UUID,
    payload: schemas.FolderMemberRoleUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> schemas.FolderMemberOut:
    profile_id = UUID(current_user["profile_id"])
    return await FolderService.update_member_role(
        db, folder_id, profile_id, member_profile_id, payload.role
    )


@router.delete(
    "/{folder_id}/members/{member_profile_id}",
    response_class=Response,
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_folder_member(
    folder_id: UUID,
    member_profile_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> Response:
    profile_id = UUID(current_user["profile_id"])
    await FolderService.remove_member(db, folder_id, profile_id, member_profile_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{folder_id}/invites", response_model=schemas.FolderInviteResult)
async def create_folder_invite(
    folder_id: UUID,
    payload: schemas.FolderInviteCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> schemas.FolderInviteResult:
    profile_id = UUID(current_user["profile_id"])
    return await FolderService.create_invite(db, folder_id, profile_id, payload)


@router.get("/{folder_id}/invites", response_model=List[schemas.FolderInviteOut])
async def list_folder_invites(
    folder_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> List[schemas.FolderInviteOut]:
    profile_id = UUID(current_user["profile_id"])
    return await FolderService.list_invites(db, folder_id, profile_id)


@router.delete(
    "/{folder_id}/invites/{invite_id}",
    response_class=Response,
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_folder_invite(
    folder_id: UUID,
    invite_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: Dict[str, str] = Depends(get_current_user),
) -> Response:
    profile_id = UUID(current_user["profile_id"])
    await FolderService.delete_invite(db, folder_id, invite_id, profile_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
