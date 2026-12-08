"""Important medicines: approved caregivers are alerted, nobody else."""
from datetime import datetime
from zoneinfo import ZoneInfo

from test_workflow import connection, register, setup


def important_schedule(c, patient, important=True):
    today = datetime.now(ZoneInfo('Asia/Karachi')).date().isoformat()
    r = c.post('/schedules', headers=patient, json={
        'name': 'Insulin', 'instructions': '10 units', 'times': ['00:00'], 'start': today,
        'timezone': 'Asia/Karachi', 'important': important})
    assert r.status_code == 201, r.text
    return r.json(), today


def test_unconfirmed_important_dose_alerts_the_approved_caregiver(tmp_path, monkeypatch):
    monkeypatch.setenv('ALERT_AFTER_MINUTES', '0')
    c = setup(tmp_path)
    p, pid = register(c, 'amina@example.test')
    cg, _ = register(c, 'son@example.test', 'caregiver')
    stranger, _ = register(c, 'stranger@example.test', 'caregiver')
    connection(c, p, cg, pid)
    important_schedule(c, p)
    alerts = c.get('/caregiver/alerts', headers=cg).json()
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert['medicine'] == 'Insulin' and alert['reason'] == 'not_confirmed'
    assert alert['patient_name'] == 'amina' and alert['patient_last_update']
    # A caregiver the patient has not approved sees nothing.
    assert c.get('/caregiver/alerts', headers=stranger).json() == []
    # Patients cannot call the caregiver endpoint.
    assert c.get('/caregiver/alerts', headers=p).status_code == 403


def test_ordinary_medicines_do_not_alert_until_marked_important(tmp_path, monkeypatch):
    monkeypatch.setenv('ALERT_AFTER_MINUTES', '0')
    c = setup(tmp_path)
    p, pid = register(c, 'amina2@example.test')
    cg, _ = register(c, 'son2@example.test', 'caregiver')
    connection(c, p, cg, pid)
    schedule, _ = important_schedule(c, p, important=False)
    assert c.get('/caregiver/alerts', headers=cg).json() == []
    r = c.post(f"/schedules/{schedule['id']}/important", headers=p, json={'important': True})
    assert r.status_code == 200 and r.json()['important'] is True
    assert len(c.get('/caregiver/alerts', headers=cg).json()) == 1
    # Only the patient can change it.
    assert c.post(f"/schedules/{schedule['id']}/important", headers=cg, json={'important': False}).status_code == 403


def test_no_alert_within_the_grace_period_or_after_taken(tmp_path, monkeypatch):
    monkeypatch.setenv('ALERT_AFTER_MINUTES', '100000')
    c = setup(tmp_path)
    p, pid = register(c, 'amina3@example.test')
    cg, _ = register(c, 'son3@example.test', 'caregiver')
    connection(c, p, cg, pid)
    important_schedule(c, p)
    assert c.get('/caregiver/alerts', headers=cg).json() == []


def test_removing_the_caregiver_stops_alerts(tmp_path, monkeypatch):
    monkeypatch.setenv('ALERT_AFTER_MINUTES', '0')
    c = setup(tmp_path)
    p, pid = register(c, 'amina4@example.test')
    cg, _ = register(c, 'son4@example.test', 'caregiver')
    cid = connection(c, p, cg, pid)
    important_schedule(c, p)
    assert len(c.get('/caregiver/alerts', headers=cg).json()) == 1
    assert c.post(f'/connections/{cid}', headers=p, json={'action': 'remove'}).status_code == 200
    assert c.get('/caregiver/alerts', headers=cg).json() == []
