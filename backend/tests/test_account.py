"""Sign-in length, removing medicines and deleting patient and caregiver accounts."""
from datetime import datetime, timedelta, timezone

from app.database import Record, SessionToken, User
from sqlalchemy import select
from test_workflow import connection, register, report, schedule, setup


def purge_now(c):
    """Skip the 30-day wait: ask the server to purge with a zero grace period."""
    import os
    os.environ['ACCOUNT_DELETE_GRACE_DAYS'] = '0'
    try:
        from app import lifecycle
        from app.database import AccountClosure
        with c.app.state.sessions() as s:
            for row in s.scalars(select(AccountClosure)).all():
                row.purge_after = datetime.now(timezone.utc).isoformat()
            s.commit()
        c.app.state.last_purge = None
        c.get('/health')
    finally:
        os.environ.pop('ACCOUNT_DELETE_GRACE_DAYS', None)


def test_sign_in_lasts_about_30_days(tmp_path):
    c = setup(tmp_path)
    register(c, 'long@example.test')
    with c.app.state.sessions() as s:
        expires = datetime.fromisoformat(s.scalars(select(SessionToken.expires)).one())
    assert timedelta(days=29) < expires - datetime.now(timezone.utc) <= timedelta(days=30)


def test_a_medicine_added_by_mistake_can_be_deleted(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'mistake@example.test')
    sc, _ = schedule(c, p)
    assert c.delete(f"/schedules/{sc['id']}", headers=p).status_code == 200
    assert c.get(f'/patients/{pid}/schedules', headers=p).json() == []


def test_a_medicine_with_records_must_be_stopped_not_deleted(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'history@example.test')
    sc, today = schedule(c, p)
    assert c.post('/reports', headers=p, json=report(sc['id'], today)).status_code == 200
    r = c.delete(f"/schedules/{sc['id']}", headers=p)
    assert r.status_code == 409 and 'Stop taking' in r.json()['detail']


def test_only_the_owner_can_delete_a_medicine(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'owner@example.test')
    other, _ = register(c, 'other@example.test')
    sc, _ = schedule(c, p)
    assert c.delete(f"/schedules/{sc['id']}", headers=other).status_code == 404


def test_deleting_an_account_removes_its_data_and_sign_in(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'leaving@example.test')
    cg, _ = register(c, 'carer@example.test', 'caregiver')
    connection(c, p, cg, pid)
    sc, today = schedule(c, p)
    c.post('/reports', headers=p, json=report(sc['id'], today))
    assert c.post('/me/delete', headers=p, json={'confirm': 'yes'}).status_code == 422
    assert c.post('/me/delete', headers=p, json={'confirm': 'DELETE'}).status_code == 200
    # The old sign-in no longer works at once.
    assert c.get('/me', headers=p).status_code == 401
    # After the grace period nothing is left for this patient.
    purge_now(c)
    with c.app.state.sessions() as s:
        assert s.get(User, pid) is None
        assert s.scalars(select(Record).where(Record.owner == pid)).all() == []
    # The caregiver no longer sees the connection.
    assert c.get('/connections', headers=cg).json() == []
    # The email can be used again for a new account.
    register(c, 'leaving@example.test')


def test_the_delete_screen_shows_what_will_be_removed(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'count@example.test')
    cg, _ = register(c, 'counter@example.test', 'caregiver')
    cid = connection(c, p, cg, pid)
    sc, today = schedule(c, p)
    c.post('/reports', headers=p, json=report(sc['id'], today))
    assert c.post(f'/connections/{cid}/notes', headers=cg, json={'text': 'Call me after lunch'}).status_code == 201
    mine = c.get('/me/delete-summary', headers=p).json()
    assert mine['role'] == 'patient' and mine['connections'] == 1
    assert mine['medicines'] == 1 and mine['reports'] == 1
    theirs = c.get('/me/delete-summary', headers=cg).json()
    assert theirs == {'role': 'caregiver', 'connections': 1, 'medicines': 0,
                      'reports': 0, 'readings': 0, 'notes_written': 1}


def test_a_caregiver_can_delete_their_account_without_touching_patient_records(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'kept@example.test')
    cg, cgid = register(c, 'goodbye@example.test', 'caregiver')
    cid = connection(c, p, cg, pid)
    sc, today = schedule(c, p)
    c.post('/reports', headers=p, json=report(sc['id'], today))
    c.post(f'/connections/{cid}/notes', headers=cg, json={'text': 'Remember water'})
    assert c.post('/me/delete', headers=cg, json={'confirm': 'DELETE'}).status_code == 200
    # The caregiver is signed out, and gone after the grace period.
    assert c.get('/me', headers=cg).status_code == 401
    purge_now(c)
    with c.app.state.sessions() as s:
        assert s.get(User, cgid) is None
    # The patient keeps their medicines and reports, and the connection is gone.
    assert len(c.get(f'/patients/{pid}/schedules', headers=p).json()) == 1
    assert c.get('/connections', headers=p).json() == []
    # The caregiver's email can sign up again.
    register(c, 'goodbye@example.test', 'caregiver')
