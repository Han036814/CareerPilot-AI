from sqlalchemy.orm import Session, joinedload

from app.models.user import User, UserProfile


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: int) -> User | None:
        return (
            self.db.query(User)
            .options(joinedload(User.profile))
            .filter(User.id == user_id)
            .first()
        )

    def get_by_email(self, email: str) -> User | None:
        return (
            self.db.query(User)
            .options(joinedload(User.profile))
            .filter(User.email == email.lower())
            .first()
        )

    def get_by_phone(self, phone: str) -> User | None:
        return (
            self.db.query(User)
            .options(joinedload(User.profile))
            .join(UserProfile, UserProfile.user_id == User.id)
            .filter(UserProfile.phone == phone)
            .first()
        )

    def get_by_oauth(self, provider: str, openid: str) -> User | None:
        return (
            self.db.query(User)
            .options(joinedload(User.profile))
            .filter(User.oauth_provider == provider, User.oauth_openid == openid)
            .first()
        )

    def create_user(
        self,
        *,
        email: str,
        password_hash: str,
        nickname: str,
        role: str = "user",
        phone: str | None = None,
        avatar_url: str | None = None,
        oauth_provider: str | None = None,
        oauth_openid: str | None = None,
        oauth_unionid: str | None = None,
    ) -> User:
        user = User(
            email=email.lower(),
            password_hash=password_hash,
            nickname=nickname,
            role=role,
            is_active=True,
            avatar_url=avatar_url,
            oauth_provider=oauth_provider,
            oauth_openid=oauth_openid,
            oauth_unionid=oauth_unionid,
        )
        profile = UserProfile(user=user, phone=phone)
        self.db.add(user)
        self.db.add(profile)
        self.db.commit()
        self.db.refresh(user)
        return self.get_by_id(user.id)  # type: ignore[return-value]

    def save(self, user: User) -> User:
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user
