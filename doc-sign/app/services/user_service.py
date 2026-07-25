from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.users import User
from app.repositories.user_repository import UserRepository
from app.schemas.users import CreateUser

_repository = UserRepository()


class UserService:
    async def get_users(self, db: AsyncSession) -> List[User]:
        return await _repository.get_all(db)

    async def create_user(self, db: AsyncSession, payload: CreateUser) -> User:
        user = User(name=payload.name, email=payload.email)
        return await _repository.create(db, user)
