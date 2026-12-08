import base64

from app.prescriptions import (build_drafts, match_drug, parse_duration_days,
                               parse_frequency, read_prescription, ReaderFailed)
from test_workflow import register, setup

PHOTO = base64.b64encode(b'\xff\xd8\xff' + b'0' * 400).decode()


def reading(*medicines, is_prescription=True):
    return {'is_prescription': is_prescription, 'medicines': list(medicines)}


def medicine(name, frequency='1+0+1', confidence=0.95, **extra):
    return dict(name=name, frequency=frequency, confidence=confidence, **extra)


# ---- Rules ---------------------------------------------------------------

def test_pakistani_dose_patterns_become_suggested_times():
    assert parse_frequency('1+0+1')['times'] == ['08:00', '20:00']
    assert parse_frequency('1-1-1')['times'] == ['08:00', '14:00', '20:00']
    assert parse_frequency('0+0+1')['times'] == ['20:00']
    assert parse_frequency('BD')['times'] == ['08:00', '20:00']
    assert parse_frequency('TDS after meal')['times'] == ['08:00', '14:00', '20:00']
    assert parse_frequency('HS')['times'] == ['22:00']
    assert parse_frequency('OD')['times'] == ['08:00']


def test_unclear_or_as_needed_frequency_is_never_guessed():
    assert parse_frequency('SOS')['as_needed'] is True
    assert parse_frequency('SOS')['times'] == []
    unclear = parse_frequency('unreadable')
    assert unclear['times'] == [] and unclear['needs_check'] is True


def test_durations():
    assert parse_duration_days('x 5 days') == 5
    assert parse_duration_days('2 weeks') == 14
    assert parse_duration_days('1 month') == 30
    assert parse_duration_days('') is None


def test_drug_matching_corrects_small_spelling_errors_and_brands():
    assert match_drug('Tab. Amlodipine 5mg')['status'] == 'matched'
    close = match_drug('Amlodipin')
    assert close['generic'] == 'Amlodipine' and close['status'] in ('matched', 'check')
    brand = match_drug('Glucophage 500mg')
    assert brand['generic'] == 'Metformin' and brand['display'] == 'Glucophage (Metformin)'
    unknown = match_drug('Xyzabc')
    assert unknown['status'] == 'unknown' and unknown['generic'] is None
    assert match_drug('unreadable')['status'] == 'unknown'


# ---- Draft safety -------------------------------------------------------

def test_disagreeing_readings_and_low_confidence_are_flagged():
    first = reading(medicine('Amlodipine'), medicine('Metformin', confidence=0.4))
    second = reading(medicine('Atenolol'), medicine('Metformin'))
    drafts = build_drafts(first, second)['items']
    assert drafts[0]['match'] == 'check'
    assert any('disagreed' in note for note in drafts[0]['notes'])
    assert drafts[1]['match'] == 'check'
    assert any('not clear' in note for note in drafts[1]['notes'])


def test_unreadable_names_are_left_blank_not_invented():
    draft = build_drafts(reading(medicine('unreadable', confidence=0.1)))['items'][0]
    assert draft['name'] == '' and draft['match'] == 'unknown'


def test_non_prescription_and_empty_photos_warn():
    result = build_drafts(reading(is_prescription=False))
    assert result['items'] == []
    assert len(result['warnings']) == 2


def test_one_failed_pass_still_returns_the_other():
    calls = []

    def flaky(image, mime):
        calls.append(1)
        if len(calls) == 1:
            raise ReaderFailed('timeout')
        return reading(medicine('Losartan'))

    result = read_prescription(flaky, b'photo', 'image/jpeg', passes=2)
    assert result['passes'] == 1 and result['items'][0]['generic'] == 'Losartan'


# ---- Endpoint -------------------------------------------------------------

def test_extract_returns_drafts_and_saves_nothing(tmp_path):
    c = setup(tmp_path)
    c.app.state.prescription_reader = lambda image, mime: reading(
        medicine('Tab. Amlodipine', strength='5 mg', frequency='1+0+0', duration='x 30 days'),
        medicine('Glucophage', strength='500 mg', frequency='BD', instructions='after meal'),
    )
    p, pid = register(c, 'scan@example.test')
    r = c.post('/prescriptions/extract', headers=p, json={'image_base64': PHOTO})
    assert r.status_code == 200, r.text
    items = r.json()['items']
    assert [i['generic'] for i in items] == ['Amlodipine', 'Metformin']
    assert items[0]['times'] == ['08:00'] and items[0]['duration_days'] == 30
    assert items[1]['times'] == ['08:00', '20:00']
    assert 'Check every medicine' in r.json()['notice']
    # Reading a photo never creates a schedule.
    assert c.get(f'/patients/{pid}/schedules', headers=p).json() == []


def test_extract_requires_a_patient_and_a_configured_reader(tmp_path):
    c = setup(tmp_path)
    p, _ = register(c, 'scan2@example.test')
    cg, _ = register(c, 'carer@example.test', 'caregiver')
    assert c.post('/prescriptions/extract', headers=cg, json={'image_base64': PHOTO}).status_code == 403

    def unavailable(image, mime):
        from app.prescriptions import ReaderUnavailable
        raise ReaderUnavailable()

    c.app.state.prescription_reader = unavailable
    r = c.post('/prescriptions/extract', headers=p, json={'image_base64': PHOTO})
    assert r.status_code == 503 and 'not set up' in r.json()['detail']
    bad = c.post('/prescriptions/extract', headers=p, json={'image_base64': '!' * 200})
    assert bad.status_code == 422


# ---- Gemini request fallbacks (no network) ------------------------------

import json as _json

import httpx
import pytest

from app.prescriptions import gemini_reader, ReaderFailed as _ReaderFailed


def _answer(status, body):
    return httpx.Response(status, json=body, request=httpx.Request('POST', 'https://example.test'))


def _ok():
    text = _json.dumps({'is_prescription': True, 'medicines': [{'name': 'Losartan', 'frequency': 'OD', 'confidence': 0.9}]})
    return _answer(200, {'candidates': [{'content': {'parts': [{'text': text}]}}]})


def test_reader_falls_back_to_older_request_format_and_model():
    calls = []

    def post(url, json, **kwargs):
        calls.append((url.split('/models/')[1].split(':')[0], next(iter(k for k in json['generationConfig'] if k != 'temperature'))))
        if len(calls) == 1:
            return _answer(404, {'error': {'message': 'model not found'}})
        if len(calls) == 2:
            return _answer(400, {'error': {'message': 'Unknown name "responseFormat"'}})
        return _ok()

    result = gemini_reader('test-key', 'missing-model', post=post)(b'photo', 'image/jpeg')
    assert result['medicines'][0]['name'] == 'Losartan'
    assert calls == [('missing-model', 'responseFormat'),
                     ('gemini-3.5-flash', 'responseFormat'),
                     ('gemini-3.5-flash', 'responseMimeType')]


def test_reader_reports_key_and_quota_problems_clearly():
    bad_key = gemini_reader('k', post=lambda *a, **k: _answer(400, {'error': {'message': 'API key not valid.'}}))
    with pytest.raises(_ReaderFailed, match='API key'):
        bad_key(b'photo', 'image/jpeg')
    busy = gemini_reader('k', post=lambda *a, **k: _answer(429, {'error': {'message': 'quota'}}))
    with pytest.raises(_ReaderFailed, match='wait a minute'):
        busy(b'photo', 'image/jpeg')
