import base64

import pytest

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


def test_urdu_frequency_words_become_suggested_times():
    assert parse_frequency('روزانہ ایک خوراک')['times'] == ['08:00']
    assert parse_frequency('روزانہ')['times'] == ['08:00']
    assert parse_frequency('صبح شام')['times'] == ['08:00', '20:00']
    assert parse_frequency('رات کو')['times'] == ['22:00']
    assert parse_frequency('دن میں دو بار')['times'] == ['08:00', '20:00']
    assert parse_frequency('دن میں تین بار')['times'] == ['08:00', '14:00', '20:00']
    assert parse_frequency('ضرورت کے وقت')['as_needed'] is True


def test_amount_per_dose_is_kept_from_4_plus_4_plus_4():
    four = parse_frequency('4+4+4')
    assert four['times'] == ['08:00', '14:00', '20:00'] and four['per_dose'] == '4'
    assert parse_frequency('1+0+1')['per_dose'] is None
    assert parse_frequency('½+0+½')['per_dose'] == 'half'
    assert parse_frequency('2+1+2')['per_dose'] is None   # mixed amounts: left to the patient
    draft = build_drafts(reading(medicine('Kali Phos', frequency='4+4+4', form='tablet',
                                          instructions='after meal')))['items'][0]
    assert draft['instructions'] == '4 tablets each time, after meal'


def test_names_outside_the_drug_list_explain_why():
    draft = build_drafts(reading(medicine('Anacardium 200')))['items'][0]
    assert draft['match'] == 'unknown' and draft['name'] == 'Anacardium 200'
    assert any("drug list" in note for note in draft['notes'])


def test_injections_are_marked_and_clinic_ones_kept_apart():
    drafts = build_drafts(reading(
        medicine('Inj. Bestrix 1gm', frequency='', line_text='Inj. Bestrix 1gm-'),
        medicine('Lantus', frequency='HS', form='injection'),
        medicine('Inj. Decadron', frequency='stat'),
        medicine('Amlodipine'),
    ))['items']
    bestrix, lantus, decadron, amlodipine = drafts
    assert bestrix['injection'] and bestrix['clinic'] and bestrix['form'] == 'injection'
    assert any('hospital or clinic' in n for n in bestrix['notes'])
    assert not any('could not be read' in n for n in bestrix['notes'])
    assert lantus['injection'] and not lantus['clinic'] and lantus['times'] == ['22:00']
    assert decadron['clinic'] and decadron['times'] == []
    assert any('One-time dose' in n for n in decadron['notes'])
    assert not amlodipine['injection'] and not amlodipine['clinic']


def test_suggestions_are_only_close_names():
    assert 'Pantoprazole' not in match_drug('Toradol')['suggestions']
    assert match_drug('Amlodipin')['suggestions'][0] == 'Amlodipine'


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


def test_a_slow_second_reading_does_not_hold_up_the_answer():
    import threading, time
    release = threading.Event()
    calls = []

    def reader(image, mime):
        calls.append(1)
        if len(calls) == 2:
            release.wait(5)          # This pass hangs.
            return reading(medicine('Losartan'))
        return reading(medicine('Losartan'))

    started = time.monotonic()
    result = read_prescription(reader, b'photo', 'image/jpeg', passes=2, grace=0.2, deadline=3)
    elapsed = time.monotonic() - started
    release.set()
    assert elapsed < 1.5
    assert result['passes'] == 1 and result['items'][0]['generic'] == 'Losartan'
    assert any('one reading' in w for w in result['warnings'])


def test_no_reading_within_the_deadline_fails_clearly():
    import threading
    release = threading.Event()

    def stuck(image, mime):
        release.wait(5)
        return reading()

    with pytest.raises(ReaderFailed, match='took too long'):
        read_prescription(stuck, b'photo', 'image/jpeg', passes=2, grace=0.1, deadline=0.3)
    release.set()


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
        config = json['generationConfig']
        label = ('thinking' if 'thinkingConfig' in config else 'schema' if 'responseJsonSchema' in config
                 else 'format' if 'responseFormat' in config else 'json')
        calls.append((url.split('/models/')[1].split(':')[0], label))
        if len(calls) == 1:
            return _answer(404, {'error': {'message': 'model not found'}})
        if len(calls) == 2:
            return _answer(400, {'error': {'message': 'Unknown name "thinkingConfig"'}})
        if len(calls) == 3:
            return _answer(400, {'error': {'message': 'Unknown name "responseJsonSchema"'}})
        return _ok()

    result = gemini_reader('test-key', 'missing-model', post=post)(b'photo', 'image/jpeg')
    assert result['medicines'][0]['name'] == 'Losartan'
    assert calls == [('missing-model', 'thinking'),
                     ('gemini-3.8-flash', 'thinking'),
                     ('gemini-3.8-flash', 'schema'),
                     ('gemini-3.8-flash', 'json')]


def test_reader_asks_for_low_thinking_first_for_speed():
    sent = []

    def post(url, json, **kwargs):
        sent.append(json['generationConfig'])
        return _ok()

    gemini_reader('k', post=post)(b'photo', 'image/jpeg')
    assert sent[0]['thinkingConfig'] == {'thinkingLevel': 'low'}
    assert len(sent) == 1


def test_reader_reports_key_and_quota_problems_clearly():
    bad_key = gemini_reader('k', post=lambda *a, **k: _answer(400, {'error': {'message': 'API key not valid.'}}))
    with pytest.raises(_ReaderFailed, match='API key'):
        bad_key(b'photo', 'image/jpeg')
    busy = gemini_reader('k', post=lambda *a, **k: _answer(429, {'error': {'message': 'quota'}}))
    with pytest.raises(_ReaderFailed, match='limit'):
        busy(b'photo', 'image/jpeg')


def test_a_model_over_its_quota_falls_back_to_the_next_model():
    used = []

    def post(url, json, **kwargs):
        model = url.split('/models/')[1].split(':')[0]
        used.append(model)
        if model == 'gemini-3.6-flash':
            return _answer(429, {'error': {'message': 'You exceeded your current quota'}})
        return _ok()

    result = gemini_reader('k', post=post)(b'photo', 'image/jpeg')
    assert result['medicines'][0]['name'] == 'Losartan'
    assert used == ['gemini-3.6-flash', 'gemini-3.8-flash']


def test_every_free_model_is_tried_before_giving_up():
    used = []

    def post(url, json, **kwargs):
        used.append(url.split('/models/')[1].split(':')[0])
        return _answer(429, {'error': {'message': 'quota'}})

    with pytest.raises(_ReaderFailed, match='limit'):
        gemini_reader('k', post=post)(b'photo', 'image/jpeg')
    assert used == ['gemini-3.6-flash', 'gemini-3.8-flash', 'gemini-3-flash',
                    'gemini-3.5-flash-lite', 'gemini-3.1-flash-lite']


def test_a_busy_model_passes_to_the_next_model():
    used = []

    def post(url, json, **kwargs):
        model = url.split('/models/')[1].split(':')[0]
        used.append(model)
        if model == 'gemini-3.6-flash':
            return _answer(429, {'error': {'message': 'quota'}})
        if model == 'gemini-3.8-flash':
            return _answer(503, {'error': {'message': 'This model is currently experiencing high demand.'}})
        return _ok()

    result = gemini_reader('k', post=post)(b'photo', 'image/jpeg')
    assert result['medicines'][0]['name'] == 'Losartan'
    assert used == ['gemini-3.6-flash', 'gemini-3.8-flash', 'gemini-3-flash']


def test_each_patient_has_a_daily_scan_limit(tmp_path, monkeypatch):
    monkeypatch.setenv('PRESCRIPTION_DAILY_LIMIT', '2')
    c = setup(tmp_path)
    c.app.state.prescription_reader = lambda image, mime: reading(medicine('Losartan'))
    p, _ = register(c, 'quota@example.test')
    other, _ = register(c, 'quota2@example.test')
    assert c.get('/prescriptions/quota', headers=p).json() == {'limit': 2, 'used': 0, 'left': 2}
    first = c.post('/prescriptions/extract', headers=p, json={'image_base64': PHOTO})
    assert first.status_code == 200 and first.json()['scans_left'] == 1
    assert c.post('/prescriptions/extract', headers=p, json={'image_base64': PHOTO}).status_code == 200
    blocked = c.post('/prescriptions/extract', headers=p, json={'image_base64': PHOTO})
    assert blocked.status_code == 429 and 'enter the medicines manually' in blocked.json()['detail']
    assert c.get('/prescriptions/quota', headers=p).json()['left'] == 0
    # Another patient still has their own scans.
    assert c.post('/prescriptions/extract', headers=other, json={'image_base64': PHOTO}).status_code == 200


def test_a_failed_read_does_not_use_up_a_scan(tmp_path, monkeypatch):
    monkeypatch.setenv('PRESCRIPTION_DAILY_LIMIT', '1')
    c = setup(tmp_path)

    def broken(image, mime):
        raise ReaderFailed('timeout')

    c.app.state.prescription_reader = broken
    p, _ = register(c, 'quota3@example.test')
    assert c.post('/prescriptions/extract', headers=p, json={'image_base64': PHOTO}).status_code == 502
    assert c.get('/prescriptions/quota', headers=p).json()['left'] == 1


def test_the_quota_message_is_shown_when_no_reading_succeeds():
    def reader(image, mime):
        raise ReaderFailed('Prescription reading has reached its limit for now. Please try again later.')

    with pytest.raises(ReaderFailed, match='limit'):
        read_prescription(reader, b'photo', 'image/jpeg', passes=2, grace=0.1, deadline=2)


def test_reader_stops_at_once_on_a_location_refusal():
    calls = []

    def post(*args, **kwargs):
        calls.append(1)
        return _answer(400, {'error': {'message': 'User location is not supported for the API use.'}})

    with pytest.raises(_ReaderFailed, match='region'):
        gemini_reader('k', post=post)(b'photo', 'image/jpeg')
    assert len(calls) == 1


def test_privacy_policy_is_a_public_web_page(tmp_path, monkeypatch):
    monkeypatch.setenv('PRIVACY_CONTACT_EMAIL', 'team@example.test')
    c = setup(tmp_path)
    r = c.get('/privacy')
    assert r.status_code == 200 and r.headers['content-type'].startswith('text/html')
    page = r.text
    for phrase in ('Health Connect', 'steps, heart rate', 'not uploaded to CareLink servers',
                   'not sold', 'Gemini', 'not a medical device', 'team@example.test'):
        assert phrase in page
