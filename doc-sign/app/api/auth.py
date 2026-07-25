"""
Auth API — registration, login, token lifecycle, password management,
and invitation acceptance.
"""

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.dependencies.auth import CurrentUser, get_current_user
from app.schemas.auth import (
    APIResponse,
    AcceptInvitationRequest,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserResponse,
)
from app.services.auth_service import AuthService
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["Auth"])
_service = AuthService()


@router.post(
    "/register",
    response_model=APIResponse[TokenResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Register a new organization and Owner account",
)
async def register(
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[TokenResponse]:
    user, access, refresh = await _service.register(db, body)
    return APIResponse(
        success=True,
        message="Organization created. Welcome to DocSign!",
        data=TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        ),
    )


@router.post(
    "/login",
    response_model=APIResponse[TokenResponse],
    summary="Authenticate and receive access + refresh tokens",
)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[TokenResponse]:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")
    _, access, refresh = await _service.login(db, body, ip, ua)
    return APIResponse(
        success=True,
        message="Login successful.",
        data=TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        ),
    )


@router.post(
    "/refresh",
    response_model=APIResponse[TokenResponse],
    summary="Rotate refresh token and get new access token",
)
async def refresh(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[TokenResponse]:
    access, new_refresh = await _service.refresh(db, body.refresh_token)
    return APIResponse(
        success=True,
        message="Token refreshed.",
        data=TokenResponse(
            access_token=access,
            refresh_token=new_refresh,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        ),
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke refresh token (current device)",
)
async def logout(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.logout(db, body.refresh_token)


@router.post(
    "/logout-all",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke all refresh tokens (all devices)",
)
async def logout_all(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.logout_all_devices(db, current_user.user_id)


@router.get(
    "/me",
    response_model=APIResponse[UserResponse],
    summary="Return the authenticated user's profile",
)
async def me(
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> APIResponse[UserResponse]:
    from app.repositories.organization_repository import OrganizationRepository
    user = await OrganizationRepository().get_user_by_id(db, current_user.user_id)
    return APIResponse(
        success=True,
        message="Profile retrieved.",
        data=UserResponse.model_validate({**user.__dict__, "role": current_user.role}),
    )


@router.post(
    "/forgot-password",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a password reset email (always returns 202)",
)
async def forgot_password(
    body: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    await _service.forgot_password(db, body.email)
    return {"message": "If that email is registered, a reset link has been sent."}


@router.post(
    "/reset-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Set a new password using the reset token from email",
)
async def reset_password(
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.reset_password(db, body)


@router.post(
    "/change-password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Change password for the authenticated user",
)
async def change_password(
    body: ChangePasswordRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    await _service.change_password(db, current_user.user_id, body)


@router.post(
    "/accept-invitation",
    response_model=APIResponse[TokenResponse],
    summary="Accept an email invitation, set password, and receive tokens",
)
async def accept_invitation(
    body: AcceptInvitationRequest,
    db: AsyncSession = Depends(get_db),
) -> APIResponse[TokenResponse]:
    _, access, refresh = await _service.accept_invitation(db, body)
    return APIResponse(
        success=True,
        message="Invitation accepted. Welcome to the team!",
        data=TokenResponse(
            access_token=access,
            refresh_token=refresh,
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        ),
    )
