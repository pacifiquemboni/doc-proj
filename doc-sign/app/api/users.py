from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.db import get_db
from app.schemas.users import CreateUser, UserResponse
from app.services.user_service import UserService

router = APIRouter()
_service = UserService()


@router.get("/", response_model=list[UserResponse], summary="List all users")
async def get_users(db: AsyncSession = Depends(get_db)) -> list[UserResponse]:
    return await _service.get_users(db)


@router.post("/", response_model=UserResponse, status_code=201, summary="Create a user")
async def create_user(
    payload: CreateUser,
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    return await _service.create_user(db, payload)
