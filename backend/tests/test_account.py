"""Sign-in length, removing medicines and deleting an account."""
from datetime import datetime, timedelta, timezone

from app.database import Record, SessionToken, User
from sqlalchemy import select
from test_workflow import connection, register, report, schedule, setup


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
    # The old sign-in no longer works and nothing is left for this patient.
    assert c.get('/me', headers=p).status_code == 401
    with c.app.state.sessions() as s:
        assert s.get(User, pid) is None
        assert s.scalars(select(Record).where(Record.owner == pid)).all() == []
    # The caregiver no longer sees the connection.
    assert c.get('/connections', headers=cg).json() == []
    # The email can be used again for a new account.
    register(c, 'leaving@example.test')
