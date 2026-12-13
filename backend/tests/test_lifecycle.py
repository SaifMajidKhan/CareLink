"""Privacy choices, the 30-day deletion window and anonymous research records."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import lifecycle
from app.database import AccountClosure, Consent, Record, ResearchRecord, User
from test_account import purge_now
from test_workflow import connection, register, schedule, setup

PASSWORD = 'A-test-password-123'


def sign_in(c, email):
    r = c.post('/auth/login', json={'email': email, 'password': PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def test_privacy_choices_are_kept_as_history(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'choice@example.test')
    first = c.get('/me/consents', headers=p).json()
    assert first['needs_terms'] and not first['research'] and not first['research_set']
    v = lifecycle.POLICY_VERSION
    assert c.post('/me/consents', headers=p, json={'kind': 'terms', 'granted': False, 'policy_version': v}).status_code == 422
    c.post('/me/consents', headers=p, json={'kind': 'terms', 'granted': True, 'policy_version': v, 'source': 'onboarding'})
    on = c.post('/me/consents', headers=p, json={'kind': 'research', 'granted': True, 'policy_version': v, 'source': 'onboarding'}).json()
    assert on['research'] and not on['needs_terms']
    off = c.post('/me/consents', headers=p, json={'kind': 'research', 'granted': False, 'policy_version': v}).json()
    assert not off['research']
    with c.app.state.sessions() as s:
        assert len(s.scalars(select(Consent).where(Consent.user_id == pid)).all()) == 3


def test_deleting_deactivates_then_can_be_restored(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'oops@example.test')
    cg, _ = register(c, 'nurse@example.test', 'caregiver')
    connection(c, p, cg, pid)
    r = c.post('/me/delete', headers=p, json={'confirm': 'DELETE'}).json()
    assert r['deleted'] and r['grace_days'] == 30
    assert r['delete_on'] == (datetime.now(timezone.utc) + timedelta(days=30)).date().isoformat()
    # Deactivated: signed out, and the caregiver no longer sees the patient.
    assert c.get('/me', headers=p).status_code == 401
    assert c.get('/connections', headers=cg).json() == []
    assert c.get(f'/patients/{pid}/schedules', headers=cg).status_code == 403
    # Signing in again shows the deletion date and allows only restore.
    login = sign_in(c, 'oops@example.test')
    h = {'Authorization': 'Bearer ' + login['token']}
    assert login['closing']['delete_on'] == r['delete_on']
    assert c.get('/me', headers=h).status_code == 423
    restored = c.post('/me/restore', headers=h)
    assert restored.status_code == 200 and restored.json()['restored']
    assert c.get('/me', headers=h).status_code == 200
    # The caregiver connection comes back.
    assert c.get('/connections', headers=cg).json()[0]['state'] == 'active'
    assert 'closing' not in sign_in(c, 'oops@example.test')


def test_signing_out_works_while_waiting_for_deletion(tmp_path):
    c = setup(tmp_path)
    p, _ = register(c, 'bye@example.test')
    c.post('/me/delete', headers=p, json={'confirm': 'DELETE'})
    h = {'Authorization': 'Bearer ' + sign_in(c, 'bye@example.test')['token']}
    assert c.post('/auth/logout', headers=h).status_code == 200


def _history(c, p, pid, days=20):
    """Give the patient `days` days of dose history and one reading."""
    sc, _ = schedule(c, p)
    with c.app.state.sessions() as s:
        row = s.get(Record, sc['id'])
        import json
        body = json.loads(row.body)
        body['start'] = (datetime.now(timezone.utc).date() - timedelta(days=days)).isoformat()
        row.body = json.dumps(body)
        s.get(User, pid).condition = 'hypertension'
        s.commit()
    at = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat()
    assert c.post('/readings', headers=p, json={'kind': 'blood_pressure', 'value': 138, 'secondary': 88,
                                                 'unit': 'mmHg', 'measured_at': at}).status_code == 201


def test_opted_in_history_is_kept_anonymously(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'research@example.test')
    _history(c, p, pid)
    assert c.post('/me/delete', headers=p, json={'confirm': 'DELETE', 'keep_anonymous': True}).status_code == 200
    purge_now(c)
    with c.app.state.sessions() as s:
        assert s.get(User, pid) is None
        assert s.scalars(select(Consent).where(Consent.user_id == pid)).all() == []
        rows = s.scalars(select(ResearchRecord)).all()
        assert rows and len({r.research_id for r in rows}) == 1
        assert rows[0].research_id.startswith('R-') and pid not in rows[0].research_id
        assert {r.kind for r in rows} == {'dose', 'blood_pressure'}
        assert all(r.condition == 'hypertension' for r in rows)
        assert min(r.day for r in rows) == 0


def test_no_research_copy_without_agreement(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'private@example.test')
    _history(c, p, pid)
    c.post('/me/delete', headers=p, json={'confirm': 'DELETE'})
    purge_now(c)
    with c.app.state.sessions() as s:
        assert s.scalars(select(ResearchRecord)).all() == []


def test_short_histories_are_not_kept(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'short@example.test')
    _history(c, p, pid, days=3)
    c.post('/me/delete', headers=p, json={'confirm': 'DELETE', 'keep_anonymous': True})
    purge_now(c)
    with c.app.state.sessions() as s:
        assert s.scalars(select(ResearchRecord)).all() == []


def test_accounts_are_not_purged_before_the_date(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'wait@example.test')
    c.post('/me/delete', headers=p, json={'confirm': 'DELETE'})
    c.app.state.last_purge = None
    c.get('/health')
    with c.app.state.sessions() as s:
        assert s.get(User, pid) is not None and s.get(AccountClosure, pid) is not None


def test_training_export_only_includes_people_who_agreed(tmp_path, monkeypatch):
    import csv
    db = 'sqlite:///' + str(tmp_path / 'test.db')
    monkeypatch.setenv('DATABASE_URL', db)
    from fastapi.testclient import TestClient
    from app.main import create_app
    c = TestClient(create_app(db))
    yes, yid = register(c, 'yes@example.test')
    no, nid = register(c, 'no@example.test')
    _history(c, yes, yid); _history(c, no, nid)
    c.post('/me/consents', headers=yes, json={'kind': 'research', 'granted': True, 'policy_version': lifecycle.POLICY_VERSION})
    from app.research_export import export
    out = tmp_path / 'train.csv'
    assert export(str(out)) > 0
    rows = list(csv.DictReader(out.open()))
    assert len({r['research_id'] for r in rows}) == 1
    text = out.read_text()
    assert yid not in text and 'yes@example' not in text and 'Demo A' not in text
