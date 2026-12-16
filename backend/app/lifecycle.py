"""Account life cycle: privacy choices, 30-day deletion and anonymous research records.

Deleting an account works like most large apps:
  1. The owner asks to delete. The account is deactivated at once: signed out
     everywhere, hidden from caregivers, and unusable.
  2. For GRACE_DAYS (30 by default) the owner can sign in and restore it.
  3. After that it is permanently deleted. If the owner agreed to help improve
     CareLink, an anonymous copy of their dose and reading history is kept first
     (see ResearchRecord). Nothing else survives.
"""
import json, os, secrets, uuid
from datetime import datetime, timedelta, timezone, date
from sqlalchemy import select, delete, or_
from .database import (User, CaregiverProfile, SessionToken, SocialIdentity, SocialFlow, Connection,
                       Record, Audit, Consent, AccountClosure, ResearchRecord, ProfilePhoto)

# Bump this when the privacy policy changes; the app then asks again.
POLICY_VERSION = '2026-12-13'
# Anonymous research copies need at least this many days of history, because
# very short histories are easier to recognise.
MIN_RESEARCH_DAYS = 14


def grace_days() -> int:
    return max(0, int(os.getenv('ACCOUNT_DELETE_GRACE_DAYS', '30')))


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _id() -> str:
    return str(uuid.uuid4())


# ---------- privacy choices ----------

def record_consent(s, user_id: str, kind: str, granted: bool, version: str, source: str):
    s.add(Consent(id=_id(), user_id=user_id, kind=kind, granted=int(granted),
                  policy_version=version, source=source, at=_now().isoformat()))


def latest_consent(s, user_id: str, kind: str):
    return s.scalar(select(Consent).where(Consent.user_id == user_id, Consent.kind == kind)
                    .order_by(Consent.at.desc(), Consent.id.desc()).limit(1))


def research_opt_in(s, user_id: str) -> bool:
    row = latest_consent(s, user_id, 'research')
    return bool(row and row.granted)


def consent_status(s, user_id: str) -> dict:
    terms = latest_consent(s, user_id, 'terms')
    research = latest_consent(s, user_id, 'research')
    return {
        'policy_version': POLICY_VERSION,
        'terms_version': terms.policy_version if terms and terms.granted else None,
        'needs_terms': not (terms and terms.granted and terms.policy_version == POLICY_VERSION),
        'research': bool(research and research.granted),
        'research_set': research is not None,
    }


# ---------- deactivation and restore ----------

def closure(s, user_id: str):
    return s.get(AccountClosure, user_id)


def close_account(s, u) -> AccountClosure:
    """Deactivate now; permanent deletion happens after the grace period."""
    existing = closure(s, u.id)
    if existing:
        return existing
    links = s.scalars(select(Connection).where(
        or_(Connection.patient == u.id, Connection.caregiver == u.id),
        Connection.state.in_(('active', 'pending')))).all()
    saved = [[link.id, link.state] for link in links]
    for link in links:
        link.state = 'closed'
    s.execute(delete(SessionToken).where(SessionToken.user_id == u.id))
    when = _now()
    row = AccountClosure(user_id=u.id, requested_at=when.isoformat(),
                         purge_after=(when + timedelta(days=grace_days())).isoformat(),
                         connections=json.dumps(saved))
    s.add(row)
    return row


def restore_account(s, u) -> bool:
    row = closure(s, u.id)
    if not row:
        return False
    for link_id, state in json.loads(row.connections or '[]'):
        link = s.get(Connection, link_id)
        # Only links still paused by this closure come back; if the other
        # person also left in the meantime, the link stays closed.
        if link and link.state == 'closed':
            other = link.caregiver if link.patient == u.id else link.patient
            if not closure(s, other) and s.get(User, other):
                link.state = state
    s.delete(row)
    return True


def closing_info(row) -> dict:
    return {'requested_at': row.requested_at, 'delete_on': row.purge_after[:10]}


# ---------- anonymous research copy ----------

def _to_mg_dl(value: float, unit: str) -> float:
    return round(value * 18.0, 1) if unit == 'mmol/L' else value


def anonymous_rows(s, u, doses_for) -> list[dict]:
    """This patient's dose outcomes and readings without anything identifying.

    doses_for(patient_id, start, end) returns the expanded dose list (the same
    one the app shows). Returns [] when there is too little history.
    """
    if u.role != 'patient':
        return []
    schedules = [json.loads(b) for b in s.scalars(select(Record.body).where(
        Record.owner == u.id, Record.kind == 'schedule'))]
    readings = [json.loads(b) for b in s.scalars(select(Record.body).where(
        Record.owner == u.id, Record.kind == 'reading'))]
    starts = [date.fromisoformat(x['start']) for x in schedules]
    starts += [datetime.fromisoformat(r['measured_at']).date() for r in readings]
    if not starts:
        return []
    origin = min(starts)
    row = closure(s, u.id)
    last = datetime.fromisoformat(row.requested_at).date() if row else _now().date()
    last = min(last, origin + timedelta(days=365))
    rows = []
    for dose in doses_for(u.id, origin, last):
        if dose['status'] == 'upcoming':
            continue
        at = datetime.fromisoformat(dose['scheduled_at'])
        rows.append(dict(day=(date.fromisoformat(dose['day']) - origin).days, hour=at.hour,
                         kind='dose', outcome=dose['status']))
    for r in readings:
        at = datetime.fromisoformat(r['measured_at'])
        day = (at.date() - origin).days
        if day < 0 or day > 365:
            continue
        if r['kind'] == 'blood_pressure':
            rows.append(dict(day=day, hour=at.hour, kind='blood_pressure',
                             value=r['value'], secondary=r.get('secondary')))
        else:
            rows.append(dict(day=day, hour=at.hour, kind='glucose', value=_to_mg_dl(r['value'], r['unit'])))
    if len({x['day'] for x in rows}) < MIN_RESEARCH_DAYS:
        return []
    research_id = 'R-' + secrets.token_hex(6).upper()
    return [dict(x, research_id=research_id, condition=u.condition or '') for x in rows]


def anonymise(s, u, doses_for) -> int:
    """Store the anonymous copy before an account is purged."""
    rows = anonymous_rows(s, u, doses_for)
    for x in rows:
        s.add(ResearchRecord(id=_id(), **x))
    return len(rows)


# ---------- permanent deletion ----------

def purge_user(s, user_id: str):
    """Remove the account and everything stored for it."""
    links = s.scalars(select(Connection).where(
        or_(Connection.patient == user_id, Connection.caregiver == user_id))).all()
    for link in links:
        s.execute(delete(Record).where(Record.kind == 'note', Record.key.like(link.id + '|%')))
        s.delete(link)
    s.execute(delete(Record).where(Record.owner == user_id))
    s.execute(delete(SessionToken).where(SessionToken.user_id == user_id))
    s.execute(delete(SocialIdentity).where(SocialIdentity.user_id == user_id))
    s.execute(delete(SocialFlow).where(SocialFlow.user_id == user_id))
    s.execute(delete(Audit).where(Audit.actor == user_id))
    s.execute(delete(Consent).where(Consent.user_id == user_id))
    s.execute(delete(AccountClosure).where(AccountClosure.user_id == user_id))
    s.execute(delete(ProfilePhoto).where(ProfilePhoto.user_id == user_id))
    profile = s.get(CaregiverProfile, user_id)
    if profile:
        s.delete(profile)
    account = s.get(User, user_id)
    if account:
        s.delete(account)


def purge_due(s, doses_for) -> int:
    """Permanently delete every account whose grace period has ended."""
    due = s.scalars(select(AccountClosure).where(AccountClosure.purge_after <= _now().isoformat())).all()
    for row in due:
        account = s.get(User, row.user_id)
        if account and research_opt_in(s, account.id):
            anonymise(s, account, doses_for)
        purge_user(s, row.user_id)
        s.commit()
    return len(due)
