"""CareLink privacy policy, served at /privacy.

Google Play requires a public, non-PDF privacy policy for health apps and for
apps using Health Connect. The Android app shows the same text in
lib/connected/models/privacy_policy.dart; keep the two in step.
"""
from html import escape
import os

EFFECTIVE = '16 December 2026'

SECTIONS: list[tuple[str, list[str]]] = [
    ('Who we are', [
        'CareLink is a medication-reporting and care-coordination app for people managing hypertension or '
        'diabetes and the caregivers they choose. It is developed in Islamabad, Pakistan.',
        'CareLink is not a medical device. It does not diagnose, prescribe or recommend changes to treatment. '
        'Always follow the advice of your doctor or another qualified healthcare professional.',
    ]),
    ('Information you give us', [
        'Account details: your name, email address and role (patient or caregiver). If you sign in with '
        'Google or Facebook, we receive your account identifier, name and email from that provider.',
        'Health records you enter: medicine schedules, reports that a dose was taken or skipped, corrections, '
        'blood-pressure and blood-glucose readings, and the condition you choose in your profile.',
        'Care connections: the caregivers you approve, and notes they add for you.',
        'Profile photo, if you add one. It is made small on your phone before upload and is shown only to you '
        'and to the people you are connected with: patients see the photos of caregivers who asked to connect '
        'or are approved, and caregivers see the photos of patients who approved them. You can change or '
        'remove it at any time.',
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
        'To improve CareLink\'s medicine-risk predictions, only if you agree, using anonymous records as '
        'described below.',
        'We do not sell personal information and we do not show advertising.',
    ]),
    ('Anonymous records to improve CareLink', [
        'When you first open CareLink, you choose whether to help improve the app by letting us keep anonymous '
        'records to train and test our medicine-risk predictions. The switch is on unless you turn it off, and '
        'you can change it at any time in Profile → Help improve CareLink. Using CareLink does not depend on it.',
        'Anonymous records contain only: whether each dose was taken, skipped or not confirmed, the hour of the '
        'dose, blood-pressure and blood-glucose values, the condition you chose, and a day number counted from '
        'your first record. They never contain your name, email, account ID, medicine names, notes, photos or '
        'calendar dates. A new random code is used instead of your account, so a record cannot be traced back '
        'to you.',
        'We only keep records for people with at least 14 days of history, keep them for up to 3 years, and '
        'never sell them or share them with advertisers.',
        'If you turn the switch off, your records are not used for this from then on. Anonymous copies made '
        'before cannot be linked to you, so they cannot be picked out and removed.',
        'We keep a record of each privacy choice you make, with its date and the policy version, as proof of '
        'what you agreed to.',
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
        'You can delete your account at any time in the app: Profile → Delete my account (caregivers: My '
        'profile → Delete my account). Your account is switched off straight away: you are signed out and your '
        'caregivers lose access.',
        'You then have 30 days to change your mind: sign in and choose Restore account. After 30 days, your '
        'account, health records, profile photo, care connections and privacy choices are permanently deleted from our '
        'servers. If you agreed to help improve CareLink, an anonymous copy as described above is kept; untick '
        'the box on the delete screen to remove everything.',
        'You can also ask us to delete your account using the contact below. Health Connect data is never '
        'stored by us.',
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
