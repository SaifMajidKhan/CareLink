
from pwdlib import PasswordHash

password_hasher = PasswordHash.recommended()

SOCIAL_ONLY_PASSWORD_HASH = "!social-only"

MAX_PASSWORD_LENGTH = 128

DUMMY_PASSWORD_HASH = password_hasher.hash(
    "CareLink-Dummy-Verification-Only"
)


def hash_password(password: str) -> str:
    """Hash a password securely using Argon2."""
    return password_hasher.hash(password)


def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    """Verify a password against its stored hash."""
    return password_hasher.verify(
        plain_password,
        hashed_password,
    )


def perform_dummy_password_verification(
    password: str,
) -> None:
    """Perform password verification without a real account."""
    password_hasher.verify(
        password,
        DUMMY_PASSWORD_HASH,
    )
