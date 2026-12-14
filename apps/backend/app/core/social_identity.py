
from dataclasses import dataclass, field
from typing import Literal


class InvalidSocialIdentityError(Exception):
    """External identity could not be verified."""


@dataclass(frozen=True)
class VerifiedSocialIdentity:
    """Identity obtained from a trusted provider verifier."""

    provider: Literal["google", "facebook"]

    subject: str = field(repr=False)

    email: str = field(repr=False)

    full_name: str = field(repr=False)
