from datetime import timedelta

import jwt
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.exceptions import AppError
from app.infrastructure.email.service import (
    EmailData,
    generate_reset_password_email,
)
from app.infrastructure.tasks.email import enqueue_email
from app.modules.auth.schemas import TokenPayload
from app.modules.auth.tokens import (
    generate_password_reset_token,
    verify_password_reset_token,
)
from app.modules.users.models import User
from app.modules.users.service import UserService

DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


class AuthService:
    def __init__(self, session: Session) -> None:
        self.users = UserService(session)

    def resolve_session(self, token: str | None) -> User:
        if not token:
            raise AppError(401, "not_authenticated", "Not authenticated")
        try:
            payload = jwt.decode(
                token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
            )
            token_data = TokenPayload(**payload)
        except (InvalidTokenError, ValidationError):
            raise AppError(
                401, "invalid_session", "Could not validate credentials"
            ) from None

        user = self.users.get_by_id(token_data.sub)
        if not user:
            raise AppError(401, "invalid_session", "Could not validate credentials")
        if not user.is_active:
            raise AppError(403, "inactive_user", "Inactive user")
        return user

    def authenticate(self, email: str, password: str) -> User:
        user = self.users.get_by_email(email)
        if not user:
            security.verify_password(password, DUMMY_HASH)
            raise AppError(400, "invalid_credentials", "Incorrect email or password")

        verified, updated_hash = security.verify_password(
            password, user.hashed_password
        )
        if not verified:
            raise AppError(400, "invalid_credentials", "Incorrect email or password")
        if not user.is_active:
            raise AppError(403, "inactive_user", "Inactive user")
        if updated_hash:
            user.hashed_password = updated_hash
            self.users.save(user)
        return user

    def create_access_token(self, email: str, password: str) -> str:
        user = self.authenticate(email, password)
        expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
        return security.create_access_token(user.id, expires_delta=expires)

    async def recover_password(self, email: str) -> None:
        user = self.users.get_by_email(email)
        if not user:
            return
        token = generate_password_reset_token(email)
        email_data = generate_reset_password_email(user.email, email, token)
        await enqueue_email(
            email_to=user.email,
            subject=email_data.subject,
            html_content=email_data.html_content,
        )

    def reset_password(self, token: str, new_password: str) -> None:
        email = verify_password_reset_token(token)
        if not email:
            raise AppError(400, "invalid_reset_token", "Invalid token")
        user = self.users.get_by_email(email)
        if not user:
            raise AppError(400, "invalid_reset_token", "Invalid token")
        if not user.is_active:
            raise AppError(403, "inactive_user", "Inactive user")
        self.users.set_password(user, new_password)

    def recovery_email_preview(self, email: str) -> EmailData:
        user = self.users.get_by_email(email)
        if not user:
            raise AppError(
                404,
                "user_not_found",
                "The user with this username does not exist in the system.",
            )
        token = generate_password_reset_token(email)
        return generate_reset_password_email(user.email, email, token)
