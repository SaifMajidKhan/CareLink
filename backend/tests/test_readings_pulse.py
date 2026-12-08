"""Blood-pressure readings can include the pulse shown on the monitor."""
from datetime import datetime, timezone

from test_workflow import register, setup


def reading(**extra):
    return dict({'kind': 'blood_pressure', 'value': 120, 'secondary': 80, 'unit': 'mmHg',
                 'measured_at': datetime.now(timezone.utc).isoformat()}, **extra)


def test_pulse_is_optional_and_saved_with_blood_pressure(tmp_path):
    c = setup(tmp_path)
    p, pid = register(c, 'pulse@example.test')
    assert c.post('/readings', headers=p, json=reading()).status_code == 201
    assert c.post('/readings', headers=p, json=reading(pulse=72)).status_code == 201
    pulses = sorted(str(r.get('pulse')) for r in c.get(f'/patients/{pid}/readings', headers=p).json())
    assert pulses == ['72', 'None']


def test_impossible_pulse_or_pulse_on_glucose_is_refused(tmp_path):
    c = setup(tmp_path)
    p, _ = register(c, 'badpulse@example.test')
    assert c.post('/readings', headers=p, json=reading(pulse=5)).status_code == 422
    assert c.post('/readings', headers=p, json=reading(pulse=400)).status_code == 422
    glucose = dict(kind='glucose', value=110, unit='mg/dL', pulse=70,
                   measured_at=datetime.now(timezone.utc).isoformat())
    assert c.post('/readings', headers=p, json=glucose).status_code == 422
