"""Adherence-risk estimate: same features as training, honest limits, right people only."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import json

from app import risk
from app.database import Record
from test_workflow import connection, register, setup

ZONE = ZoneInfo('Asia/Karachi')


def history(c, patient, days=14, skip_every=0, unrecorded_every=0, times=('08:00', '20:00')):
    """A schedule that started `days` days ago, with reports for past doses."""
    today = datetime.now(ZONE).date()
    start = today - timedelta(days=days)
    r = c.post('/schedules', headers=patient, json={'name': 'Amlodipine 5 mg', 'instructions': '1 tablet',
               'times': list(times), 'start': today.isoformat(), 'timezone': 'Asia/Karachi'})
    assert r.status_code == 201, r.text
    sid, n = r.json()['id'], 0
    # New schedules must start today, so move this test schedule's start back
    # to simulate a patient who has used CareLink for `days` days.
    with c.app.state.sessions() as s:
        row = s.get(Record, sid)
        body = json.loads(row.body); body['start'] = start.isoformat()
        row.body = json.dumps(body); s.commit()
    for offset in range(days):
        day = start + timedelta(days=offset)
        for clock in times:
            n += 1
            if unrecorded_every and n % unrecorded_every == 0:
                continue
            outcome = 'skipped' if skip_every and n % skip_every == 0 else 'taken'
            at = datetime.fromisoformat(f'{day}T{clock}').replace(tzinfo=ZONE)
            body = {'request_id': f'req-{sid[:8]}-{n:04d}', 'schedule_id': sid, 'day': day.isoformat(), 'time': clock,
                    'outcome': outcome, 'recorded_at': (at + timedelta(minutes=5)).isoformat()}
            if outcome == 'taken':
                body['taken_at'] = at.isoformat()
            assert c.post('/reports', headers=patient, json=body).status_code == 200
    return sid


def test_features_match_the_training_definitions():
    cutoff = datetime(2026, 12, 9, tzinfo=ZONE)
    def dose(days_ago, outcome=None):
        at = (cutoff - timedelta(days=days_ago, hours=-8)).isoformat()
        return {'scheduled_at': at, 'report': {'outcome': outcome} if outcome else None}
    doses = [dose(1, 'taken'), dose(2, 'skipped'), dose(5), dose(10, 'taken'), dose(20, 'skipped'), dose(0)]
    feats, days = risk.features_from_doses(doses, cutoff)
    # Only the 14 days before the cutoff count; today's and older doses are ignored.
    assert feats == {'scheduled_doses_14d': 4, 'taken_reports_14d': 2, 'skipped_reports_14d': 1,
                     'unconfirmed_doses_14d': 1, 'taken_reports_3d': 1, 'skipped_reports_3d': 1,
                     'unconfirmed_doses_3d': 0}
    assert days == 4


def test_new_patients_get_no_score_until_seven_days(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'new@example.test')
    history(c, p, days=3)
    result = c.get(f'/patients/{pid}/risk', headers=p).json()
    assert result['status'] == 'not_enough_data' and result['days_needed'] == 4
    assert 'score' not in result and result['model']['trained_on'] == 'synthetic'


def test_regular_recording_gives_low_risk_and_frequent_skips_give_high(tmp_path):
    c = setup(tmp_path)
    good, gid = register(c, 'steady@example.test')
    history(c, good, days=14)
    low = c.get(f'/patients/{gid}/risk', headers=good).json()
    assert low['status'] == 'ok' and low['level'] == 'low' and not low['flagged']
    assert low['factors'] == [] and low['disclaimer']

    shaky, sid = register(c, 'shaky@example.test')
    history(c, shaky, days=14, skip_every=2, unrecorded_every=5)
    high = c.get(f'/patients/{sid}/risk', headers=shaky).json()
    assert high['status'] == 'ok' and high['flagged'] and high['level'] == 'high'
    assert high['score'] > low['score']
    assert any('skipped' in f['text'] for f in high['factors'])
    assert any('caregiver' in tip for tip in high['suggestions'])


def test_only_the_patient_and_approved_caregivers_see_the_risk(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'mine@example.test')
    cg, _ = register(c, 'daughter@example.test', 'caregiver')
    stranger, _ = register(c, 'nosy@example.test', 'caregiver')
    history(c, p, days=8)
    assert c.get(f'/patients/{pid}/risk', headers=stranger).status_code == 403
    connection(c, p, cg, pid)
    assert c.get(f'/patients/{pid}/risk', headers=cg).json()['status'] == 'ok'


def test_high_risk_alerts_the_caregiver_and_is_saved_once_a_day(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'alert@example.test')
    cg, _ = register(c, 'carer@example.test', 'caregiver')
    connection(c, p, cg, pid)
    history(c, p, days=14, skip_every=2)
    alerts = [a for a in c.get('/caregiver/alerts', headers=cg).json() if a['reason'] == 'high_risk']
    assert len(alerts) == 1 and alerts[0]['patient_id'] == pid and alerts[0]['factors']
    # Asking again the same day does not create a second prediction record.
    c.get(f'/patients/{pid}/risk', headers=p)
    saved = c.get(f'/patients/{pid}/risk/history', headers=p).json()
    assert len(saved) == 1 and saved[0]['level'] == 'high'
