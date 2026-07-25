"""
Organizations, Users, Roles, API Keys, and Workspace APIs.
All routes require authentication. Organization-scoping is enforced by CurrentUser.
"""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.dependencies.auth import CurrentUser, get_current_user, require_permission
from app.schemas.auth import (
    APIResponse,
    ApiKeyCreatedResponse,
    ApiKeyResponse,
    AssignRoleRequest,
    CreateApiKeyRequest,
    CreateRoleRequest,
    InvitationResponse,
    InviteUserRequest,
    OrganizationResponse,
    PermissionResponse,
    RoleResponse,
    UpdateBrandingRequest,
    UpdateRoleRequest,
    UpdateUserRequest,
    UpdateWorkspaceSettingsRequest,
    UserResponse,
    WorkspaceSettingsResponse,
)
from app.services.organization_service import OrganizationService

router = APIRouter(tags=["Organization"])
_service = OrganizationService()


# ── Organization ───────────────────────────────────────────────────────────────

@router.get(
    "/organizations/me",
    response_model=APIResponse[OrganizationResponse],
    summary="Get the current organization",
)
async def get_my_organization(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[OrganizationResponse]:
    from app.repositories.organization_repository import OrganizationRepository
    org = await OrganizationRepository().get_by_id(db, current_user.organization_id)
    return APIResponse(
        success=True, message="Organization retrieved.",
        data=OrganizationResponse.model_validate(org),
    )


# ── Users ──────────────────────────────────────────────────────────────────────

@router.get(
    "/users",
    response_model=APIResponse[list[UserResponse]],
    summary="List all users in the organization",
)
async def list_users(
    current_user: CurrentUser = Depends(require_permission("user.view")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[UserResponse]]:
    users = await _service.list_users(db, current_user.organization_id)
    return APIResponse(
        success=True, message="Users retrieved.",
        data=[UserResponse.model_validate(u) for u in users],
    )


@router.patch(
    "/users/{user_id}",
    response_model=APIResponse[UserResponse],
    summary="Update a user's profile",
)
async def update_user(
    user_id: UUID,
    body: UpdateUserRequest,
    current_user: CurrentUser = Depends(require_permission("user.manage")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[UserResponse]:
    user = await _service.update_user(db, user_id, current_user.organization_id, body)
    return APIResponse(
        success=True, message="User updated.",
        data=UserResponse.model_validate(user),
    )


@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Deactivate a user",
)
async def deactivate_user(
    user_id: UUID,
    current_user: CurrentUser = Depends(require_permission("user.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.deactivate_user(db, user_id, current_user.organization_id, current_user.user_id)


@router.post(
    "/users/invite",
    response_model=APIResponse[InvitationResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Invite a user by email",
)
async def invite_user(
    body: InviteUserRequest,
    current_user: CurrentUser = Depends(require_permission("user.invite")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[InvitationResponse]:
    inv = await _service.invite_user(db, current_user.organization_id, current_user.user_id, body)
    return APIResponse(
        success=True, message="Invitation sent.",
        data=InvitationResponse.model_validate(inv),
    )


@router.post(
    "/users/{user_id}/role",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Assign a role to a user",
)
async def assign_role_to_user(
    user_id: UUID,
    body: AssignRoleRequest,
    current_user: CurrentUser = Depends(require_permission("role.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.assign_role(
        db, user_id, current_user.organization_id, current_user.user_id, body
    )


# ── Roles ──────────────────────────────────────────────────────────────────────

@router.get(
    "/roles",
    response_model=APIResponse[list[RoleResponse]],
    summary="List all roles in the organization",
)
async def list_roles(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[RoleResponse]]:
    roles = await _service.list_roles(db, current_user.organization_id)
    return APIResponse(
        success=True, message="Roles retrieved.",
        data=[RoleResponse.model_validate(r) for r in roles],
    )


@router.post(
    "/roles",
    response_model=APIResponse[RoleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom role",
)
async def create_role(
    body: CreateRoleRequest,
    current_user: CurrentUser = Depends(require_permission("role.manage")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[RoleResponse]:
    role = await _service.create_role(db, current_user.organization_id, body)
    return APIResponse(
        success=True, message="Role created.",
        data=RoleResponse.model_validate(role),
    )


@router.patch(
    "/roles/{role_id}",
    response_model=APIResponse[RoleResponse],
    summary="Update a role and its permissions",
)
async def update_role(
    role_id: UUID,
    body: UpdateRoleRequest,
    current_user: CurrentUser = Depends(require_permission("role.manage")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[RoleResponse]:
    role = await _service.update_role(db, role_id, current_user.organization_id, body)
    return APIResponse(
        success=True, message="Role updated.",
        data=RoleResponse.model_validate(role),
    )


@router.delete(
    "/roles/{role_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a custom role",
)
async def delete_role(
    role_id: UUID,
    current_user: CurrentUser = Depends(require_permission("role.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.delete_role(db, role_id, current_user.organization_id)


@router.get(
    "/permissions",
    response_model=APIResponse[list[PermissionResponse]],
    summary="List all available platform permissions",
)
async def list_permissions(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[PermissionResponse]]:
    from app.repositories.organization_repository import OrganizationRepository
    perms = await OrganizationRepository().list_permissions(db)
    return APIResponse(
        success=True, message="Permissions retrieved.",
        data=[PermissionResponse.model_validate(p) for p in perms],
    )


# ── API Keys ───────────────────────────────────────────────────────────────────

@router.post(
    "/api-keys",
    response_model=APIResponse[ApiKeyCreatedResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create an API key — raw key shown once",
)
async def create_api_key(
    body: CreateApiKeyRequest,
    current_user: CurrentUser = Depends(require_permission("api_key.manage")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[ApiKeyCreatedResponse]:
    key, raw = await _service.create_api_key(
        db, current_user.organization_id, current_user.user_id, body
    )
    return APIResponse(
        success=True,
        message="API key created. Copy the raw key now — it will not be shown again.",
        data=ApiKeyCreatedResponse(
            id=key.id, name=key.name, raw_key=raw,
            last_used_at=key.last_used_at, expires_at=key.expires_at,
            revoked=key.revoked, created_at=key.created_at,
        ),
    )


@router.get(
    "/api-keys",
    response_model=APIResponse[list[ApiKeyResponse]],
    summary="List API keys (hashes hidden)",
)
async def list_api_keys(
    current_user: CurrentUser = Depends(require_permission("api_key.manage")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[list[ApiKeyResponse]]:
    keys = await _service.list_api_keys(db, current_user.organization_id)
    return APIResponse(
        success=True, message="API keys retrieved.",
        data=[ApiKeyResponse.model_validate(k) for k in keys],
    )


@router.delete(
    "/api-keys/{key_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an API key",
)
async def revoke_api_key(
    key_id: UUID,
    current_user: CurrentUser = Depends(require_permission("api_key.manage")),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.revoke_api_key(db, key_id, current_user.organization_id)


# ── Workspace settings ─────────────────────────────────────────────────────────

@router.get(
    "/workspace/settings",
    response_model=APIResponse[WorkspaceSettingsResponse],
    summary="Get workspace settings",
)
async def get_workspace_settings(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[WorkspaceSettingsResponse]:
    ws = await _service.get_workspace_settings(db, current_user.organization_id)
    return APIResponse(
        success=True, message="Settings retrieved.",
        data=WorkspaceSettingsResponse.model_validate(ws),
    )


@router.patch(
    "/workspace/settings",
    response_model=APIResponse[WorkspaceSettingsResponse],
    summary="Update workspace settings",
)
async def update_workspace_settings(
    body: UpdateWorkspaceSettingsRequest,
    current_user: CurrentUser = Depends(require_permission("workspace.settings")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[WorkspaceSettingsResponse]:
    ws = await _service.update_workspace_settings(db, current_user.organization_id, body)
    return APIResponse(
        success=True, message="Settings updated.",
        data=WorkspaceSettingsResponse.model_validate(ws),
    )


@router.patch(
    "/workspace/branding",
    response_model=APIResponse[WorkspaceSettingsResponse],
    summary="Update organization branding",
)
async def update_branding(
    body: UpdateBrandingRequest,
    current_user: CurrentUser = Depends(require_permission("organization.branding")),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[WorkspaceSettingsResponse]:
    ws = await _service.update_branding(db, current_user.organization_id, body)
    return APIResponse(
        success=True, message="Branding updated.",
        data=WorkspaceSettingsResponse.model_validate(ws),
    )
