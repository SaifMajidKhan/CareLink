"""CareLink privacy policy, served at /privacy.

Google Play requires a public, non-PDF privacy policy for health apps and for
apps using Health Connect. The Android app shows the same text in
lib/connected/models/privacy_policy.dart; keep the two in step.
"""
from html import escape
import os

EFFECTIVE = '9 December 2026'

SECTIONS: list[tuple[str, list[str]]] = [
    ('Who we are', [
        'CareLink is a medication-reporting and care-coordination app for people managing hypertension or '
        'diabetes and the caregivers they choose. It is developed as a Final Year Project by students of '
        'Riphah International University, Islamabad, Pakistan.',
        'CareLink is not a medical device. It does not diagnose, prescribe or recommend changes to treatment. '
        'Always follow the advice of your doctor or another qualified healthcare professional.',
    ]),
    ('Information you give us', [
        'Account details: your name, email address and role (patient or caregiver). If you sign in with '
        'Google or Facebook, we receive your account identifier, name and email from that provider.',
        'Health records you enter: medicine schedules, reports that a dose was taken or skipped, corrections, '
        'blood-pressure and blood-glucose readings, and the condition you choose in your profile.',
        'Care connections: the caregivers you approve, and notes they add for you.',
    ]),
    ('Prescription photos', [
        'When you scan a prescription, the photo is sent over an encrypted connection to the CareLink server '
        'and to the Google Gemini API, which reads the handwriting. CareLink does not store the photo.',
        'The result is shown to you as drafts. Nothing is added to your medicines until you check and confirm '
        'each one.',
    ]),
    ('Health Connect data', [
        'If you allow it, CareLink reads the following from Health Connect on your phone: steps, heart rate, '
        'blood pressure and blood glucose. These may come from apps such as Samsung Health or Mi Fitness, or '
        'from a watch.',
        'CareLink only reads this data; it never writes to or changes your health apps. It is used only to '
        'show you your own activity and vitals on the Activity & vitals screen.',
        'This data stays on your phone. It is not uploaded to CareLink servers, not shared with your caregivers '
        'or anyone else, not sold, and not used for advertising or to build advertising profiles.',
        'You can stop access at any time in Health Connect settings (App permissions → CareLink).',
    ]),
    ('How we use information', [
        'To provide the app: medicine reminders, history, reports, prescription reading and the caregiver '
        'sharing that you approve.',
        'To keep the service secure: sign-in sessions, abuse limits and a record of changes to health reports.',
        'We do not sell personal information and we do not show advertising.',
    ]),
    ('Who can see your information', [
        'Caregivers you approve can see the information you share with them. You can remove a caregiver at any '
        'time, and they then lose access.',
        'Service providers that run CareLink for us: Render (server hosting, United States), Neon (database, '
        'United States) and Google (Gemini API for reading prescription photos). They process data only to '
        'provide these services.',
        'We may disclose information if required by law.',
    ]),
    ('Security and storage', [
        'Connections use HTTPS. Passwords are stored as one-way hashes, and sign-in tokens are hashed on the '
        'server. Information downloaded to your phone is kept in CareLink\'s private app storage.',
        'Server data is stored in the United States.',
    ]),
    ('Keeping and deleting your information', [
        'We keep your information while your account exists.',
        'You can delete your account at any time in the app: Settings → Delete my account. This permanently '
        'removes your account, your health records and your care connections from our servers. You can also '
        'ask us to delete it using the contact below. Health Connect data is never stored by us.',
    ]),
    ('Children', [
        'CareLink is intended for adults. It is not directed at children under 13.',
    ]),
    ('Changes and contact', [
        'We will update this page if our practices change and show the new effective date.',
    ]),
]


def contact_line() -> str:
    email = os.getenv('PRIVACY_CONTACT_EMAIL', '').strip()
    if email:
        return f'Questions or deletion requests: {email}'
    return 'Questions or deletion requests: contact the CareLink team through the app.'


def render_html() -> str:
    body = []
    for heading, paragraphs in SECTIONS:
        body.append(f'<h2>{escape(heading)}</h2>')
        body.extend(f'<p>{escape(text)}</p>' for text in paragraphs)
    body.append(f'<p>{escape(contact_line())}</p>')
    return f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CareLink Privacy Policy</title>
<style>
body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;max-width:760px;margin:0 auto;
padding:24px 18px 48px;color:#0F172A;line-height:1.6;background:#F8FAFC}}
h1{{color:#115E59;margin-bottom:4px}} h2{{color:#0F766E;font-size:1.15rem;margin-top:28px}}
.date{{color:#64748B;margin-top:0}}
</style></head><body>
<h1>CareLink Privacy Policy</h1>
<p class="date">Effective {EFFECTIVE}</p>
{''.join(body)}
</body></html>'''
