import uuid

from sqlmodel import Session

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.security import get_password_hash, verify_password
from app.infrastructure.email.service import generate_new_account_email
from app.infrastructure.tasks.email import enqueue_email
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import (
    UpdatePassword,
    UserCreate,
    UserRegister,
    UserUpdate,
    UserUpdateMe,
)


class UserService:
    def __init__(self, session: Session) -> None:
        self.repository = UserRepository(session)

    def list_users(self, *, skip: int, limit: int) -> tuple[list[User], int]:
        return self.repository.list_users(skip=skip, limit=limit)

    async def create(
        self, data: UserCreate, *, send_welcome_email: bool = True
    ) -> User:
        if self.repository.get_by_email(data.email):
            raise AppError(
                409,
                "email_already_registered",
                "The user with this email already exists in the system.",
            )

        user = User.model_validate(
            data, update={"hashed_password": get_password_hash(data.password)}
        )
        user = self.repository.save(user)

        if send_welcome_email and settings.emails_enabled:
            email = generate_new_account_email(
                email_to=data.email, username=data.email, password=data.password
            )
            await enqueue_email(
                email_to=data.email,
                subject=email.subject,
                html_content=email.html_content,
            )
        return user

    async def register(self, data: UserRegister) -> User:
        return await self.create(
            UserCreate.model_validate(data), send_welcome_email=False
        )

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.repository.get(user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.repository.get_by_email(email)

    def save(self, user: User) -> User:
        return self.repository.save(user)

    def get_for_request(self, user_id: uuid.UUID, current_user: User) -> User:
        user = self.repository.get(user_id)
        if user is None:
            raise AppError(404, "user_not_found", "User not found")
        if user != current_user and not current_user.is_superuser:
            raise AppError(
                403,
                "insufficient_permissions",
                "The user doesn't have enough privileges",
            )
        return user

    def update_me(self, current_user: User, data: UserUpdateMe) -> User:
        if data.email:
            existing = self.repository.get_by_email(data.email)
            if existing and existing.id != current_user.id:
                raise AppError(
                    409,
                    "email_already_registered",
                    "User with this email already exists",
                )
        current_user.sqlmodel_update(data.model_dump(exclude_unset=True))
        return self.repository.save(current_user)

    def update_password(self, current_user: User, data: UpdatePassword) -> None:
        verified, _ = verify_password(
            data.current_password, current_user.hashed_password
        )
        if not verified:
            raise AppError(400, "incorrect_password", "Incorrect password")
        if data.current_password == data.new_password:
            raise AppError(
                400,
                "password_unchanged",
                "New password cannot be the same as the current one",
            )
        current_user.hashed_password = get_password_hash(data.new_password)
        self.repository.save(current_user)

    def set_password(self, user: User, password: str) -> None:
        user.hashed_password = get_password_hash(password)
        self.repository.save(user)

    def update(self, user_id: uuid.UUID, data: UserUpdate) -> User:
        user = self.repository.get(user_id)
        if user is None:
            raise AppError(
                404,
                "user_not_found",
                "The user with this id does not exist in the system",
            )
        if data.email:
            existing = self.repository.get_by_email(data.email)
            if existing and existing.id != user_id:
                raise AppError(
                    409,
                    "email_already_registered",
                    "User with this email already exists",
                )

        values = data.model_dump(exclude_unset=True)
        extra = {}
        if password := values.pop("password", None):
            extra["hashed_password"] = get_password_hash(password)
        user.sqlmodel_update(values, update=extra)
        return self.repository.save(user)

    def delete_me(self, current_user: User) -> None:
        if current_user.is_superuser:
            raise AppError(
                403,
                "superuser_self_delete_forbidden",
                "Super users are not allowed to delete themselves",
            )
        self.repository.delete(current_user)

    def delete(self, user_id: uuid.UUID, current_user: User) -> None:
        user = self.repository.get(user_id)
        if user is None:
            raise AppError(404, "user_not_found", "User not found")
        if user == current_user:
            raise AppError(
                403,
                "superuser_self_delete_forbidden",
                "Super users are not allowed to delete themselves",
            )
        self.repository.delete(user)
