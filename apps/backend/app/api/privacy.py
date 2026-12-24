import os

from html import escape

from fastapi import APIRouter
from fastapi.responses import HTMLResponse


router = APIRouter(
    tags=["Privacy"],
)


@router.get(
    "/privacy",
    response_class=HTMLResponse,
    include_in_schema=False,
)
def privacy_policy():

    contact = os.getenv(
        "PRIVACY_CONTACT_EMAIL",
        "",
    ).strip()

    contact_text = (
        escape(contact)
        if contact
        else "Contact the CareLink project team."
    )

    content = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <meta name="viewport"
          content="width=device-width, initial-scale=1">
    <title>CareLink Privacy Policy</title>
    <style>
        body {{
            font-family: system-ui, sans-serif;
            max-width: 760px;
            margin: 40px auto;
            padding: 0 24px;
            color: #1e293b;
            background: #f8fafc;
            line-height: 1.7;
        }}
        h1, h2 {{
            color: #0f766e;
        }}
    </style>
</head>
<body>
    <h1>CareLink Privacy Policy</h1>

    <p>
        CareLink is a university final-year project
        that supports medication adherence and
        care coordination.
    </p>

    <h2>Information we process</h2>

    <p>
        CareLink processes account information,
        profile details, medication schedules,
        reported doses, caregiver connections,
        and authentication records required
        to operate its services.
    </p>

    <h2>Social authentication</h2>

    <p>
        When you choose Google or Facebook authentication,
        CareLink receives information required to
        verify your identity and establish your account.
    </p>

    <h2>Caregiver access</h2>

    <p>
        Caregivers may access supported patient information
        through an approved care connection.
        Patients can remove these connections.
    </p>

    <h2>Security</h2>

    <p>
        CareLink uses password hashing, authenticated
        sessions, access controls and security monitoring
        to protect stored information.
    </p>

    <h2>Account deletion</h2>

    <p>
        Patients and caregivers can request permanent
        account deletion from their account settings.
        The deletion process removes account-owned
        information from the active application database.
        Other users retain their own records.
    </p>

    <p>
        Information in existing backups may remain
        until those backups are securely expired.
        Temporary security rate-limit records may remain
        until their configured expiration.
    </p>

    <h2>Contact</h2>

    <p>{contact_text}</p>
</body>
</html>
"""

    return HTMLResponse(
        content=content,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": (
                "default-src 'none'; "
                "style-src 'unsafe-inline'; "
                "frame-ancestors 'none'; "
                "base-uri 'none';"
            ),
        },
    )