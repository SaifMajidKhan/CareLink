
from pwdlib.exceptions import UnknownHashError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    SOCIAL_ONLY_PASSWORD_HASH,
    MAX_PASSWORD_LENGTH,
    perform_dummy_password_verification,
    verify_password,
)
from app.models import User


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> User | None:
    """Verify user credentials and account status."""

    if not password or len(password) > MAX_PASSWORD_LENGTH:
        return None

    normalized_email = email.strip().lower()

    user = db.scalar(
        select(User).where(User.email == normalized_email)
    )

    if (
        user is None
        or not user.is_active
        or user.password_hash == SOCIAL_ONLY_PASSWORD_HASH
    ):
        perform_dummy_password_verification(password)
        return None

    try:
        password_valid = verify_password(
            password,
            user.password_hash,
        )

    except UnknownHashError:
        perform_dummy_password_verification(password)
        return None

    if not password_valid:
        return None

    return user
