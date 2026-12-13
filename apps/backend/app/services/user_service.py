
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import User, UserRole
from app.schemas.user import UserCreate
from app.core.database_errors import (
    is_unique_constraint_violation,
)


class EmailAlreadyRegisteredError(Exception):
    pass


def prepare_user_registration(
    db: Session,
    data: UserCreate,
    role: UserRole,
) -> User:
    """
    Prepare a new account without committing the transaction.

    The caller is responsible for committing or rolling
    back the complete registration workflow.
    """

    if role not in (
        UserRole.PATIENT,
        UserRole.CAREGIVER,
    ):
        raise ValueError(
            "Public registration is restricted to "
            "patient and caregiver accounts"
        )

    email = str(data.email).strip().lower()

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user is not None:
        raise EmailAlreadyRegisteredError()

    user = User(
        full_name=data.full_name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        role=role,
        is_active=True,
    )

    db.add(user)

    try:
        db.flush()

    except IntegrityError as exc:
        if is_unique_constraint_violation(
            exc,
            constraint_name="ix_users_email",
            sqlite_columns=("users.email",),
        ):
            raise EmailAlreadyRegisteredError() from None

        raise

    return user



def register_user(
    db: Session,
    data: UserCreate,
    role: UserRole,
) -> User:
    """Register and persist a patient or caregiver."""

    try:
        user = prepare_user_registration(
            db=db,
            data=data,
            role=role,
        )

        db.commit()

    except IntegrityError as exc:
        db.rollback()

        if is_unique_constraint_violation(
            exc,
            constraint_name="ix_users_email",
            sqlite_columns=("users.email",),
        ):
            raise EmailAlreadyRegisteredError() from None

        raise

    except Exception:
        db.rollback()
        raise

    db.refresh(user)

    return user


def register_patient(
    db: Session,
    data: UserCreate,
) -> User:
    """Register a patient account."""

    return register_user(
        db=db,
        data=data,
        role=UserRole.PATIENT,
    )


def register_caregiver(
    db: Session,
    data: UserCreate,
) -> User:
    """Register a caregiver account."""

    return register_user(
        db=db,
        data=data,
        role=UserRole.CAREGIVER,
    )
