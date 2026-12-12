import uuid

from sqlmodel import Session, col, func, select

from app.modules.users.models import User

class UserRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list_users(self, *, skip: int, limit: int) -> tuple[list[User], int]:
        count = self.session.exec(select(func.count()).select_from(User)).one()
        statement = (
            select(User).order_by(col(User.created_at).desc()).offset(skip).limit(limit)
        )
        return list(self.session.exec(statement).all()), count

    def get(self, user_id: uuid.UUID) -> User | None:
        return self.session.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        return self.session.exec(select(User).where(User.email == email)).first()

    def save(self, user: User) -> User:
        self.session.add(user)
        self.session.commit()
        self.session.refresh(user)
        return user

    def delete(self, user: User) -> None:
        self.session.delete(user)
        self.session.commit()
